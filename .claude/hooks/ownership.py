#!/usr/bin/env python3
"""Hook PreToolUse por rol: cada agente solo escribe en sus carpetas.

Se declara en el frontmatter de cada agente (`.claude/agents/<rol>.md`) como:
  python3 "$CLAUDE_PROJECT_DIR/.claude/hooks/ownership.py" <rol>

Si el agente intenta escribir fuera de su zona, el hook bloquea (exit 2) y le
indica que pida el cambio al coordinador. Las rutas comunes permitidas a todos
son su archivo de aprendizajes y archivos temporales fuera del repo.
"""
from __future__ import annotations

import fnmatch
import json
import os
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
              "services/*/.dockerignore", "apps/*/nginx.conf", "services/*/docker/**", "scripts/ci_*"],
    "documentador": ["docs/**", "README.md", "apps/*/README.md", "services/*/README.md"],
}

# CLAUDE.md de su propia zona: todos los roles pueden mantener la sección de comandos de su carpeta.


def rel(path: str) -> str | None:
    ap = os.path.abspath(path)
    root = os.path.abspath(PROJECT)
    if not ap.startswith(root + os.sep):
        return None  # fuera del repo (p. ej. /tmp): no es asunto de este hook
    return os.path.relpath(ap, root).replace(os.sep, "/")


def match(p: str, patterns: list[str]) -> bool:
    for pat in patterns:
        if fnmatch.fnmatch(p, pat):
            return True
        if pat.endswith("/**") and (p == pat[:-3] or p.startswith(pat[:-2])):
            return True
    return False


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
    if match(p, permitidas):
        return
    zona = ", ".join(ZONAS[rol]) or "ninguna (rol de solo lectura)"
    print(f"[ownership] BLOQUEADO: el rol '{rol}' no escribe en {p}. Tu zona: {zona}. "
          "Si hace falta un cambio ahí, detente y descríbelo para que el coordinador lo asigne al rol dueño.",
          file=sys.stderr)
    sys.exit(2)


if __name__ == "__main__":
    main()
