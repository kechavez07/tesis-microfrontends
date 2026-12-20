#!/usr/bin/env bash
# Único comando que la clave de GitHub Actions puede ejecutar (forced command).
# Acepta: "deploy <sha40>" | "rollback" | "estado"
set -euo pipefail
read -r accion arg <<<"${SSH_ORIGINAL_COMMAND:-}"
case "$accion" in
  deploy)   [[ "$arg" =~ ^[0-9a-f]{40}$ ]] || { echo "SHA inválido"; exit 2; }; exec /opt/plataforma/bin/deploy.sh "$arg" ;;
  rollback) exec /opt/plataforma/bin/rollback.sh ;;
  estado)   cat /opt/plataforma/current.sha 2>/dev/null; docker compose -p plataforma ps --format '{{.Service}} {{.Health}}' ;;
  *)        echo "acción no permitida"; exit 2 ;;
esac
