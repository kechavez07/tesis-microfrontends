#!/usr/bin/env bash
# Uso: comprobar-bio-svc.sh <sha>. Sale con 0 solo si bio-svc:<sha> es la imagen `runtime`.
# La llaman deploy.sh y rollback.sh antes de escribir o tocar nada. La etapa `runtime-ci` (la que
# produce un `docker build` sin --target) lleva un comparador falso que aceptaría rostros ajenos.
set -euo pipefail
IMG="bio-svc:$1"
rechazar() { echo "$*" >&2; exit 1; }
RECONSTRUIR="constrúyela con --target runtime y cárgala con 'docker load'"

docker image inspect "$IMG" >/dev/null 2>&1 || rechazar "falta la imagen $IMG. Cárgala con 'docker load'"

carga=$(docker image inspect "$IMG" --format '{{index .Config.Labels "ec.tesis.carga"}}') \
  || rechazar "no se pudo comprobar $IMG: no se leyó su etiqueta"
[ "$carga" != ci ] || rechazar "$IMG es una imagen de prueba: $RECONSTRUIR"
[ "$carga" = manual ] || rechazar "$IMG no es la imagen runtime (ec.tesis.carga='$carga'): $RECONSTRUIR"

# El contenido manda sobre la etiqueta. `test` sale con 0 si app/fakes no existe y con 1 si existe;
# cualquier otro código significa que no se comprobó nada, y también se rechaza.
codigo=0
docker run --rm --network none --pull never --read-only --cap-drop ALL \
  --entrypoint test "$IMG" ! -e /app/app/fakes || codigo=$?
case "$codigo" in
  0) ;;
  1) rechazar "$IMG es una imagen de prueba: $RECONSTRUIR" ;;
  *) rechazar "no se pudo comprobar $IMG (docker run salió con $codigo)" ;;
esac
