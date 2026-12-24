#!/usr/bin/env bash
# Despliega un SHA ya construido en CI. Nunca compila en el VPS.
set -euo pipefail
SHA="$1"; BASE=/opt/plataforma; REL="$BASE/releases/$SHA"
set -a; source "$BASE/plataforma.env"; set +a
exec 9>"$BASE/.deploy.lock"; flock -n 9 || { echo "otro despliegue en curso"; exit 1; }
export DEPLOY_LOCK_HELD=1
log() { echo "[$(date -Is)] $*"; }

# 0. bio-svc no se publica en ningún registro: tiene que estar cargada a mano (ver el runbook).
#    `pull` la omite aunque falte, así que se comprueba aquí, antes de escribir o tocar nada.
if ! docker image inspect "bio-svc:$SHA" >/dev/null 2>&1; then
  log "falta la imagen bio-svc:$SHA. Cárgala con 'docker load' y repite el despliegue"; exit 1
fi

# 1. Extraer el paquete de infra de ESTE commit
log "extrayendo bundle $SHA"
mkdir -p "$REL"
docker pull -q "$REGISTRY/infra-bundle:$SHA"
cid=$(docker create "$REGISTRY/infra-bundle:$SHA" x); docker cp "$cid:/compose/." "$REL/"; docker rm "$cid" >/dev/null
: "${BIO_UMBRAL_TAU:?falta BIO_UMBRAL_TAU en plataforma.env}"
printf 'TAG=%s\nREGISTRY=%s\nDOMINIO=%s\nACME_EMAIL=%s\nSECRETS_DIR=%s\nBIO_UMBRAL_TAU=%s\n' "$SHA" "$REGISTRY" "$DOMINIO" "$ACME_EMAIL" "$SECRETS_DIR" "$BIO_UMBRAL_TAU" > "$REL/release.env"
DC="docker compose -p plataforma --env-file $REL/release.env -f $REL/docker-compose.yml -f $REL/docker-compose.prod.yml"

# 2. Descargar imágenes antes de tocar nada (si falla, producción sigue intacta)
log "pull"; $DC pull -q
$DC --profile migrate pull -q

# 3. Respaldo previo a migrar
log "respaldo pre-despliegue"; "$BASE/bin/backup.sh" "pre-$SHA"

# 4. Migraciones (solo hacia adelante, compatibles con la versión anterior: expand/contract)
$DC up -d --wait auth-db bio-db admin-db academico-db biblioteca-db
for m in auth bio admin academico biblioteca; do log "migrando $m"; $DC --profile migrate run --rm "$m-migrate"; done

# 5. Arrancar la nueva versión
log "up"; $DC up -d --remove-orphans --wait --wait-timeout 180 || true

# 6. Healthcheck de extremo a extremo; si falla, rollback automático
ok=0; for _ in $(seq 1 30); do curl -fsS --max-time 5 "$HEALTH_URL" >/dev/null && { ok=1; break; }; sleep 4; done
if [ "$ok" != 1 ]; then
  log "HEALTHCHECK FALLÓ"
  if [ -f "$BASE/current.sha" ]; then
    "$BASE/bin/rollback.sh" "$(cat "$BASE/current.sha")" || log "NO SE PUDO VOLVER al release anterior: sigue en ejecución $SHA, que no responde"
  else log "primer despliegue: no hay a qué volver"; fi
  exit 1
fi

# 7. Registrar versión y limpiar
[ -f "$BASE/current.sha" ] && cp "$BASE/current.sha" "$BASE/previous.sha"
echo "$SHA" > "$BASE/current.sha"
ls -1dt "$BASE"/releases/* | tail -n +6 | xargs -r rm -rf      # conserva 5 releases
# Las imágenes cargadas a mano no se pueden volver a descargar: el prune las deja (LABEL del Dockerfile).
docker image prune -af --filter "until=168h" --filter "label!=ec.tesis.carga=manual" >/dev/null
log "desplegado $SHA"
