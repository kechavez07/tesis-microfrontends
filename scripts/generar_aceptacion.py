#!/usr/bin/env python3
"""Genera esqueletos de pruebas de aceptación (Playwright) a partir de las especificaciones.

Para cada escenario de Nivel "aceptacion" en openspec/specs/<capacidad>/spec.md que todavía
no tenga prueba, añade un `test.fixme('[ID] título', …)` en
tests/acceptance/specs/<capacidad>.spec.ts con los pasos GIVEN/WHEN/THEN como comentarios.

Es el primer paso de ATDD: la prueba existe (pendiente) antes que el código.
Nunca borra ni modifica pruebas existentes; solo añade las que faltan.

Uso: python3 scripts/generar_aceptacion.py [capacidad]
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCEN_RE = re.compile(r"^####\s+Scenario:\s+\[([A-Z]{2,5}-\d{3})\]\s*(.+?)\s*$")
STEP_RE = re.compile(r"^-\s+\*\*(GIVEN|WHEN|THEN|AND)\*\*\s+(.*)$")
NIVEL_RE = re.compile(r"\*\*Nivel\*\*:\s*(aceptacion|servicio)", re.I)

HEADER = """import {{ test, expect }} from '../support/fixtures';

// Pruebas de aceptación de la capacidad "{cap}".
// Fuente: openspec/specs/{cap}/spec.md. Cada título lleva el ID del escenario.
// Flujo ATDD: quita `.fixme` cuando empieces la tarea, mira la prueba fallar (RED) y luego implementa.

test.describe('{cap}', () => {{
"""


def parse(spec: Path):
    lines = spec.read_text(encoding="utf-8").splitlines()
    out, cur = [], None
    for line in lines:
        m = SCEN_RE.match(line)
        if m:
            cur = {"id": m.group(1), "title": m.group(2), "nivel": "servicio", "steps": []}
            out.append(cur)
            continue
        if cur is None:
            continue
        if line.startswith("#"):
            cur = None
            continue
        n = NIVEL_RE.search(line)
        if n:
            cur["nivel"] = n.group(1).lower()
        s = STEP_RE.match(line.strip())
        if s:
            cur["steps"].append(f"{s.group(1)} {s.group(2)}")
    return [s for s in out if s["nivel"] == "aceptacion"]


def main():
    only = sys.argv[1] if len(sys.argv) > 1 else None
    total = 0
    for spec in sorted((ROOT / "openspec" / "specs").glob("*/spec.md")):
        cap = spec.parent.name
        if only and cap != only:
            continue
        scen = parse(spec)
        if not scen:
            continue
        dest = ROOT / "tests" / "acceptance" / "specs" / f"{cap}.spec.ts"
        existing = dest.read_text(encoding="utf-8") if dest.exists() else ""
        missing = [s for s in scen if f"[{s['id']}]" not in existing]
        if not missing:
            continue
        blocks = []
        for s in missing:
            title = s["title"].replace("'", "\\'")
            steps = "\n".join(f"    // {st}" for st in s["steps"]) or "    // ver especificación"
            blocks.append(
                f"  test.fixme('[{s['id']}] {title}', async ({{ page, request }}) => {{\n"
                f"{steps}\n"
                f"    expect(true).toBe(false); // reemplazar por la verificación real\n"
                f"  }});\n")
        if existing:
            body = existing.rstrip()
            if body.endswith("});"):
                body = body[:-3].rstrip() + "\n\n" + "\n".join(blocks) + "});\n"
            else:
                body = body + "\n\n" + "\n".join(blocks)
        else:
            body = HEADER.format(cap=cap) + "\n".join(blocks) + "});\n"
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(body, encoding="utf-8")
        total += len(missing)
        print(f"+{len(missing)} en {dest.relative_to(ROOT)}")
    print(f"Pruebas de aceptación añadidas: {total}")


if __name__ == "__main__":
    main()
