#!/usr/bin/env bash
# Verificación estática del repositorio: lo mismo que revisaría el CI, sin necesitar GitHub.
# Uso: bash scripts/verificar_repo.sh [--estricto]
#   --estricto  también falla si falta alguna herramienta opcional (actionlint, shellcheck, docker).
# Salida: una línea ✓/✗/– por comprobación y código 1 si alguna falló.
set -uo pipefail
export PYTHONDONTWRITEBYTECODE=1   # ni los hooks ni los scripts dejan __pycache__ en el árbol
cd "$(git rev-parse --show-toplevel)" || exit 2
ESTRICTO="${1:-}"
fallos=0; omitidos=0
ok()   { echo "  ✓ $*"; }
mal()  { echo "  ✗ $*"; fallos=$((fallos+1)); }
omit() { echo "  – $* (omitido)"; omitidos=$((omitidos+1)); [ "$ESTRICTO" = "--estricto" ] && fallos=$((fallos+1)); }
tiene() { command -v "$1" >/dev/null 2>&1; }

echo "Estructura"
for p in CLAUDE.md .claude/settings.json .claude/hooks/guard.py .claude/hooks/ownership.py .claude/hooks/tdd_gate.py \
         openspec/config.yaml contracts/token-interno/contrato.md contracts/shell-api.md tests/acceptance/package-lock.json \
         .github/workflows/ci.yml .github/workflows/pr-convenciones.yml .github/workflows/cd.yml \
         .github/rulesets/main.json .github/rulesets/develop.json .github/filters.yml .github/unidades.json \
         infra/compose/docker-compose.yml infra/edge/Caddyfile infra/secrets/generar.sh Makefile; do
  [ -e "$p" ] && ok "$p" || mal "falta $p"
done
for u in apps/shell apps/mf-sso apps/mf-admin apps/mf-academico apps/mf-biblioteca \
         services/bff services/auth-svc services/bio-svc services/admin-svc services/academico-svc services/biblioteca-svc; do
  falt=""; for f in Makefile Dockerfile CLAUDE.md .dockerignore; do [ -e "$u/$f" ] || falt="$falt $f"; done
  [ -z "$falt" ] && ok "$u (Makefile, Dockerfile, CLAUDE.md, .dockerignore)" || mal "$u: falta$falt"
done
n=$(find . -name '*.nuevo' -not -path './node_modules/*' | wc -l)
[ "$n" -eq 0 ] && ok "sin archivos .nuevo pendientes" || mal "$n archivos .nuevo sin fusionar: $(find . -name '*.nuevo' | head -5 | tr '\n' ' ')"

echo "Sintaxis"
python3 - <<'PY' && ok "YAML y JSON válidos" || mal "YAML o JSON inválido"
import glob, json, sys
try:
    import yaml
except ImportError:
    yaml = None
bad = 0
for f in glob.glob("**/*.json", recursive=True) + glob.glob(".github/**/*.json", recursive=True) + glob.glob(".claude/**/*.json", recursive=True):
    if "node_modules" in f: continue
    try: json.load(open(f))
    except Exception as e: print("   ", f, e); bad += 1
if yaml:
    class Loader(yaml.SafeLoader): pass
    for tag in ("!override", "!reset"):   # etiquetas de fusión de Docker Compose
        Loader.add_constructor(tag, lambda loader, node: None)
    for f in glob.glob("**/*.y*ml", recursive=True) + glob.glob(".github/**/*.y*ml", recursive=True):
        if "node_modules" in f: continue
        try: yaml.load(open(f), Loader=Loader)
        except Exception as e: print("   ", f, e); bad += 1
sys.exit(1 if bad else 0)
PY
for f in .claude/hooks/*.py scripts/*.py; do   # compile() en memoria: py_compile escribiría un .pyc
  python3 -B -c 'import sys; compile(open(sys.argv[1]).read(), sys.argv[1], "exec")' "$f" 2>/dev/null || mal "python no compila: $f"
done
ok "hooks y scripts Python compilan"
python3 - <<'PY' && ok "frontmatter de agentes y reglas" || mal "frontmatter inválido en .claude/"
import glob, re, sys
try:
    import yaml
except ImportError:
    sys.exit(0)
bad = 0
for f in glob.glob(".claude/agents/*.md") + glob.glob(".claude/rules/**/*.md", recursive=True):
    m = re.match(r"---\n(.*?)\n---\n", open(f).read(), re.S)
    if not m: continue
    try: yaml.safe_load(m.group(1))
    except Exception as e: print("   ", f, e); bad += 1
sys.exit(1 if bad else 0)
PY

echo "Lint"
if tiene actionlint; then actionlint >/tmp/al.$$ 2>&1 && ok "actionlint" || { mal "actionlint"; sed 's/^/    /' /tmp/al.$$ | head -20; }; rm -f /tmp/al.$$
else omit "actionlint no instalado (pip install --user actionlint-py)"; fi
if tiene shellcheck; then
  shellcheck -S warning scripts/*.sh infra/secrets/generar.sh infra/vps/*.sh infra/vps/bin/*.sh >/tmp/sc.$$ 2>&1 && ok "shellcheck" || { mal "shellcheck"; head -20 /tmp/sc.$$ | sed 's/^/    /'; }; rm -f /tmp/sc.$$
else omit "shellcheck no instalado (pip install --user shellcheck-py)"; fi

echo "Hooks"
export CLAUDE_PROJECT_DIR="$PWD"
echo '{"tool_name":"Write","tool_input":{"file_path":"'"$PWD"'/apps/shell/x.ts","content":"localStorage.setItem(\"token\",t)"}}' \
  | python3 .claude/hooks/guard.py files 2>/dev/null && mal "guard no bloquea tokens en localStorage" || ok "guard bloquea tokens en localStorage"
echo '{"tool_input":{"command":"git commit --no-verify -m x"}}' | python3 .claude/hooks/guard.py bash 2>/dev/null \
  && mal "guard no bloquea --no-verify" || ok "guard bloquea --no-verify"
echo '{"tool_input":{"file_path":"'"$PWD"'/services/auth-svc/x.py"}}' | python3 .claude/hooks/ownership.py node-backend 2>/dev/null \
  && mal "ownership no bloquea escritura fuera de zona" || ok "ownership bloquea escritura fuera de zona"

echo "SDD / ATDD"
python3 scripts/trazabilidad.py >/tmp/tz.$$ 2>&1 && ok "trazabilidad: $(grep -m1 Total /tmp/tz.$$ | sed 's/\*//g')" || { mal "trazabilidad"; tail -5 /tmp/tz.$$ | sed 's/^/    /'; }; rm -f /tmp/tz.$$

echo "Infraestructura"
if tiene docker && docker compose version >/dev/null 2>&1; then
  T=$(mktemp -d); bash infra/secrets/generar.sh "$T/s" >/dev/null
  export REGISTRY=ghcr.io/verificar/repo TAG=local SECRETS_DIR="$T/s" DOMINIO=localhost ACME_EMAIL=verificar@example.com
  for o in prod ci dev; do
    docker compose -f infra/compose/docker-compose.yml -f "infra/compose/docker-compose.$o.yml" config -q 2>/dev/null \
      && ok "compose $o válido" || mal "compose $o inválido"
  done
  docker compose -f infra/compose/docker-compose.yml -f infra/compose/docker-compose.prod.yml config --format json 2>/dev/null > "$T/c.json" \
    && python3 scripts/ci_compose.py --verificar "$T/c.json" >/dev/null && ok "PLT-001/003/004/007" || mal "ci_compose.py"
  if docker info >/dev/null 2>&1; then
    docker run --rm -e SITE_ADDRESS=localhost -e ACME_EMAIL=a@b.c -v "$PWD/infra/edge/Caddyfile:/etc/caddy/Caddyfile:ro" caddy:2.11.9-alpine \
      caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile >/dev/null 2>&1 && ok "Caddyfile válido" || mal "Caddyfile inválido"
  else omit "Caddyfile (docker sin daemon)"; fi
  rm -rf "$T"
else omit "docker compose no disponible"; fi

echo "Unidades con código"
for u in $(python3 -c 'import json;print(" ".join(v["path"] for v in json.load(open(".github/unidades.json")).values()))'); do
  m=""; for f in package.json requirements.txt pom.xml composer.json; do [ -f "$u/$f" ] && m="$f"; done
  [ -n "$m" ] && echo "  · $u ($m)" || echo "  · $u (sin scaffold)"
done

echo
if [ "$fallos" -eq 0 ]; then echo "RESULTADO: OK ($omitidos omitidos)"; exit 0
else echo "RESULTADO: $fallos fallo(s), $omitidos omitidos"; exit 1; fi
