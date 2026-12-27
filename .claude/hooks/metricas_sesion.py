#!/usr/bin/env python3
"""Abre y cierra sesiones de speckit-metricas desde los hooks de Claude Code.

  SessionStart -> metricas_sesion.py inicio
  SessionEnd   -> metricas_sesion.py fin

Una sesión de métricas por worktree, ligada a la sesión de Claude Code que la abrió.
- La funcionalidad sale de la rama (065-slug; 67-slug se normaliza a 067-slug).
- Al cerrar, toma del registro .jsonl de Claude Code: modelo, tokens (con subagentes)
  costo_usd (con metricas/tarifas-modelos.json), horas_agente (turnos del agente, sin
    huecos de más de 30 min) y los tramos activos para repartir las horas humanas.
- Los `claude -p` lanzados dentro de la sesión (p. ej. revisor-seguridad) no abren
  sesión propia: sus tokens y horas se suman a la sesión dueña.
- Si una sesión quedó abierta (Claude Code se cerró de golpe), se cierra al abrir la
  siguiente; la pausa automática de la extensión descuenta el hueco.
No modifica la extensión: solo llama a sesion.ps1 (y corrige en Linux el borrado del estado).
"""
import glob
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime

INACTIVIDAD_MIN = 30

# Fase de la extensión según el rol del agente (--agent). Los demás roles: implementar.
FASE_POR_ROL = {
    "arquitecto": "especificar",
    "qa-aceptacion": "probar",
    "revisor-seguridad": "analizar",
    "infra": "infraestructura",
    "coordinador": "gestion",
    "documentador": "gestion",
}


def fase_de(rol):
    return os.environ.get("METRICAS_FASE") or FASE_POR_ROL.get(rol or "", "implementar")


def pid_claude():
    """PID de Claude Code: el primer antecesor que no es el propio hook (sh -c ... metricas_sesion)."""
    pid = os.getppid()
    for _ in range(4):
        try:
            with open(f"/proc/{pid}/cmdline", "rb") as f:
                cmd = f.read().replace(b"\0", b" ").decode(errors="ignore").lower()
            with open(f"/proc/{pid}/stat") as f:
                padre = int(f.read().rsplit(")", 1)[1].split()[1])
        except Exception:
            return None
        if "metricas_sesion" not in cmd:
            return pid if "claude" in cmd else None
        pid = padre
    return None


def sigue_vivo(dueno):
    """¿Sigue abierta la sesión de Claude Code dueña? Por PID; si no hay, por el registro."""
    pid = (dueno or {}).get("pid")
    if pid:
        try:
            with open(f"/proc/{pid}/cmdline", "rb") as f:
                return b"claude" in f.read().lower()
        except Exception:
            return False
    t = (dueno or {}).get("transcript_path") or ""
    return os.path.isfile(t) and time.time() - os.path.getmtime(t) < INACTIVIDAD_MIN * 60


def cargar(path, defecto=None):
    try:
        with open(path, encoding="utf-8-sig") as f:
            return json.load(f)
    except Exception:
        return defecto


def guardar(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f)


def borrar(*paths):
    for p in paths:
        try:
            os.remove(p)
        except FileNotFoundError:
            pass


def ts(valor):
    try:
        return datetime.fromisoformat(str(valor).replace("Z", "+00:00")).timestamp()
    except Exception:
        return None


def es_prompt(e):
    if e.get("type") != "user" or e.get("isMeta") or e.get("isSidechain"):
        return False
    contenido = (e.get("message") or {}).get("content")
    if isinstance(contenido, str):
        return True
    if isinstance(contenido, list):
        return not any(isinstance(c, dict) and c.get("type") == "tool_result" for c in contenido)
    return False


def cargar_tarifas(met):
    """metricas/tarifas-modelos.json -> {modelo: tarifas}. Vacío si no existe."""
    t = cargar(os.path.join(met, "tarifas-modelos.json"), {}) or {}
    return t.get("modelos", {})


def tarifa_de(modelo, tarifas):
    """Tarifa por el prefijo más largo: claude-opus-5-5-20260101 usa claude-opus-5-5."""
    modelo = re.sub(r"\[.*\]$", "", modelo or "")
    mejor = None
    for clave in tarifas:
        if modelo == clave or modelo.startswith(clave + "-"):
            if mejor is None or len(clave) > len(mejor):
                mejor = clave
    return tarifas.get(mejor) if mejor else None


def costo_mensaje(m, t):
    """USD de una respuesta. Si la tarifa tiene umbral de prompt (Haiku 5.5), se aplica por petición."""
    prompt = m["in"] + m["cr"] + m["cc5"] + m["cc1h"]
    if t.get("umbral_prompt") and prompt > t["umbral_prompt"] and t.get("sobre_umbral"):
        t = t["sobre_umbral"]
    return (m["in"] * t["entrada"] + m["out"] * t["salida"] + m["cc5"] * t["cache_escritura_5m"]
            + m["cc1h"] * t["cache_escritura_1h"] + m["cr"] * t["cache_lectura"]) / 1e6


def leer_registro(transcript, tarifas=None):
    """Tokens, costo, horas de agente, tramos activos, modelo, esfuerzo y rol desde el .jsonl."""
    r = {"tokens": 0, "costo": 0.0, "sin_tarifa": set(), "horas_agente": 0.0, "tramos": [],
         "modelo": None, "esfuerzo": None, "agente": None}
    if not transcript or not os.path.isfile(transcript):
        return r
    archivos = [transcript] + sorted(glob.glob(os.path.join(transcript[:-6], "subagents", "*.jsonl")))
    mensajes = {}
    salida_por_modelo = {}
    eventos = []
    for i, path in enumerate(archivos):
        with open(path, encoding="utf-8", errors="ignore") as f:
            for n, linea in enumerate(f):
                try:
                    e = json.loads(linea)
                except Exception:
                    continue
                msg = e.get("message") or {}
                modelo = msg.get("model") or ""
                if e.get("type") == "assistant" and not modelo.startswith("<"):
                    u = msg.get("usage") or {}
                    cc = int(u.get("cache_creation_input_tokens") or 0)
                    det = u.get("cache_creation") or {}
                    cc1h = int(det.get("ephemeral_1h_input_tokens") or 0)
                    mensajes[msg.get("id") or f"{i}:{n}"] = {  # una respuesta ocupa varias líneas
                        "modelo": modelo, "in": int(u.get("input_tokens") or 0),
                        "out": int(u.get("output_tokens") or 0), "cc5": max(cc - cc1h, 0),
                        "cc1h": cc1h, "cr": int(u.get("cache_read_input_tokens") or 0)}
                if i == 0:
                    if isinstance(e.get("agentSetting"), str):
                        r["agente"] = e["agentSetting"]
                    for k in ("effort", "perTurnEffort"):
                        if isinstance(e.get(k), str):
                            r["esfuerzo"] = e[k]
                    t = ts(e.get("timestamp"))
                    if t:
                        eventos.append((t, es_prompt(e)))
    for m in mensajes.values():
        r["tokens"] += m["in"] + m["out"] + m["cc5"] + m["cc1h"] + m["cr"]
        salida_por_modelo[m["modelo"]] = salida_por_modelo.get(m["modelo"], 0) + m["out"]
        t = tarifa_de(m["modelo"], tarifas or {})
        if t:
            r["costo"] += costo_mensaje(m, t)
        else:
            r["sin_tarifa"].add(m["modelo"])
    if salida_por_modelo:  # modelo predominante por tokens de salida
        r["modelo"] = max(salida_por_modelo, key=salida_por_modelo.get)
    eventos.sort()
    # Tramos activos: del primer al último evento, cortados en huecos de más de 30 min.
    for t, _ in eventos:
        if r["tramos"] and t - r["tramos"][-1][1] <= INACTIVIDAD_MIN * 60:
            r["tramos"][-1][1] = t
        else:
            r["tramos"].append([t, t])
    # Horas de agente: dentro de cada turno (de un prompt al siguiente), suma de los
    # intervalos entre eventos de hasta 30 min; no cuenta el tiempo esperando a la persona.
    segundos, anterior = 0.0, None
    for t, prompt in eventos:
        if prompt:
            anterior = t
            continue
        if anterior is not None and t - anterior <= INACTIVIDAD_MIN * 60:
            segundos += t - anterior
        anterior = t
    r["horas_agente"] = round(segundos / 3600, 2)
    return r


def funcionalidad(root):
    """(funcionalidad, rama, número de issue). Respeta specs/NNN-* si ya existe."""
    rama = subprocess.run(["git", "-C", root, "branch", "--show-current"],
                          capture_output=True, text=True).stdout.strip()
    hoja = rama.split("/")[-1]
    m = re.match(r"^(\d{1,3})-(.+)$", hoja)
    if not m:
        return "000-proyecto", rama, None
    numero = int(m.group(1))
    specs = os.path.join(root, "specs")
    if os.path.isdir(specs):
        for d in sorted(os.listdir(specs)):
            if d.startswith(f"{numero:03d}-") and os.path.isdir(os.path.join(specs, d)):
                return d, rama, numero
    return f"{numero:03d}-{m.group(2)}", rama, numero


def retrabajo_de(root, rama, numero):
    """(es_retrabajo, nota): rama fix/hotfix, issue tipo:bug o surgido de una revisión."""
    tipo = rama.split("/")[0] if "/" in rama else ""
    nota, es = "", tipo in ("fix", "hotfix")
    if numero:
        try:
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            import metricas_issues
            info = metricas_issues.info_issue(root, numero)
            es = es or bool(info.get("retrabajo"))
            nota = info.get("nota", "")
        except Exception as exc:
            nota = f"sin datos de GitHub ({str(exc)[:60]})"
    return es, nota


def pwsh(root, ps1, *args):
    return subprocess.run(["pwsh", "-NoProfile", "-File", ps1, *args], cwd=root,
                          capture_output=True, text=True)


def cerrar_y_limpiar(root, ps1, met, args):
    """Ejecuta `sesion.ps1 cerrar` y borra el estado si se guardó el CSV.

    sesion.ps1 0.3.0 hace `Remove-Item` sin -Force; en Linux/WSL los archivos que empiezan
    por punto cuentan como ocultos y no se borran, así que la siguiente sesión fallaría con
    «Ya hay una sesion activa». Por eso se borra aquí, solo si apareció un CSV nuevo.
    """
    sesiones = os.path.join(met, "sesiones")
    antes = set(glob.glob(os.path.join(sesiones, "*.csv")))
    r = pwsh(root, ps1, *args)
    if set(glob.glob(os.path.join(sesiones, "*.csv"))) - antes:
        borrar(os.path.join(met, ".sesion-activa.json"))
        r.returncode = 0
    return r


def cerrar(root, ps1, met, dueno, nota_extra="", esperar=True):
    """Cierra la sesión activa con los datos del registro del dueño y de los procesos hijos."""
    estado_path = os.path.join(met, ".sesion-activa.json")
    extra_path = os.path.join(met, ".sesion-extra.json")
    datos = leer_registro((dueno or {}).get("transcript_path"), cargar_tarifas(met))
    extra = cargar(extra_path, {}) or {}
    tokens = datos["tokens"] + int(extra.get("tokens", 0))
    sin_tarifa = sorted(datos["sin_tarifa"] | set(extra.get("sin_tarifa", [])))
    costo = None if sin_tarifa else round(datos["costo"] + float(extra.get("costo", 0)), 4)
    horas_agente = round(datos["horas_agente"] + float(extra.get("horas_agente", 0)), 2)
    estado = cargar(estado_path)
    if estado is not None:  # el modelo real sale del registro, no del valor por defecto
        if datos["modelo"]:
            estado["modelo_ia"] = datos["modelo"]
        if datos["esfuerzo"]:
            estado["nivel_razonamiento"] = datos["esfuerzo"]
        if datos["agente"]:
            estado["fase"] = fase_de(datos["agente"])
        guardar(estado_path, estado)
    rol = datos["agente"] or (dueno or {}).get("agente") or "sin rol"
    _, rama, numero = funcionalidad(root)
    es_retrabajo, nota_issue = retrabajo_de(root, rama, numero)
    notas = f"Automática (hooks de Claude Code). Rol: {rol}."
    if nota_issue:
        notas += f" Issue #{numero}: {nota_issue}."
    if extra.get("procesos"):
        notas += f" Incluye {extra['procesos']} proceso(s) claude -p."
    if nota_extra:
        notas += " " + nota_extra
    if sin_tarifa:
        notas += f" Sin tarifa: {'/'.join(sin_tarifa)} (costo vacío)."
    tramos = "+".join(f"{int(a)}-{int(b)}" for a, b in datos["tramos"])
    h_bruto = round(sum(b - a for a, b in datos["tramos"]) / 3600, 2)
    if tramos:  # para el reparto de horas entre sesiones en paralelo (metricas_reparto.py)
        notas += f" h_bruto={h_bruto}; tramos={tramos}"
    args = ["cerrar", "-Actividad", f"Sesión de Claude Code ({rol}) en {rama or 'sin rama'}",
            "-Notas", notas]
    if dueno:
        args += ["-Tokens", str(tokens), "-HorasAgente", str(horas_agente)]
        if costo is not None:
            args += ["-CostoUsd", str(costo)]
    if es_retrabajo:
        args.append("-Retrabajo")
    borrar(os.path.join(met, ".sesion-claude.json"), extra_path)
    if esperar:
        return cerrar_y_limpiar(root, ps1, met, args)
    # Separado de Claude Code: sigue aunque Claude Code termine el hook al salir.
    subprocess.Popen([sys.executable, os.path.abspath(__file__), "_cerrar", root, json.dumps(args)],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True)


def main():
    accion = sys.argv[1] if len(sys.argv) > 1 else ""
    if accion == "_cerrar":  # proceso separado lanzado por "fin"
        root = sys.argv[2]
        cerrar_y_limpiar(root, os.path.join(root, ".specify", "extensions", "metricas", "scripts",
                                            "powershell", "sesion.ps1"),
                         os.path.join(root, "metricas"), json.loads(sys.argv[3]))
        return
    try:
        data = json.load(sys.stdin)
    except Exception:
        data = {}
    root = os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd") or os.getcwd()
    ps1 = os.path.join(root, ".specify", "extensions", "metricas", "scripts", "powershell", "sesion.ps1")
    met = os.path.join(root, "metricas")
    if not (os.path.isfile(ps1) and os.path.isfile(os.path.join(met, "config.json"))):
        return  # worktree sin la extensión
    estado_path = os.path.join(met, ".sesion-activa.json")
    dueno_path = os.path.join(met, ".sesion-claude.json")
    sid = data.get("session_id", "")
    dueno = cargar(dueno_path)
    hay_sesion = os.path.isfile(estado_path)

    if accion == "inicio":
        if hay_sesion:
            if dueno and dueno.get("session_id") == sid:
                return  # /resume o /compact de la misma sesión
            if dueno and sigue_vivo(dueno):
                return  # claude -p (u otra ventana) dentro de una sesión en curso: no abre otra
            r = cerrar(root, ps1, met, dueno, "Cerrada al abrir la siguiente sesión (la anterior no se cerró).")
            if r.returncode != 0:
                print(f"Métricas: no se pudo cerrar la sesión anterior: {r.stderr.strip()[:300]}", file=sys.stderr)
                return
        feat, _, _ = funcionalidad(root)
        modelo = data.get("model")
        if isinstance(modelo, dict):
            modelo = modelo.get("id")
        modelo = modelo or os.environ.get("METRICAS_MODELO_IA") or "claude-sonnet-5-5"
        esfuerzo = os.environ.get("METRICAS_NIVEL_RAZONAMIENTO") or "medium"
        rol = data.get("agent_type") or os.environ.get("METRICAS_ROL")
        fase = fase_de(rol)
        r = pwsh(root, ps1, "iniciar", "-Funcionalidad", feat, "-Fase", fase,
                 "-Herramienta", "claude-code", "-ModeloIA", modelo, "-NivelRazonamiento", esfuerzo)
        if r.returncode == 0:
            guardar(dueno_path, {"session_id": sid, "transcript_path": data.get("transcript_path", ""),
                                 "agente": rol, "pid": pid_claude()})
            print(f"Métricas: sesión abierta para {feat} ({fase}).")
        else:
            print(f"Métricas: no se pudo abrir la sesión: {r.stderr.strip()[:300]}", file=sys.stderr)

    elif accion == "fin":
        if not hay_sesion:
            return
        if dueno and dueno.get("session_id") != sid:
            # Proceso hijo: suma sus datos a la sesión dueña.
            datos = leer_registro(data.get("transcript_path"), cargar_tarifas(met))
            extra_path = os.path.join(met, ".sesion-extra.json")
            extra = cargar(extra_path, {}) or {}
            extra["tokens"] = int(extra.get("tokens", 0)) + datos["tokens"]
            extra["horas_agente"] = float(extra.get("horas_agente", 0)) + datos["horas_agente"]
            extra["procesos"] = int(extra.get("procesos", 0)) + 1
            extra["costo"] = float(extra.get("costo", 0)) + datos["costo"]
            extra["sin_tarifa"] = sorted(set(extra.get("sin_tarifa", [])) | datos["sin_tarifa"])
            guardar(extra_path, extra)
            return
        cerrar(root, ps1, met, dueno or {"transcript_path": data.get("transcript_path")}, esperar=False)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # un fallo de métricas nunca debe bloquear Claude Code
        print(f"Métricas: {exc}", file=sys.stderr)
