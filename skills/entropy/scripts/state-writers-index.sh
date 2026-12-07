#!/usr/bin/env bash
# State mode, step 1: for every table with a status-like column, list the raw-SQL writers
# (UPDATE / INSERT INTO / DELETE FROM) per repo.
#
# Usage: state-writers-index.sh <WORK> [worktree name, default sm-audit]
#   <WORK>/status_columns.tsv must exist (header row; col 1 schema, col 2 table).
#   Repos live at $ENTROPY_ROOT/<repo>-worktrees/<worktree name>.
#   Env: ENTROPY_ROOT  directory holding the repos and their -worktrees folders (default: cwd)
#        ENTROPY_REPOS space-separated repo names (required)
#        ENTROPY_GLOBS space-separated pathspecs to search (default: *.ts *.tsx *.py *.mjs *.js)
# Output: <WORK>/writers/<schema.table>.txt, and a hit count per repo on the terminal.
# Incomplete by design: misses ORM calls, query builders and SQL assembled from strings.
set -euo pipefail
WORK=${1:?usage: state-writers-index.sh <WORK> [worktree name]}
WT=${2:-sm-audit}
ROOT=${ENTROPY_ROOT:-$PWD}
REPOS=${ENTROPY_REPOS:?set ENTROPY_REPOS to the space-separated repo names}
read -r -a GLOBS <<< "${ENTROPY_GLOBS:-*.ts *.tsx *.py *.mjs *.js}"
OUT=$WORK/writers
mkdir -p "$OUT"
tables=$(awk -F'\t' 'NR>1 {print $1"."$2}' "$WORK/status_columns.tsv" | sort -u)
for t in $tables; do
  s=${t%%.*}; n=${t##*.}
  : > "$OUT/$t.txt"
  printf "%-44s" "$t"
  for r in $REPOS; do
    d=$ROOT/$r-worktrees/$WT
    if [ ! -d "$d" ]; then printf "%-6s" -; continue; fi
    c=$(cd "$d" && git grep -n -I -i -E \
        "(update|insert[[:space:]]+into|delete[[:space:]]+from)[[:space:]]+(only[[:space:]]+)?\"?${s}\"?\.\"?${n}\"?([^a-z_]|$)" \
        -- "${GLOBS[@]}" ':!*test*' ':!*__tests__*' ':!docs/*' 2>/dev/null \
      | sed "s|^|$r/|" | tee -a "$OUT/$t.txt" | wc -l | tr -d ' ')
    printf "%-6s" "$c"
  done
  echo
done
