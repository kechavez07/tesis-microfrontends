#!/usr/bin/env bash
# Recoge el estado de tu entorno (Claude Code, MCP, Engram, Gentle AI, GGA, git, gh) para revisarlo.
# shellcheck disable=SC2010  # diagnóstico informativo, nombres conocidos
# No imprime secretos. Uso: bash scripts/diagnostico.sh > ~/diagnostico-tesis.txt 2>&1
set -u
sec() { printf '\n===== %s =====\n' "$1"; }
REPO="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"

sec "Claude Code"
command -v claude; claude --version 2>&1
sec "Servidores MCP (claude mcp list)"
( cd "$REPO" && timeout 60 claude mcp list 2>&1 ) || echo "no se pudo listar"
sec "Agentes de usuario (~/.claude/agents)"
ls -1 ~/.claude/agents 2>/dev/null || echo "(ninguno)"
sec "Skills de usuario (~/.claude/skills)"
ls -1 ~/.claude/skills 2>/dev/null | head -50 || echo "(ninguna)"
sec "Marcadores en ~/.claude/CLAUDE.md (Gentle AI)"
grep -nEi 'strict-tdd|sdd|engram|artifact|persona' ~/.claude/CLAUDE.md 2>/dev/null | head -40 || echo "(sin archivo)"
sec "Claves de ~/.claude/settings.json"
python3 - <<'PY' 2>/dev/null || echo "(sin archivo)"
import json, os
s = json.load(open(os.path.expanduser("~/.claude/settings.json")))
print("claves:", sorted(s.keys()))
print("autoMemoryEnabled:", s.get("autoMemoryEnabled", "(por defecto: activada)"))
print("eventos de hooks:", sorted((s.get("hooks") or {}).keys()))
print("plugins:", list((s.get("enabledPlugins") or {}).keys()))
PY
sec "Memoria automática de este repo"
ls -la ~/.claude/projects/ 2>/dev/null | grep -i tesis || echo "(sin carpeta de proyecto)"
for d in ~/.claude/projects/*tesis*/memory; do [ -d "$d" ] && { echo "$d"; ls -la "$d"; }; done
sec "Engram"
command -v engram && engram version 2>&1 | head -3
ls -la ~/.engram 2>/dev/null | head
sec "Gentle AI"
command -v gentle-ai && gentle-ai version 2>&1 | head -3
timeout 60 gentle-ai doctor 2>&1 | tail -25
sec "GGA y hooks de git"
command -v gga; git -C "$REPO" config --get core.hooksPath || echo "core.hooksPath: (por defecto)"
ls -1 "$(git -C "$REPO" rev-parse --git-common-dir)/hooks" 2>/dev/null | grep -v '\.sample$'
ls -la "$REPO"/.gga* 2>/dev/null
sec "Git"
git -C "$REPO" remote -v; git -C "$REPO" branch -a; git -C "$REPO" worktree list
sec "GitHub CLI"
gh auth status 2>&1 | sed -E 's/(Token: ).*/\1***/'
gh repo view --json nameWithOwner,defaultBranchRef,visibility 2>&1
sec "Estructura del repo"
( cd "$REPO" && find . -maxdepth 2 -not -path './.git*' -not -path '*/node_modules*' | sort | head -120 )
sec "Fin"
