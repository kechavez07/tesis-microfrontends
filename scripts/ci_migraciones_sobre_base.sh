#!/usr/bin/env bash
# Para cada servicio con BD que cambió: aplica las migraciones de la rama base y luego las del PR.
# Detecta migraciones que solo funcionan "desde cero" y romperían producción.
set -euo pipefail
BASE_REF="$1"; UNIDADES="$2"
# Contrato de BD de los servicios (R12): DB_* y DB_PASSWORD_FILE; la contraseña va como fichero montado, no por entorno.
pwfile=$(mktemp); trap 'rm -f "$pwfile"' EXIT
printf '%s' test > "$pwfile"; chmod 644 "$pwfile"   # lo lee el usuario no root del contenedor
for u in $(jq -r '.[] | select(endswith("-svc"))' <<<"$UNIDADES"); do
  p=$(jq -r --arg u "$u" '.[$u].path' .github/unidades.json)
  manifiesto() { for m in package.json requirements.txt pom.xml composer.json; do git cat-file -e "$1:$p/$m" 2>/dev/null && return 0; done; return 1; }
  manifiesto "$BASE_REF" || { echo "$u no tiene código en $BASE_REF, se omite"; continue; }
  manifiesto HEAD || { echo "$u aún no tiene código, se omite"; continue; }
  net="mig-$u"; docker network create "$net" >/dev/null
  docker run -d --rm --name "pg-$u" --network "$net" -e POSTGRES_USER=test -e POSTGRES_PASSWORD=test -e POSTGRES_DB=test postgres:16.16-alpine >/dev/null
  until docker exec "pg-$u" pg_isready -U test >/dev/null 2>&1; do sleep 1; done
  tmp=$(mktemp -d); git archive "$BASE_REF" "$p" | tar -x -C "$tmp"
  docker build -q --target test -t "base/$u" "$tmp/$p" >/dev/null
  docker build -q --target test -t "pr/$u" "$p" >/dev/null
  db=(-e "DB_HOST=pg-$u" -e DB_PORT=5432 -e DB_NAME=test -e DB_USER=test
      -e DB_PASSWORD_FILE=/run/secrets/db_password -v "$pwfile:/run/secrets/db_password:ro")
  echo "== $u: migraciones de $BASE_REF"; docker run --rm --network "$net" "${db[@]}" "base/$u" make migrate
  echo "== $u: migraciones del PR";     docker run --rm --network "$net" "${db[@]}" "pr/$u"   make migrate
  docker rm -f "pg-$u" >/dev/null; docker network rm "$net" >/dev/null
done
