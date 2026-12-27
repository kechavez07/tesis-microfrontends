#!/usr/bin/env python3
"""Matriz de trazabilidad especificación → pruebas (SDD + ATDD).

Lee los escenarios `#### Scenario: [ID] título` de openspec/specs/**/spec.md y
busca cada ID en los archivos de prueba del repo.

Estados por escenario:
  CUBIERTO   hay al menos un test activo que menciona el ID
  PENDIENTE  solo hay tests marcados como pendientes (fixme/skip/todo)
  SIN TEST   ningún test menciona el ID

Falla (exit 1) si:
  - hay IDs duplicados en las especificaciones;
  - un test menciona un ID que no existe en ninguna especificación;
  - un escenario de Nivel "aceptacion" está SIN TEST (en ATDD la prueba de aceptación
    se escribe antes que el código, aunque sea pendiente).
Con --estricto también falla si queda algún escenario PENDIENTE o SIN TEST
(úsalo en los PR de develop → main).

Uso:
  python3 scripts/trazabilidad.py                # informe en consola
  python3 scripts/trazabilidad.py --escribir     # además docs/evidencias/trazabilidad.md
  python3 scripts/trazabilidad.py --estricto
"""
from __future__ import annotations

import argparse
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ID_RE = re.compile(r"\[([A-Z]{2,5}-\d{3})\]")
SCEN_RE = re.compile(r"^####\s+Scenario:\s+\[([A-Z]{2,5}-\d{3})\]\s*(.+?)\s*$")
NIVEL_RE = re.compile(r"\*\*Nivel\*\*:\s*(aceptacion|servicio)", re.I)
PENDING = ("test.fixme", "test.skip", "it.skip", "it.todo", "xit(", "describe.skip",
           "pytest.mark.skip", "pytest.mark.xfail", "@Disabled", "markTestSkipped",
           "markTestIncomplete", "->skip(")
TEST_DIRS = ("tests", "apps", "services", "infra")
# Verificaciones ejecutables del CI que cuentan como prueba de sus escenarios.
EXTRA_TEST_FILES = ("scripts/ci_compose.py",)
TEST_FILE_RE = re.compile(
    r"(\.spec\.(ts|tsx|js)$|\.test\.(ts|tsx|js)$|(^|/)test_[^/]+\.py$|_test\.py$|"
    r"Test\.java$|Tests\.java$|IT\.java$|Test\.php$)")
SKIP_DIRS = {"node_modules", ".venv", "venv", "vendor", "target", "dist", "build", ".next", ".angular"}


def load_specs():
    scenarios, dups = {}, []
    for spec in sorted((ROOT / "openspec" / "specs").glob("**/spec.md")):
        lines = spec.read_text(encoding="utf-8").splitlines()
        for i, line in enumerate(lines):
            m = SCEN_RE.match(line)
            if not m:
                continue
            sid, title = m.groups()
            nivel = "servicio"
            for nxt in lines[i + 1:i + 6]:
                n = NIVEL_RE.search(nxt)
                if n:
                    nivel = n.group(1).lower()
                    break
            if sid in scenarios:
                dups.append(sid)
            scenarios[sid] = {"title": title, "nivel": nivel,
                              "spec": spec.relative_to(ROOT).as_posix(), "active": [], "pending": []}
    return scenarios, dups


def iter_test_files():
    for extra in EXTRA_TEST_FILES:
        if (ROOT / extra).exists():
            yield ROOT / extra
    for top in TEST_DIRS:
        base = ROOT / top
        if not base.exists():
            continue
        for p in base.rglob("*"):
            if p.is_file() and not (SKIP_DIRS & set(p.parts)) and TEST_FILE_RE.search(p.as_posix()):
                yield p


def scan(scenarios):
    unknown = defaultdict(list)
    for f in iter_test_files():
        try:
            lines = f.read_text(encoding="utf-8", errors="ignore").splitlines()
        except OSError:
            continue
        rel = f.relative_to(ROOT).as_posix()
        for i, line in enumerate(lines):
            for sid in ID_RE.findall(line):
                window = "\n".join(lines[max(0, i - 2):i + 1])
                pending = any(mark in window for mark in PENDING)
                if sid not in scenarios:
                    unknown[sid].append(f"{rel}:{i + 1}")
                    continue
                bucket = "pending" if pending else "active"
                ref = f"{rel}:{i + 1}"
                if ref not in scenarios[sid][bucket]:
                    scenarios[sid][bucket].append(ref)
    return unknown


def estado(s):
    if s["active"]:
        return "CUBIERTO"
    if s["pending"]:
        return "PENDIENTE"
    return "SIN TEST"


def render(scenarios):
    out = ["# Matriz de trazabilidad", "",
           "Generada por `scripts/trazabilidad.py`. No editar a mano.", "",
           "| ID | Escenario | Nivel | Estado | Pruebas |", "|---|---|---|---|---|"]
    for sid in sorted(scenarios):
        s = scenarios[sid]
        refs = "<br>".join(s["active"] + [f"{r} (pendiente)" for r in s["pending"]]) or "—"
        out.append(f"| {sid} | {s['title']} | {s['nivel']} | {estado(s)} | {refs} |")
    totals = defaultdict(int)
    for s in scenarios.values():
        totals[estado(s)] += 1
    out += ["", f"**Total:** {len(scenarios)} · cubiertos {totals['CUBIERTO']} · "
                f"pendientes {totals['PENDIENTE']} · sin test {totals['SIN TEST']}"]
    return "\n".join(out) + "\n", totals


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--escribir", action="store_true")
    ap.add_argument("--estricto", action="store_true")
    args = ap.parse_args()

    scenarios, dups = load_specs()
    if not scenarios:
        print("No hay escenarios en openspec/specs/**/spec.md")
        return 1
    unknown = scan(scenarios)
    md, totals = render(scenarios)
    if args.escribir:
        dest = ROOT / "docs" / "evidencias" / "trazabilidad.md"
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(md, encoding="utf-8")
        print(f"Escrito {dest.relative_to(ROOT)}")

    print(md.splitlines()[-1])
    errores = []
    if dups:
        errores.append(f"IDs duplicados en especificaciones: {', '.join(sorted(set(dups)))}")
    for sid, refs in sorted(unknown.items()):
        errores.append(f"{sid} aparece en pruebas pero no en ninguna especificación: {', '.join(refs[:3])}")
    for sid, s in sorted(scenarios.items()):
        st = estado(s)
        if s["nivel"] == "aceptacion" and st == "SIN TEST":
            errores.append(f"{sid} es de aceptación y no tiene prueba (escríbela primero, aunque sea test.fixme)")
        elif args.estricto and st != "CUBIERTO":
            errores.append(f"{sid} está {st}")
    for e in errores:
        print(f"✗ {e}")
    if errores:
        return 1
    print("✓ trazabilidad correcta")
    return 0


if __name__ == "__main__":
    sys.exit(main())
