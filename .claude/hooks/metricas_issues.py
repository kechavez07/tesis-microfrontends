#!/usr/bin/env python3
"""Lleva los issues de GitHub a la estructura que lee speckit-metricas.

Uso:
  python3 .claude/hooks/metricas_issues.py sincronizar [--sin-puntos]

Por cada issue que ya tiene PR (rama <tipo>/<área>/<N>-<slug>) crea o actualiza
specs/<NNN>-<slug>/spec.md y tasks.md:
  - Las tareas son la lista de comprobación del issue (- [ ] / - [x]); si no tiene,
    una sola tarea con el título. Se marcan hechas cuando el issue está cerrado.
  - Luego ejecuta puntos.ps1 para cada funcionalidad: la primera vez fija la línea
    base y después registra las tareas añadidas (origen = agregada).
Al final reparte las horas humanas entre sesiones en paralelo (metricas_reparto.py).
Los issues «Surgido de la revisión del PR #N» se anotan como retrabajo, con la
funcionalidad de origen (siguiendo la cadena si el PR también venía de otra revisión).

El hook metricas_sesion.py usa `info_issue()` para el campo retrabajo y las notas.
Solo usa `gh` (ya autenticado en tu WSL). No modifica la extensión.
"""
import json
import os
import re
import subprocess
import sys
import time

CACHE_SEG = 600
ORIGEN_RE = re.compile(r"revisi[oó]n\s+(?:de[l]?\s+)?(?:PR\s+)?#(\d+)", re.I)
CHECK_RE = re.compile(r"^\s*[-*]\s*\[([ xX])\]\s*(.+?)\s*$")
RAMA_RE = re.compile(r"^(\d{1,3})-(.+)$")
TIPOS_RETRABAJO = ("fix", "hotfix")


def _gh(*args):
    r = subprocess.run(["gh", *args], capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        raise RuntimeError(f"gh {' '.join(args[:2])}: {r.stderr.strip()[:200]}")
    return json.loads(r.stdout or "[]")


def datos_github(root, refrescar=False):
    """Issues y PR del repositorio, con caché local de 10 minutos."""
    cache = os.path.join(root, "metricas", ".github-cache.json")
    if not refrescar and os.path.isfile(cache) and time.time() - os.path.getmtime(cache) < CACHE_SEG:
        with open(cache, encoding="utf-8") as f:
            return json.load(f)
    issues = _gh("issue", "list", "--state", "all", "--limit", "2000",
                 "--json", "number,title,state,body,labels")
    prs = _gh("pr", "list", "--state", "all", "--limit", "2000",
              "--json", "number,headRefName,body,state")
    datos = {"issues": issues, "prs": prs}
    with open(cache, "w", encoding="utf-8") as f:
        json.dump(datos, f)
    return datos


def _hoja(rama):
    return (rama or "").split("/")[-1]


def nombre_funcionalidad(numero, rama):
    m = RAMA_RE.match(_hoja(rama))
    slug = m.group(2) if m else "issue"
    return f"{int(numero):03d}-{slug}" if int(numero) < 1000 else f"{numero}-{slug}"


def carpeta_existente(root, numero):
    """specs/NNN-* ya creada para ese issue (se respeta su nombre)."""
    specs = os.path.join(root, "specs")
    if not os.path.isdir(specs):
        return None
    pref = f"{int(numero):03d}-"
    for d in sorted(os.listdir(specs)):
        if d.startswith(pref) and os.path.isdir(os.path.join(specs, d)):
            return d
    return None


class Indice:
    def __init__(self, datos):
        self.issues = {i["number"]: i for i in datos["issues"]}
        self.prs = {p["number"]: p for p in datos["prs"]}
        self.pr_de_issue = {}
        for p in sorted(datos["prs"], key=lambda p: p["number"]):
            m = RAMA_RE.match(_hoja(p.get("headRefName")))
            nums = {int(m.group(1))} if m else set()
            nums |= {int(n) for n in re.findall(r"(?:Closes|Fixes|Resolves)\s+#(\d+)", p.get("body") or "", re.I)}
            for n in nums:
                self.pr_de_issue.setdefault(n, p)

    def issue_de_pr(self, pr_num):
        p = self.prs.get(pr_num)
        if not p:
            return None
        m = RAMA_RE.match(_hoja(p.get("headRefName")))
        if m:
            return int(m.group(1))
        c = re.search(r"(?:Closes|Fixes|Resolves)\s+#(\d+)", p.get("body") or "", re.I)
        return int(c.group(1)) if c else None

    def origen(self, numero):
        """(número citado, issue raíz) si el issue salió de una revisión; si no, None."""
        i = self.issues.get(numero)
        m = ORIGEN_RE.search((i or {}).get("body") or "")
        if not m:
            return None
        citado = int(m.group(1))
        actual = self.issue_de_pr(citado) if citado in self.prs else citado
        vistos = {numero}
        while actual and actual not in vistos and len(vistos) < 10:
            vistos.add(actual)
            sig = self.issues.get(actual)
            m2 = ORIGEN_RE.search((sig or {}).get("body") or "")
            if not m2:
                break
            c = int(m2.group(1))
            nuevo = self.issue_de_pr(c) if c in self.prs else c
            if not nuevo:
                break
            actual = nuevo
        return citado, actual

    def funcionalidad(self, root, numero):
        existente = carpeta_existente(root, numero)
        if existente:
            return existente
        p = self.pr_de_issue.get(numero)
        return nombre_funcionalidad(numero, p.get("headRefName") if p else "")


def info_issue(root, numero):
    """Para el hook: retrabajo y nota de origen de un issue. Nunca lanza excepción."""
    try:
        idx = Indice(datos_github(root))
    except Exception as exc:
        return {"retrabajo": None, "nota": f"github no disponible ({str(exc)[:60]})"}
    i = idx.issues.get(numero)
    if not i:
        return {"retrabajo": None, "nota": ""}
    etiquetas = {l["name"] for l in i.get("labels", [])}
    o = idx.origen(numero)
    nota = []
    if o:
        citado, raiz = o
        nota.append(f"origen=revision #{citado}" + (f" -> {idx.funcionalidad(root, raiz)}" if raiz else ""))
    retrabajo = bool(o) or "tipo:bug" in etiquetas
    if "tipo:bug" in etiquetas:
        nota.append("tipo:bug")
    return {"retrabajo": retrabajo, "nota": "; ".join(nota)}


def tareas_de(issue):
    hechas = issue.get("state", "").upper() == "CLOSED"
    items = []
    for linea in (issue.get("body") or "").splitlines():
        m = CHECK_RE.match(linea)
        if m:
            items.append((m.group(1).lower() == "x" or hechas, m.group(2)))
    if not items:
        items = [(hechas, issue["title"])]
    return items


def sincronizar(root, puntos=True):
    idx = Indice(datos_github(root, refrescar=True))
    specs = os.path.join(root, "specs")
    os.makedirs(specs, exist_ok=True)
    hechas = []
    for numero in sorted(idx.pr_de_issue):
        issue = idx.issues.get(numero)
        if not issue:
            continue
        nombre = idx.funcionalidad(root, numero)
        d = os.path.join(specs, nombre)
        os.makedirs(d, exist_ok=True)
        etiquetas = ", ".join(sorted(l["name"] for l in issue.get("labels", [])))
        o = idx.origen(numero)
        origen = ""
        if o:
            citado, raiz = o
            origen = (f"\n**Origen:** revisión de #{citado}"
                      + (f" (funcionalidad {idx.funcionalidad(root, raiz)})" if raiz else "")
                      + ". Es retrabajo.\n")
        with open(os.path.join(d, "spec.md"), "w", encoding="utf-8") as f:
            f.write(f"# {issue['title']}\n\nIssue #{numero} · {etiquetas} · "
                    f"PR #{idx.pr_de_issue[numero]['number']}\n{origen}\n"
                    "_Generado desde GitHub por metricas_issues.py. No editar a mano._\n")
        lineas = [f"- [{'x' if h else ' '}] T{n:03d} {t}" for n, (h, t) in enumerate(tareas_de(issue), 1)]
        with open(os.path.join(d, "tasks.md"), "w", encoding="utf-8") as f:
            f.write(f"# Tareas: {issue['title']}\n\n" + "\n".join(lineas) + "\n")
        hechas.append(nombre)
    if puntos:
        ps1 = os.path.join(root, ".specify", "extensions", "metricas", "scripts", "powershell", "puntos.ps1")
        for nombre in hechas:
            r = subprocess.run(["pwsh", "-NoProfile", "-File", ps1, "-Funcionalidad", nombre],
                               cwd=root, capture_output=True, text=True)
            if r.returncode != 0:
                print(f"AVISO puntos {nombre}: {r.stderr.strip()[:200]}", file=sys.stderr)
    retrabajos = sum(1 for n in idx.pr_de_issue if idx.origen(n))
    print(f"Funcionalidades sincronizadas: {len(hechas)} (de revisión/retrabajo: {retrabajos}) en specs/.")
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import metricas_reparto
    metricas_reparto.ejecutar(root, True)


def raiz_repo():
    r = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    return r.stdout.strip() or os.getcwd()


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "sincronizar":
        sincronizar(raiz_repo(), puntos="--sin-puntos" not in sys.argv)
    else:
        print(__doc__)
