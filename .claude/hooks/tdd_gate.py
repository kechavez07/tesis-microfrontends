#!/usr/bin/env python3
"""Hook Stop: puerta de TDD.

Cuando la sesión va a terminar su turno, revisa los cambios de la rama (contra
origin/develop) y del árbol de trabajo. Si en una carpeta de apps/* o services/*
cambió código sin que cambie ninguna prueba de esa misma carpeta, bloquea una vez
y le pide al agente que escriba la prueba (con el ID del escenario) o que explique
por qué no aplica. Si el agente vuelve a parar con el mismo estado, lo deja pasar,
para no atraparlo en un bucle cuando necesita preguntarte algo.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys

PROJECT = os.environ.get("CLAUDE_PROJECT_DIR", os.getcwd())
CODE = re.compile(r"\.(ts|tsx|js|jsx|py|java|kt|php|go)$")
TEST = re.compile(r"(\.spec\.|\.test\.|(^|/)tests?/|(^|/)__tests__/|(^|/)test_[^/]+\.py$|_test\.py$|"
                  r"Test\.java$|Tests\.java$|IT\.java$|Test\.php$|(^|/)src/test/)")
NOT_LOGIC = re.compile(r"(\.config\.|(^|/)(migrations|alembic/versions|database/migrations|db/migration)/|"
                       r"\.d\.ts$|(^|/)(generated|__generated__)/)")
AREA = re.compile(r"^((?:apps|services)/[^/]+)/")


def invoked_by_gga() -> bool:
    """True si algún proceso ancestro es GGA (revisión pre-commit con `claude --print`)."""
    pid = os.getppid()
    while pid > 1:
        try:
            with open(f"/proc/{pid}/cmdline", "rb") as fh:
                argv = [a.decode(errors="ignore") for a in fh.read().split(b"\0") if a]
            with open(f"/proc/{pid}/stat") as fh:
                pid_next = int(fh.read().rsplit(")", 1)[1].split()[1])
        except (OSError, ValueError, IndexError):
            return False
        if any(os.path.basename(a) == "gga" for a in argv[:2]):
            return True
        pid = pid_next
    return False



def git(*args: str) -> str:
    try:
        r = subprocess.run(["git", "-C", PROJECT, *args], capture_output=True, text=True, timeout=10)
        return r.stdout if r.returncode == 0 else ""
    except Exception:
        return ""


def changed_files() -> set[str]:
    files: set[str] = set()
    for base in ("origin/develop", "develop"):
        mb = git("merge-base", base, "HEAD").strip()
        if mb:
            files |= set(git("diff", "--name-only", f"{mb}...HEAD").split())
            break
    files |= set(git("diff", "--name-only", "HEAD").split())
    files |= set(git("ls-files", "--others", "--exclude-standard").split())
    return {f for f in files if f}


def main() -> None:
    try:
        data = json.load(sys.stdin)
    except Exception:
        data = {}
    if data.get("stop_hook_active") or invoked_by_gga():
        return
    branch = git("branch", "--show-current").strip()
    if branch in {"main", "master", "develop", ""}:
        return

    code, tests = {}, {}
    for f in changed_files():
        m = AREA.match(f)
        if not m:
            continue
        area = m.group(1)
        if TEST.search(f):
            tests.setdefault(area, []).append(f)
        elif CODE.search(f) and not NOT_LOGIC.search(f):
            code.setdefault(area, []).append(f)

    sin_pruebas = {a: sorted(fs) for a, fs in code.items() if a not in tests}
    if not sin_pruebas:
        return

    archivos = [f for fs in sin_pruebas.values() for f in fs]
    hashes = git("hash-object", "--", *archivos).split() if archivos else []
    estado = json.dumps({"areas": sin_pruebas, "contenido": hashes}, sort_keys=True)
    digest = hashlib.sha256(estado.encode()).hexdigest()
    gitdir = git("rev-parse", "--git-dir").strip() or ".git"
    marker = os.path.join(gitdir if os.path.isabs(gitdir) else os.path.join(PROJECT, gitdir), "tesis-tdd-gate")
    try:
        if open(marker).read().strip() == digest:
            return  # ya se avisó por este mismo estado
    except OSError:
        pass
    try:
        with open(marker, "w") as fh:
            fh.write(digest)
    except OSError:
        pass

    detalle = "; ".join(f"{a} ({len(fs)} archivo(s), p. ej. {fs[0]})" for a, fs in sin_pruebas.items())
    print(json.dumps({
        "decision": "block",
        "reason": ("Puerta TDD: hay código nuevo o modificado sin ninguna prueba cambiada en la misma carpeta: "
                   f"{detalle}. Escribe primero la prueba que falla (con el ID del escenario en el nombre), "
                   "luego haz que pase. Si de verdad no aplica (refactor sin cambio de comportamiento, "
                   "configuración), explícalo en tu respuesta y termina."),
    }))


if __name__ == "__main__":
    main()
