#!/usr/bin/env python3
"""Reparte las horas humanas entre sesiones de Claude Code que se solapan.

Uso:
  python3 .claude/hooks/metricas_reparto.py           # ensayo: solo muestra el resumen
  python3 .claude/hooks/metricas_reparto.py --escribir

Con varios agentes en paralelo, cada sesión cuenta como activo el mismo tiempo de la
persona. Aquí, en cada instante t con k sesiones activas del mismo desarrollador, cada
una recibe 1/k: horas_humano = ∫ 1/k(t) dt sobre sus tramos. Así la suma de todas las
filas es el tiempo real de la persona (la unión de los tramos).

Solo toca las filas que el hook dejó con `tramos=` en notas; las manuales no cambian.
El valor sin repartir queda en notas como h_bruto. Re-ejecutar da el mismo resultado.
Escribe además metricas/salidas/agentes-simultaneos.csv (por día y total).
"""
import csv
import glob
import io
import os
import re
import subprocess
import sys
from collections import defaultdict
from datetime import datetime

TRAMOS_RE = re.compile(r"tramos=([\d+\-]+)")


def campo(texto):
    """Igual que ConvertTo-CsvField de la extensión."""
    texto = "" if texto is None else str(texto)
    if re.search(r'[",\r\n]', texto):
        return '"' + texto.replace('"', '""') + '"'
    return texto


def escribir_csv(path, columnas, filas):
    lineas = [",".join(columnas)] + [",".join(campo(f.get(c, "")) for c in columnas) for f in filas]
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write("\n".join(lineas) + "\n")


def leer_csv(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        lector = csv.DictReader(f)
        return lector.fieldnames or [], list(lector)


def tramos_de(fila):
    m = TRAMOS_RE.search(fila.get("notas") or "")
    if not m:
        return []
    return [tuple(int(x) for x in t.split("-")) for t in m.group(1).split("+") if "-" in t]


def repartir(sesiones):
    """sesiones: [(clave, desarrollador, [(a, b), ...])] -> {clave: horas repartidas}."""
    resultado = {}
    por_dev = defaultdict(list)
    for clave, dev, tramos in sesiones:
        por_dev[dev].append((clave, tramos))
        resultado[clave] = 0.0
    simult = []
    for dev, lista in por_dev.items():
        cortes = sorted({x for _, tr in lista for a, b in tr for x in (a, b)})
        for a, b in zip(cortes, cortes[1:]):
            activas = [c for c, tr in lista if any(x <= a and b <= y for x, y in tr)]
            if activas:
                for c in activas:
                    resultado[c] += (b - a) / len(activas)
                simult.append((dev, a, b, len(activas)))
    return {c: s / 3600 for c, s in resultado.items()}, simult


def resumen(simult, filas_por_clave, zona_local=True):
    dias = defaultdict(lambda: {"union": 0.0, "suma": 0.0, "max": 0, "sesiones": set()})
    for dev, a, b, k in simult:
        dia = datetime.fromtimestamp(a).strftime("%Y-%m-%d")
        d = dias[dia]
        d["union"] += (b - a) / 3600
        d["suma"] += k * (b - a) / 3600
        d["max"] = max(d["max"], k)
    for clave, fila in filas_por_clave.items():
        dias[fila.get("fecha", "")]["sesiones"].add(clave)
    filas = []
    total = {"union": 0.0, "suma": 0.0, "max": 0, "sesiones": set()}
    for dia in sorted(k for k in dias if k):
        d = dias[dia]
        filas.append({"fecha": dia, "sesiones": len(d["sesiones"]), "max_simultaneas": d["max"],
                      "promedio_simultaneas": round(d["suma"] / d["union"], 2) if d["union"] else 0,
                      "horas_humano_union": round(d["union"], 2), "horas_bruto_sumadas": round(d["suma"], 2)})
        total["union"] += d["union"]; total["suma"] += d["suma"]
        total["max"] = max(total["max"], d["max"]); total["sesiones"] |= d["sesiones"]
    filas.append({"fecha": "total", "sesiones": len(total["sesiones"]), "max_simultaneas": total["max"],
                  "promedio_simultaneas": round(total["suma"] / total["union"], 2) if total["union"] else 0,
                  "horas_humano_union": round(total["union"], 2), "horas_bruto_sumadas": round(total["suma"], 2)})
    return filas


def ejecutar(root, escribir):
    met = os.environ.get("METRICAS_DIR") or os.path.join(root, "metricas")
    archivos = sorted(glob.glob(os.path.join(met, "sesiones", "*.csv")))
    datos = {}
    sesiones = []
    filas_por_clave = {}
    for path in archivos:
        columnas, filas = leer_csv(path)
        datos[path] = (columnas, filas)
        for i, fila in enumerate(filas):
            tr = tramos_de(fila)
            if tr:
                clave = (path, i)
                sesiones.append((clave, fila.get("desarrollador", ""), tr))
                filas_por_clave[clave] = fila
    horas, simult = repartir(sesiones)
    cambiadas = 0
    for path, (columnas, filas) in datos.items():
        tocado = False
        for i, fila in enumerate(filas):
            if (path, i) in horas:
                nuevo = f"{horas[(path, i)]:.2f}"
                if fila.get("horas_humano") != nuevo:
                    fila["horas_humano"] = nuevo
                    tocado = True
        if tocado:
            cambiadas += 1
            if escribir:
                escribir_csv(path, columnas, filas)
    tabla = resumen(simult, filas_por_clave)
    if escribir:
        os.makedirs(os.path.join(met, "salidas"), exist_ok=True)
        escribir_csv(os.path.join(met, "salidas", "agentes-simultaneos.csv"),
                     list(tabla[0].keys()), tabla)
    t = tabla[-1]
    modo = "escrito" if escribir else "ensayo (use --escribir)"
    print(f"Reparto de horas: {len(sesiones)} sesiones, {cambiadas} archivos a actualizar, {modo}.")
    print(f"  Horas humanas reales: {t['horas_humano_union']} | sin repartir: {t['horas_bruto_sumadas']} "
          f"| máximo de sesiones a la vez: {t['max_simultaneas']} | promedio: {t['promedio_simultaneas']}")


def raiz_repo():
    r = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    return r.stdout.strip() or os.getcwd()


if __name__ == "__main__":
    ejecutar(raiz_repo(), "--escribir" in sys.argv)
