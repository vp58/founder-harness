#!/bin/bash
# auto-prune-sessions.sh: prevent Claude Code session-branch drift.
#
# Claude Code Desktop creates a `claude/<name>` worktree + branch per session.
# Removing the worktree leaves the branch behind, so they accumulate and each
# shows a stale "Create PR" diff against main. This prunes the leftovers.
#
# Safety: a branch with a LIVE worktree (active session) is never touched.
# Only claude/* branches with no worktree AND no commit in >24h are deleted.
# Every deletion is logged with the tip SHA (recoverable from reflog ~90 days).
set -uo pipefail

REPO="${1:-__HARNESS_HOME__}"
GIT=/usr/bin/git
LOG="$HOME/.cache/harness/session-prune.log"
AGE_HOURS=24
/bin/mkdir -p "$(dirname "$LOG")"
ts() { /bin/date '+%Y-%m-%d %H:%M:%S'; }

cd "$REPO" 2>/dev/null || { echo "$(ts) ERROR repo not found: $REPO" >> "$LOG"; exit 0; }

# 1. Drop worktree admin entries whose directories were already removed.
"$GIT" worktree prune 2>>"$LOG"

# 2. Branches backing a live worktree are protected (active sessions).
PROTECTED=$("$GIT" worktree list --porcelain 2>/dev/null \
  | /usr/bin/awk '/^branch /{print $2}' | /usr/bin/sed 's#refs/heads/##')

now=$(/bin/date +%s)
pruned=0
while read -r branch btime; do
  [ -z "$branch" ] && continue
  if printf '%s\n' "$PROTECTED" | /usr/bin/grep -qx "$branch"; then
    continue
  fi
  age_h=$(( (now - btime) / 3600 ))
  if [ "$age_h" -ge "$AGE_HOURS" ]; then
    sha=$("$GIT" rev-parse "$branch" 2>/dev/null)
    echo "$(ts) prune $branch (age ${age_h}h, tip ${sha})" >> "$LOG"
    "$GIT" branch -D "$branch" >>"$LOG" 2>&1 && pruned=$((pruned+1))
  fi
done < <("$GIT" for-each-ref --format='%(refname:short) %(committerdate:unix)' refs/heads/claude/ 2>/dev/null)

echo "$(ts) done: pruned ${pruned} stale claude/* branch(es)" >> "$LOG"
exit 0
