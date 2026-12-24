#!/usr/bin/env bash
# Uso: rollback.sh            -> vuelve a previous.sha (rollback manual tras un deploy "exitoso" pero malo)
#      rollback.sh <sha>      -> reaplica ese release (lo usa deploy.sh cuando falla el healthcheck)
# NO revierte migraciones: toda migración debe ser compatible con el código anterior (expand/contract).
set -euo pipefail
BASE=/opt/plataforma
# Mismo candado que deploy.sh (si lo llama deploy.sh, ya lo tiene: el descriptor 9 se hereda)
if [ -z "${DEPLOY_LOCK_HELD:-}" ]; then exec 9>"$BASE/.deploy.lock"; flock -n 9 || { echo "hay un despliegue en curso"; exit 1; }; fi
if [ -n "${1:-}" ]; then OBJ="$1"
else
  OBJ=$(cat "$BASE/previous.sha" 2>/dev/null) || { echo "no hay release anterior"; exit 1; }
fi
REL="$BASE/releases/$OBJ"
# Todo se comprueba antes de escribir current.sha/previous.sha.
[ -d "$REL" ] || { echo "release $OBJ no está en disco"; exit 1; }
if ! docker image inspect "bio-svc:$OBJ" >/dev/null 2>&1; then
  echo "falta la imagen bio-svc:$OBJ: no se puede volver a ese release. Cárgala con 'docker load' y ejecuta rollback.sh" >&2; exit 1
fi
if [ -z "${1:-}" ]; then cp "$BASE/current.sha" "$BASE/previous.sha"; echo "$OBJ" > "$BASE/current.sha"; fi
docker compose -p plataforma --env-file "$REL/release.env" -f "$REL/docker-compose.yml" -f "$REL/docker-compose.prod.yml" \
  up -d --remove-orphans --wait
echo "en ejecución: $OBJ"
