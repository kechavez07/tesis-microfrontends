#!/usr/bin/env bash
# Restaura UNA base desde un respaldo. Uso: restore.sh <dir-backup> <auth|bio|admin|academico|biblioteca> <clave-privada-age>
set -euo pipefail
DIR="$1"; DB="$2"; KEY="$3"
c=$(docker ps -q --filter "label=com.docker.compose.project=plataforma" --filter "label=com.docker.compose.service=$DB-db" | head -1)
[ -n "$c" ] || { echo "$DB-db no está en ejecución" >&2; exit 1; }
age -d -i "$KEY" "$DIR/$DB.dump.age" | docker exec -i "$c" \
  sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists --no-owner'
