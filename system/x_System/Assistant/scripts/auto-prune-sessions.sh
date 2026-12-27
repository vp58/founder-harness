#!/bin/bash
# auto-prune-sessions.sh: list the branches old Claude Code sessions left behind.
#
# Claude Code Desktop makes a `claude/<name>` branch per session, and removing the
# session leaves the branch. This lists the ones that are no longer needed. A scheduled
# run deletes nothing.
#
#   auto-prune-sessions.sh [folder]            lists them
#   auto-prune-sessions.sh --clean [folder]    lists them, asks, and deletes after a typed yes
#
# On the list: claude/* branches with no open session, no commit for a day, and every
# commit already in the branch you are on. A branch with work that is nowhere else is
# named apart and never deleted here.
set -uo pipefail

CLEAN=0
[ "${1:-}" = "--clean" ] && { CLEAN=1; shift; }
REPO="${1:-__HARNESS_HOME__}"
GIT=/usr/bin/git
LOG="$HOME/.cache/harness/session-prune.log"
AGE_HOURS=24
/bin/mkdir -p "$(dirname "$LOG")"
ts() { /bin/date '+%Y-%m-%d %H:%M:%S'; }

cd "$REPO" 2>/dev/null || { echo "$(ts) ERROR repo not found: $REPO" >> "$LOG"; exit 0; }

# Branches a session still has open are left alone.
OPEN=$("$GIT" worktree list --porcelain 2>/dev/null \
  | /usr/bin/awk '/^branch /{print $2}' | /usr/bin/sed 's#refs/heads/##')

now=$(/bin/date +%s)
done_with=()
unmerged=()
while read -r branch btime; do
  [ -z "$branch" ] && continue
  printf '%s\n' "$OPEN" | /usr/bin/grep -Fqx "$branch" && continue
  [ $(( (now - btime) / 3600 )) -ge "$AGE_HOURS" ] || continue
  if "$GIT" merge-base --is-ancestor "refs/heads/$branch" HEAD 2>/dev/null; then
    done_with+=("$branch")
  else
    unmerged+=("$branch")
  fi
done < <("$GIT" for-each-ref --format='%(refname:short) %(committerdate:unix)' refs/heads/claude/ 2>/dev/null)

echo "$(ts) ${#done_with[@]} old session branch(es) already merged, ${#unmerged[@]} with work that is nowhere else. Nothing deleted." | /usr/bin/tee -a "$LOG"
[ ${#unmerged[@]} -gt 0 ] && printf '  keeps its own work: %s\n' "${unmerged[@]}"
[ ${#done_with[@]} -gt 0 ] || exit 0
printf '  merged, can go: %s\n' "${done_with[@]}"
if [ "$CLEAN" != 1 ]; then
  echo "To delete the merged ones: x_System/Assistant/scripts/auto-prune-sessions.sh --clean"
  exit 0
fi
[ -t 0 ] || { echo "Nothing was deleted: run this in a terminal, so you can answer."; exit 1; }
read -r -p "Delete the merged ones? Type yes to delete, anything else keeps them: " answer
[ "$answer" = "yes" ] || { echo "Nothing was deleted."; exit 0; }
for branch in "${done_with[@]}"; do
  echo "$(ts) deleting $branch (tip $("$GIT" rev-parse "$branch" 2>/dev/null))" >> "$LOG"
  "$GIT" merge-base --is-ancestor "refs/heads/$branch" HEAD && "$GIT" branch -D "$branch"
done
