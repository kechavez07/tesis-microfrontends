#!/usr/bin/env bash
# Para cada servicio con BD que cambió: aplica las migraciones de la rama base y luego las del PR.
# Detecta migraciones que solo funcionan "desde cero" y romperían producción.
set -euo pipefail
BASE_REF="$1"; UNIDADES="$2"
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
  url=postgresql://test:test@pg-$u:5432/test
  echo "== $u: migraciones de $BASE_REF"; docker run --rm --network "$net" -e DATABASE_URL=$url "base/$u" make migrate
  echo "== $u: migraciones del PR";     docker run --rm --network "$net" -e DATABASE_URL=$url "pr/$u"   make migrate
  docker rm -f "pg-$u" >/dev/null; docker network rm "$net" >/dev/null
done
