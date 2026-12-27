#!/usr/bin/env python3
"""Documentation checks for CI (issue #51). Usage: ci_docs.py [repository root]

Fails when a tracked *.md states a scenario count («N escenarios») that differs from the total of
scripts/trazabilidad.py, or uses a forbidden term (ADR-0011, ADR-0013, ADR-0014) without an entry
in scripts/ci_docs_excepciones.json. Fails closed.

«producción» is only forbidden when it names the VPS: next to «VPS», as an environment or server,
or as a deployment target. Runtime mode («en producción», R15) and code or images are legitimate.
"""
from __future__ import annotations

import fnmatch
import json
import re
import subprocess
import sys
from pathlib import Path

PROD = r"producci[oó]n"
TERMS = {
    "subgrafo": r"\bsubgrafos?\b",
    "supergrafo": r"\bsupergrafos?\b",
    "plan B": r"\bplan\s+b\b",
    "producción": "|".join((
        rf"\bVPS\b.*\b{PROD}\b",
        rf"\b{PROD}\b.*\bVPS\b",
        rf"\b(?:entorno|servidor)\s+de\s+{PROD}\b",
        rf"\bdespl[ie]+g\w*\s+(?:a|en)\s+{PROD}\b",
    )),
}
COUNT = re.compile(r"\b(\d+)\**\s+\**escenarios\b", re.I)
IGNORED = ("docs/evidencias/", ".claude/")
EXCEPTIONS = "scripts/ci_docs_excepciones.json"


def total_scenarios(root: Path) -> int:
    r = subprocess.run([sys.executable, "-B", str(root / "scripts" / "trazabilidad.py")],
                       capture_output=True, text=True)
    m = re.search(r"\*\*Total:\*\*\s*(\d+)", r.stdout)
    if not m or int(m.group(1)) == 0:
        raise ValueError("trazabilidad.py no dio la línea «**Total:** N»")
    return int(m.group(1))


def load_exceptions(root: Path) -> list[tuple[str, str]]:
    entries = json.loads((root / EXCEPTIONS).read_text(encoding="utf-8"))
    for e in entries:
        if e.get("termino") not in TERMS or not e.get("archivo") or not e.get("motivo"):
            raise ValueError(f"excepción inválida (archivo, termino conocido y motivo): {e}")
    return [(e["archivo"], e["termino"]) for e in entries]


def markdown_files(root: Path) -> list[str]:
    out = subprocess.run(["git", "-C", str(root), "ls-files", "-z", "--", "*.md"],
                         capture_output=True, check=True).stdout.decode()
    return [f for f in out.split("\0") if f and not f.startswith(IGNORED)]


def check(root: Path) -> list[str]:
    total, exceptions, files = total_scenarios(root), load_exceptions(root), markdown_files(root)
    if not files:
        return ["no hay archivos *.md en git"]
    errors = []
    for name in files:
        allowed = {term for pattern, term in exceptions if fnmatch.fnmatchcase(name, pattern)}
        for number, line in enumerate((root / name).read_text(encoding="utf-8").splitlines(), 1):
            line = line.replace("`produccion`", "")  # git tag of the last deployment
            for n in COUNT.findall(line):
                if int(n) != total:
                    errors.append(f"{name}:{number} dice {n} escenarios; trazabilidad da {total}")
            for term, pattern in TERMS.items():
                if term not in allowed and re.search(pattern, line, re.I):
                    errors.append(f"{name}:{number} término prohibido «{term}»")
    return errors


def main() -> int:
    root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent
    try:
        errors = check(root)
    except (OSError, ValueError, AttributeError, subprocess.CalledProcessError) as e:
        errors = [str(e)]
    for e in errors:
        print(f"✗ {e}")
    if errors:
        return 1
    print("✓ documentación: recuento de escenarios y términos correctos")
    return 0


if __name__ == "__main__":
    sys.exit(main())
