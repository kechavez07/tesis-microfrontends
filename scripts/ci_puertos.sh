#!/usr/bin/env bash
# Who listens on 80 and 443, the ports edge-proxy publishes (#373). It never stops a process.
# In CI edge-proxy publishes on 127.0.0.1 only, so only that address or a wildcard is in the way.
# Listeners elsewhere are reported as information: outbound-proxy (actions/runner-images#15496)
# holds 127.0.0.2:443 from boot and never leaves, so waiting for it would not help.
# Usage: scripts/ci_puertos.sh registrar   # report and always succeed
#        scripts/ci_puertos.sh esperar     # wait up to 60 s for both to be free, or fail
# SS_CMD is the `ss` command line; the workflow adds root to it so process names are visible.
set -uo pipefail

PUERTOS="80 443"
ESPERA_MAX=60
INTERVALO=2
read -r -a SS <<< "${SS_CMD:-ss}"

# One line per listener on 80 or 443: "<bloquea|informa> <port> <address:port> <process>".
# Fails when the table cannot be read. \r is removed: Actions would read what follows as a new line.
ocupados() {
  local tabla
  tabla=$("${SS[@]}" -ltnp | tr -d '\r') || return 1
  awk '{
    n = split($4, parte, ":"); puerto = parte[n]
    if (puerto != "80" && puerto != "443") next
    direccion = substr($4, 1, length($4) - length(puerto) - 1)
    sub(/%.*/, "", direccion)
    tipo = "informa"
    if (direccion == "127.0.0.1" || direccion == "0.0.0.0" || direccion == "*" || direccion == "[::]")
      tipo = "bloquea"
    proceso = "proceso desconocido"
    if (match($0, /users:.*/)) proceso = substr($0, RSTART + 6)
    print tipo, puerto, $4, proceso
  }' <<< "$tabla"
}

informar() {
  local tipo puerto direccion proceso
  while read -r tipo puerto direccion proceso; do
    [ "$tipo" = informa ] || continue
    echo "información: el puerto $puerto en $direccion lo usa $proceso; no impide publicar en 127.0.0.1"
  done <<< "$1"
}

bloqueantes() {
  grep '^bloquea ' <<< "$1" || true
}

case "${1:-}" in
  registrar)
    if ! lista=$(ocupados); then
      echo "::warning::no se pudo consultar quién escucha en $PUERTOS"
      exit 0
    fi
    informar "$lista"
    ocupantes=$(bloqueantes "$lista")
    if [ -z "$ocupantes" ]; then
      echo "Puertos ${PUERTOS/ / y } libres en 127.0.0.1"
    else
      while read -r _ puerto direccion proceso; do
        echo "::warning::el puerto $puerto está ocupado en $direccion por $proceso"
      done <<< "$ocupantes"
    fi
    ;;
  esperar)
    pasado=0
    while true; do
      if ! lista=$(ocupados); then
        echo "::error::no se pudo consultar quién escucha en $PUERTOS"
        exit 1
      fi
      [ "$pasado" -eq 0 ] && informar "$lista"
      ocupantes=$(bloqueantes "$lista")
      [ -z "$ocupantes" ] && exit 0
      [ "$pasado" -ge "$ESPERA_MAX" ] && break
      echo "Puertos ocupados tras $pasado s; se vuelve a mirar en $INTERVALO s"
      sleep "$INTERVALO"
      pasado=$((pasado + INTERVALO))
    done
    while read -r _ puerto direccion proceso; do
      echo "::error::el puerto $puerto sigue ocupado en $direccion tras $ESPERA_MAX s por $proceso"
    done <<< "$ocupantes"
    exit 1
    ;;
  *)
    echo "uso: $0 registrar|esperar" >&2
    exit 2
    ;;
esac
