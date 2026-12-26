#!/usr/bin/env python3
"""Hook PreToolUse por rol: cada agente solo escribe en sus carpetas.

Se declara en el frontmatter de cada agente (`.claude/agents/<rol>.md`) como:
  python3 "$CLAUDE_PROJECT_DIR/.claude/hooks/ownership.py" <rol>

Si el agente intenta escribir fuera de su zona, el hook bloquea (exit 2) y le
indica que pida el cambio al coordinador. Las rutas comunes permitidas a todos
son su archivo de aprendizajes y /tmp. Escribir en cualquier otra ruta fuera del
proyecto y de sus worktrees (p. ej. el home) tambien se bloquea; en otro worktree del mismo repo
rige la zona del rol sobre la ruta relativa a ese worktree.
"""
from __future__ import annotations

import fnmatch
import json
import os
import posixpath
import subprocess
import sys

PROJECT = os.environ.get("CLAUDE_PROJECT_DIR", os.getcwd())

ZONAS: dict[str, list[str]] = {
    "coordinador": ["openspec/changes/**", "docs/**", "CLAUDE.md"],
    "arquitecto": ["contracts/**", "openspec/**", "docs/adr/**", "docs/arquitectura/**"],
    "qa-aceptacion": ["tests/**", "docs/evidencias/**"],
    "revisor-seguridad": [],  # solo lectura
    "frontend-react": ["apps/shell/**", "apps/mf-sso/**", "apps/mf-academico/**", "apps/mf-admin/**", "packages/**"],
    "frontend-angular": ["apps/mf-biblioteca/**"],
    "node-backend": ["services/bff/**", "services/admin-svc/**"],
    "auth-python": ["services/auth-svc/**"],
    "biometria": ["services/bio-svc/**"],
    "java-academico": ["services/academico-svc/**"],
    "php-biblioteca": ["services/biblioteca-svc/**"],
    "infra": ["infra/**", ".github/**", "Makefile", ".gitignore", ".gitattributes", ".editorconfig",
              "apps/*/Dockerfile", "services/*/Dockerfile", "services/*/Dockerfile.*", "apps/*/.dockerignore",
              "services/*/.dockerignore", "apps/*/nginx.conf", "services/*/docker/**", "scripts/ci_*", "scripts/verificar_pr.sh"],
    "documentador": ["docs/**", "README.md", "apps/*/README.md", "services/*/README.md"],
}

# Excepciones por archivo: (carpeta exacta, patrón del nombre). El patrón se aplica solo al nombre,
# así que «*» no cruza «/», y distingue mayúsculas y minúsculas.
ARCHIVOS: dict[str, list[tuple[str, str]]] = {
    # Las pruebas de consumidor del bff generan contracts/pact/bff-*.json; el resto de contracts/** es del arquitecto.
    "node-backend": [("contracts/pact", "bff-*.json")],
}

# CLAUDE.md de su propia zona: todos los roles pueden mantener la sección de comandos de su carpeta.


TMP = ("/tmp", "/var/tmp")


def _git(cwd: str, *args: str) -> str:
    try:
        r = subprocess.run(["git", "-C", cwd, *args], capture_output=True, text=True, timeout=5)
    except Exception:
        return ""
    return r.stdout.strip() if r.returncode == 0 else ""


def _common_dir(cwd: str) -> str:
    d = _git(cwd, "rev-parse", "--git-common-dir")
    return os.path.realpath(os.path.join(cwd, d)) if d else ""


def _dir_existente(ap: str) -> str:
    d = ap if os.path.isdir(ap) else os.path.dirname(ap)
    while d and not os.path.isdir(d):
        d = os.path.dirname(d)
    return d


def rel(path: str) -> str | None:
    """Ruta relativa a su worktree (el del proyecto u otro del mismo repositorio).

    None si cae en /tmp; la ruta absoluta (que no coincide con ninguna zona y se bloquea) si cae
    fuera del proyecto, de sus worktrees y de /tmp.
    """
    ap = os.path.realpath(path)
    root = os.path.realpath(PROJECT)
    if ap.startswith(root + os.sep):
        return os.path.relpath(ap, root).replace(os.sep, "/")
    d = _dir_existente(ap)
    top = os.path.realpath(_git(d, "rev-parse", "--show-toplevel")) if d and _git(d, "rev-parse", "--show-toplevel") else ""
    if top and ap.startswith(top + os.sep) and _common_dir(top) and _common_dir(top) == _common_dir(root):
        return os.path.relpath(ap, top).replace(os.sep, "/")  # otro worktree del mismo repo
    if any(ap == t or ap.startswith(t + os.sep) for t in TMP):
        return None  # /tmp: permitido a todos los roles
    return ap


def match(p: str, patterns: list[str]) -> bool:
    for pat in patterns:
        if fnmatch.fnmatch(p, pat):
            return True
        if pat.endswith("/**") and (p == pat[:-3] or p.startswith(pat[:-2])):
            return True
    return False


def match_archivo(p: str, reglas: list[tuple[str, str]]) -> bool:
    carpeta, nombre = posixpath.split(posixpath.normpath(p))
    return any(carpeta == c and fnmatch.fnmatchcase(nombre, n) for c, n in reglas)


def main() -> None:
    rol = sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        data = json.load(sys.stdin)
    except Exception:
        return
    ti = data.get("tool_input", {}) or {}
    path = ti.get("file_path") or ti.get("notebook_path")
    if not path or rol not in ZONAS:
        return
    p = rel(path)
    if p is None:
        return
    permitidas = ZONAS[rol] + [f".claude/rules/aprendizajes/{rol}.md"]
    if match(p, permitidas) or match_archivo(p, ARCHIVOS.get(rol, [])):
        return
    zona = ", ".join(ZONAS[rol]) or "ninguna (rol de solo lectura)"
    print(f"[ownership] BLOQUEADO: el rol '{rol}' no escribe en {p}. Tu zona: {zona}. "
          "Si hace falta un cambio ahí, detente y descríbelo para que el coordinador lo asigne al rol dueño.",
          file=sys.stderr)
    sys.exit(2)


if __name__ == "__main__":
    main()
