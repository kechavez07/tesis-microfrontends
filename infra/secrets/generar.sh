#!/usr/bin/env bash
# Genera secretos aleatorios en el directorio indicado (no sobrescribe los existentes).
#
# Permisos: el DIRECTORIO queda en 700 y los ARCHIVOS en 644. Compose sin Swarm monta cada
# secreto como bind mount con los permisos del host; los contenedores corren con usuarios no
# root (postgres = 70, node = 1000, svc = 10001…) y con 600 no podrían leerlo. La protección en
# el host la da el directorio 700: nadie salvo su dueño (y root) puede entrar.
set -euo pipefail
D="${1:?uso: generar.sh <directorio>}"
mkdir -p "$D"; chmod 700 "$D"
# Se escribe en un temporal: si openssl falla no queda un archivo vacío o a medias que la
# siguiente ejecución daría por bueno. Un archivo vacío de antes se regenera.
gen() {
  [ -f "$D/$1" ] && [ -s "$D/$1" ] && return 0
  local tmp="$D/.$1.tmp"
  if ! eval "$2" > "$tmp" || [ ! -s "$tmp" ]; then
    rm -f "$tmp"; echo "error: no se pudo crear $1" >&2; exit 1
  fi
  chmod 644 "$tmp"; mv -T "$tmp" "$D/$1"; echo "creado $1"
}
gen jwt_signing_key.pem "openssl ecparam -name prime256v1 -genkey -noout | openssl pkcs8 -topk8 -nocrypt"
gen jwt_public_key.pem  "openssl pkey -in '$D/jwt_signing_key.pem' -pubout"   # para bio-svc (no alcanza el JWKS)
gen auth_assertion_signing_key.pem "openssl ecparam -name prime256v1 -genkey -noout | openssl pkcs8 -topk8 -nocrypt"   # ADR-0012: auth-svc firma la aserción
gen auth_assertion_public_key.pem  "openssl pkey -in '$D/auth_assertion_signing_key.pem' -pubout"                          # ADR-0012: bff la verifica
gen auth_supresion_signing_key.pem "openssl ecparam -name prime256v1 -genkey -noout | openssl pkcs8 -topk8 -nocrypt"   # ADR-0019: auth-svc firma el token de supresión
gen auth_supresion_public_key.pem  "openssl pkey -in '$D/auth_supresion_signing_key.pem' -pubout"                          # ADR-0019: bio-svc lo verifica
gen template_key "openssl rand -base64 32"
gen totp_key "openssl rand -base64 32"
for s in redis_password smtp_password admin_password_inicial semillas_password_inicial auth_db_password bio_db_password admin_db_password academico_db_password biblioteca_db_password; do
  gen "$s" "openssl rand -hex 24"
done
