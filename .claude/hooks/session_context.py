#!/usr/bin/env python3
"""Hook SessionStart: añade al contexto la rama, el issue, los cambios SDD activos
y un aviso si la sesión está en una rama protegida. Lo que imprime se agrega al contexto."""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

PROJECT = Path(os.environ.get("CLAUDE_PROJECT_DIR", os.getcwd()))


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
        return subprocess.run(["git", "-C", str(PROJECT), *args], capture_output=True,
                              text=True, timeout=5).stdout.strip()
    except Exception:
        return ""


def main() -> None:
    if invoked_by_gga():
        return
    branch = git("branch", "--show-current") or "(HEAD separado)"
    lines = [f"[contexto tesis] Rama actual: {branch}"]

    m = re.match(r"^(feat|fix|test|refactor|docs|chore|spec|ci|perf|hotfix)/([^/]+)/(\d+)-", branch)
    if m:
        tipo, area, issue = m.groups()
        lines.append(f"[contexto tesis] Tipo: {tipo} · área: {area} · issue #{issue}. "
                     f"Lee el issue con `gh issue view {issue}` antes de empezar.")
    elif branch in {"main", "master", "develop"}:
        lines.append(f"[contexto tesis] '{branch}' es una rama protegida: aquí solo se coordina y se revisa. "
                     "Para programar, crea un worktree con rama nueva desde origin/develop "
                     "con el formato <tipo>/<área>/<issue>-<slug>.")
    else:
        lines.append("[contexto tesis] La rama no sigue el formato <tipo>/<área>/<issue>-<slug>. "
                     "Pide al coordinador el issue correspondiente.")

    changes = PROJECT / "openspec" / "changes"
    activos = sorted(p.name for p in changes.iterdir() if p.is_dir() and p.name != "archive") \
        if changes.exists() else []
    if activos:
        lines.append(f"[contexto tesis] Cambios SDD activos en openspec/changes/: {', '.join(activos)}.")
    else:
        lines.append("[contexto tesis] No hay cambios SDD activos. Una funcionalidad nueva empieza con "
                     "una propuesta en openspec/changes/ (rol arquitecto).")
    lines.append("[contexto tesis] Flujo: especificación → prueba de aceptación (fixme) → prueba que falla → "
                 "código mínimo → refactor → trazabilidad (python3 scripts/trazabilidad.py).")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
