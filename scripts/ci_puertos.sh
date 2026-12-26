#!/usr/bin/env bash
# Who listens on 80 and 443, the ports edge-proxy publishes (#373). It never stops a process.
# Usage: scripts/ci_puertos.sh registrar   # report and always succeed
#        scripts/ci_puertos.sh esperar     # wait up to 60 s for both to be free, or fail
# SS_CMD is the `ss` command line; the workflow adds root to it so process names are visible.
set -uo pipefail

PUERTOS="80 443"
ESPERA_MAX=60
INTERVALO=2
read -r -a SS <<< "${SS_CMD:-ss}"

# One line per listener on 80 or 443: "<port> <process>". Fails when the table cannot be read.
ocupados() {
  local tabla
  tabla=$("${SS[@]}" -ltnp) || return 1
  awk '{
    n = split($4, parte, ":"); puerto = parte[n]
    if (puerto != "80" && puerto != "443") next
    proceso = "proceso desconocido"
    if (match($0, /users:.*/)) proceso = substr($0, RSTART + 6)
    print puerto, proceso
  }' <<< "$tabla"
}

case "${1:-}" in
  registrar)
    if ! lista=$(ocupados); then
      echo "::warning::no se pudo consultar quién escucha en $PUERTOS"
    elif [ -z "$lista" ]; then
      echo "Puertos ${PUERTOS/ / y } libres"
    else
      while read -r puerto proceso; do
        echo "::warning::el puerto $puerto está ocupado por $proceso"
      done <<< "$lista"
    fi
    ;;
  esperar)
    pasado=0
    while true; do
      if ! lista=$(ocupados); then
        echo "::error::no se pudo consultar quién escucha en $PUERTOS"
        exit 1
      fi
      [ -z "$lista" ] && exit 0
      [ "$pasado" -ge "$ESPERA_MAX" ] && break
      echo "Puertos ocupados tras $pasado s; se vuelve a mirar en $INTERVALO s"
      sleep "$INTERVALO"
      pasado=$((pasado + INTERVALO))
    done
    while read -r puerto proceso; do
      echo "::error::el puerto $puerto sigue ocupado tras $ESPERA_MAX s por $proceso"
    done <<< "$lista"
    exit 1
    ;;
  *)
    echo "uso: $0 registrar|esperar" >&2
    exit 2
    ;;
esac
