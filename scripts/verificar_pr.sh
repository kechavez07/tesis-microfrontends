#!/usr/bin/env bash
# Checks branch, title and body before `gh pr create` (issue #77).
# Usage: scripts/verificar_pr.sh <branch> <title> <body-file>
# Exit: 0 all pass, 1 some check failed, 2 missing arguments or file.
# The expressions are copied from .github/workflows/pr-convenciones.yml;
# infra/tests/test_verificar_pr.py fails if the two differ.
export LC_ALL=C   # [a-z] must not match uppercase

RAMA_RE='^(feat|fix|test|refactor|docs|chore|spec|ci|perf)/[a-z0-9-]+/[0-9]+-[a-z0-9-]+$'
HOTFIX_RE='^hotfix/[a-z0-9-]+/[0-9]+-[a-z0-9-]+$'
TIPOS='feat|fix|test|refactor|spec|docs|chore|ci|perf'
ASUNTO_RE='^[a-z0-9].*[^.]$'
ISSUE_RE='(closes|fixes|resolves|refs) #[0-9]+'
ESCENARIO_RE='\[[A-Z]{2,5}-[0-9]{3}\]|Sin escenario:'

if [ "$#" -ne 3 ] || [ ! -f "$3" ] || [ ! -r "$3" ]; then
  echo "uso: $0 <rama> <título> <archivo-del-cuerpo>" >&2
  exit 2
fi
branch=$1 title=$2 body=$3 status=0
fail() { echo "✗ $*"; status=1; }

if [[ $branch =~ $HOTFIX_RE ]]; then
  echo "nota: una rama hotfix/ solo se admite hacia main"
elif ! [[ $branch =~ $RAMA_RE ]]; then
  fail "rama: se espera <tipo>/<área>/<issue>-<slug>"
fi

title_re="^($TIPOS)\(([^()]+)\): (.*)\$"
if ! { [[ $title =~ $title_re ]] && [[ ${BASH_REMATCH[3]} =~ $ASUNTO_RE ]]; }; then
  fail "título: se espera tipo(alcance): descripción, en minúscula y sin punto final"
fi

grep -Eiq "$ISSUE_RE" "$body" || fail "cuerpo: falta 'Closes #N' o 'Refs #N'"
grep -Eq "$ESCENARIO_RE" "$body" || fail "cuerpo: faltan los escenarios [ID] o 'Sin escenario: <motivo>'"

[ "$status" -eq 0 ] && echo "✓ rama, título y cuerpo cumplen pr-convenciones"
exit "$status"
