#!/usr/bin/env bash
# Configura GitHub para el flujo de la tesis. Ejecutar UNA vez, desde el repo, después de fusionar
# en develop el PR que trae .github/.
#
#   bash scripts/configurar_github.sh            # ajustes del repo + etiquetas + rulesets
#   bash scripts/configurar_github.sh --tablero  # además crea el GitHub Project (Kanban)
#
# Requiere gh con permiso de admin del repo (y scope "project" para --tablero: gh auth refresh -s project).
# La protección de ramas va SOLO por rulesets (.github/rulesets/); no se usa la protección clásica,
# para no tener dos sistemas de reglas superpuestos.
set -euo pipefail
REPO="$(gh repo view --json nameWithOwner -q .nameWithOwner)"
OWNER="${REPO%%/*}"
echo "Repositorio: $REPO"

# --- Requisito de plan ------------------------------------------------------
VIS="$(gh repo view --json visibility -q .visibility)"
if [ "$VIS" = "PRIVATE" ]; then
  echo "AVISO: el repo es privado. Los rulesets y los revisores del Environment en repos privados"
  echo "       requieren GitHub Pro/Team (gratis con GitHub Student Developer Pack). Sin eso, la"
  echo "       llamada a la API de rulesets fallará con 403."
fi

# --- Ajustes del repo ------------------------------------------------------
git ls-remote --exit-code --heads origin develop >/dev/null || { echo "ERROR: no existe origin/develop"; exit 1; }
gh repo edit "$REPO" --default-branch develop --delete-branch-on-merge \
  --enable-squash-merge --enable-merge-commit --enable-rebase-merge=false >/dev/null
gh api -X PATCH "repos/$REPO" -f squash_merge_commit_title=PR_TITLE -f squash_merge_commit_message=PR_BODY >/dev/null
echo "  rama por defecto develop · borrar rama al fusionar · squash (develop) y merge commit (main)"

# --- Etiquetas -------------------------------------------------------------
crear_etiqueta() { gh label create "$1" --color "$2" --description "$3" --force >/dev/null && echo "  etiqueta $1"; }
echo "Etiquetas:"
crear_etiqueta "tipo:spec"   "5319e7" "Cambio SDD en openspec"
crear_etiqueta "tipo:tarea"  "0e8a16" "Tarea de implementación"
crear_etiqueta "tipo:bug"    "d73a4a" "Incumple un escenario o una regla"
crear_etiqueta "tipo:hotfix" "b60205" "Corrección urgente desde main"
for rol in coordinador arquitecto qa-aceptacion revisor-seguridad frontend-react frontend-angular \
           node-backend auth-python biometria java-academico php-biblioteca infra documentador; do
  crear_etiqueta "rol:$rol" "c5def5" "Rol dueño de la tarea"
done

# --- Rulesets --------------------------------------------------------------
echo "Rulesets:"
bash "$(dirname "$0")/aplicar_rulesets.sh"

# --- Tablero (opcional) ----------------------------------------------------
if [[ "${1:-}" == "--tablero" ]]; then
  echo "Tablero:"
  NUM="$(gh project create --owner "$OWNER" --title "Tesis microfrontends" --format json -q .number)"
  gh project field-create "$NUM" --owner "$OWNER" --name "Fase" --data-type SINGLE_SELECT \
    --single-select-options "Especificar,Aceptación,Listo,En curso,En revisión,Integrado" >/dev/null
  gh project field-create "$NUM" --owner "$OWNER" --name "Rol" --data-type SINGLE_SELECT \
    --single-select-options "arquitecto,qa-aceptacion,frontend-react,frontend-angular,node-backend,auth-python,biometria,java-academico,php-biblioteca,infra,documentador" >/dev/null
  gh project link "$NUM" --owner "$OWNER" --repo "$REPO" >/dev/null
  echo "  proyecto #$NUM creado y vinculado. En la web: añade la vista Board agrupada por 'Fase'."
fi
echo "Listo. Crea ahora el Environment 'production' (ver docs/arquitectura/repositorio-y-cicd.md §4)."
