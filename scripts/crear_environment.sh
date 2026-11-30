#!/usr/bin/env bash
# Crea el Environment "production" (solo despliega desde main) y explica cómo cargar sus secretos.
# Los secretos NO los pone este script ni un agente: los escribe la persona con `gh secret set`.
# Uso: bash scripts/crear_environment.sh [usuario-revisor]
#   usuario-revisor: opcional; añade "Required reviewers" (en repos privados requiere GitHub Pro).
set -euo pipefail
REPO="$(gh repo view --json nameWithOwner -q .nameWithOwner)"
REVISOR="${1:-}"

if [ -n "$REVISOR" ]; then
  ID="$(gh api "users/$REVISOR" -q .id)"
  REVIEWERS="[{\"type\":\"User\",\"id\":$ID}]"
else
  REVIEWERS="[]"
fi

gh api -X PUT "repos/$REPO/environments/production" --input - >/dev/null <<JSON
{
  "reviewers": $REVIEWERS,
  "deployment_branch_policy": { "protected_branches": false, "custom_branch_policies": true }
}
JSON
# Solo la rama main puede desplegar en production
EXISTE="$(gh api "repos/$REPO/environments/production/deployment-branch-policies" -q '.branch_policies[] | select(.name=="main") | .id' || true)"
[ -n "$EXISTE" ] || gh api -X POST "repos/$REPO/environments/production/deployment-branch-policies" -f name=main -f type=branch >/dev/null
echo "Environment 'production' listo en $REPO (solo rama main${REVISOR:+, revisor $REVISOR})."

cat <<'TXT'

Carga ahora los secretos TÚ MISMO (no los pegues en el chat con un agente):

  # 1. Clave dedicada a despliegues (sin passphrase), fuera del repo
  ssh-keygen -t ed25519 -N "" -C "gh-actions-deploy" -f ~/.ssh/tesis_deploy
  # 2. Secretos del Environment
  gh secret set VPS_HOST        --env production --body "<ip-o-dominio>"
  gh secret set VPS_SSH_KEY     --env production < ~/.ssh/tesis_deploy
  ssh-keyscan -t ed25519 <ip-o-dominio> | gh secret set VPS_KNOWN_HOSTS --env production
  # 3. En el VPS (como root): sudo bash infra/vps/bootstrap.sh "$(cat ~/.ssh/tesis_deploy.pub)"
TXT
