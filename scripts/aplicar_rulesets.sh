#!/usr/bin/env bash
# Aplica .github/rulesets/*.json al repo (crea o actualiza por nombre). Requiere gh con permiso admin.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
REPO=$(gh repo view --json nameWithOwner -q .nameWithOwner)
for f in .github/rulesets/*.json; do
  n=$(jq -r .name "$f")
  id=$(gh api "repos/$REPO/rulesets" -q ".[] | select(.name==\"$n\") | .id" || true)
  if [ -n "$id" ]; then gh api -X PUT "repos/$REPO/rulesets/$id" --input "$f" >/dev/null; echo "actualizado $n"
  else gh api -X POST "repos/$REPO/rulesets" --input "$f" >/dev/null; echo "creado $n"; fi
done
