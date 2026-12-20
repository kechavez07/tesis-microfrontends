#!/usr/bin/env bash
# pg_dump de cada base, cifrado con age (clave pública). Uso: backup.sh [etiqueta]
# Omite las bases que aún no existen (primer despliegue).
set -euo pipefail
BASE=/opt/plataforma; set -a; source "$BASE/plataforma.env"; set +a
ET="${1:-diario}"; T=$(date +%Y%m%dT%H%M%S); D="$BASE/backups/$T-$ET"; mkdir -p "$D"; chmod 700 "$D"
contenedor() { docker ps -q --filter "label=com.docker.compose.project=plataforma" --filter "label=com.docker.compose.service=$1" | head -1; }
n=0
for db in auth bio admin academico biblioteca; do
  c=$(contenedor "$db-db")
  [ -n "$c" ] || { echo "omitido $db-db (no está en ejecución)"; continue; }
  docker exec "$c" sh -c 'pg_dump -U "$POSTGRES_USER" -Fc "$POSTGRES_DB"' | age -r "$BACKUP_AGE_RECIPIENT" > "$D/$db.dump.age"
  n=$((n+1))
done
# bio-db contiene plantillas (ya cifradas con AES-GCM); además va cifrado con age.
# Retención corta: una plantilla suprimida (LOPDP) desaparece de los respaldos en ≤ BACKUP_RETENCION_DIAS.
find "$BASE/backups" -mindepth 1 -maxdepth 1 -type d -mtime +"$BACKUP_RETENCION_DIAS" -exec rm -rf {} +
[ "$n" -gt 0 ] || rmdir "$D"
echo "$D ($n bases)"
# Copia fuera del VPS (recomendado): rclone copy "$D" remoto:plataforma-backups/
