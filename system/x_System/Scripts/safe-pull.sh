#!/usr/bin/env bash
_harness=$(CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]:-$0}")/../.." && pwd)
# safe-pull.sh: pull the vault without --autostash.
#
# Why: once a task job ran `git pull --rebase --autostash` mid-refresh;
# the stash pop conflicted and the markers were committed and pushed.
#
# Behaviour:
#   * Tracked files have uncommitted changes -> skip the pull (exit 3). Callers
#     commit their own paths first; anything else belongs to another agent and
#     vault-sync carries it. Never stash, reset or discard.
#   * Clean tree -> fetch, then: fast-forward if no local commits; plain merge
#     if local commits contain a merge or exceed SAFE_PULL_MAX_REBASE (50);
#     otherwise rebase. On failure abort (retrying while another
#     git writer holds index.lock); both sides stay in their commits; alert
#     #errors (exit 1).
#   * A leftover conflicted stash pop (unmerged paths) also alerts #errors.
#   * Holds the same .git/vault-sync.lock as vault-sync (waits up to 90s) so the
#     every-minute sync never runs git in the middle of this pull.
# Usage: safe-pull.sh [repo_dir]   (default: the vault)
set -u
REPO="${1:-$_harness}"
cd "$REPO" || exit 1
# A folder shared by several computers takes in changes one way only, so scripts from another computer wait for a yes.
[ -f x_System/Assistant/network.json ] && exec .harness/bin/harness network sync
git rev-parse --abbrev-ref '@{u}' >/dev/null 2>&1 || exit 0      # no copy elsewhere to take changes from
if [ "${2:-}" != --lock-held ]; then
    exec "$_harness"/x_System/Scripts/hook-python - "$0" "$REPO" <<'PYTHON'
import fcntl, os, sys, time
fd = os.open('.git/vault-sync.lock', os.O_CREAT | os.O_RDWR, 0o600)
deadline = time.time() + 90
while True:
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB); break
    except BlockingIOError:
        if time.time() > deadline:
            print('safe-pull: vault-sync busy for 90s, skipping pull', file=sys.stderr); raise SystemExit(3)
        time.sleep(2)
os.set_inheritable(fd, True)
os.execv('/bin/bash', ['/bin/bash', sys.argv[1], sys.argv[2], '--lock-held'])
PYTHON
fi
SEND="$REPO/x_System/Scripts/notify.py"
ERRORS=YOUR_ERRORS_CHANNEL_ID
alert() {
    python3 "$SEND" --channel-id "$ERRORS" --message "safe-pull on $(hostname -s) in $REPO: $1" >/dev/null 2>&1 || true
    echo "safe-pull: $1" >&2
}
UNMERGED=$(git diff --name-only --diff-filter=U | head -8 | tr '\n' ' ')
if [ -n "$UNMERGED" ]; then
    alert "unmerged files present (likely a conflicted stash pop), not pulling: $UNMERGED"
    exit 1
fi
if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
    echo "safe-pull: tracked changes present, skipping pull (commit your paths first)" >&2
    exit 3
fi
# Abort an in-progress rebase or merge, retrying while a concurrent git writer
# holds .git/index.lock to avoid leaving the repository mid-rebase.
# Never delete the lock or reset the repository.
abort_op() {
    for _ in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15; do
        if [ -d .git/rebase-merge ] || [ -d .git/rebase-apply ]; then
            git rebase --abort 2>/dev/null && return 0
        elif [ -f .git/MERGE_HEAD ]; then
            git merge --abort 2>/dev/null && return 0
        else
            return 0
        fi
        sleep 2
    done
    return 1
}
if [ -d .git/rebase-merge ] || [ -d .git/rebase-apply ] || [ -f .git/MERGE_HEAD ]; then
    alert "a rebase or merge is already in progress, not pulling; resolve or abort it by hand"
    exit 1
fi
UPSTREAM=$(git rev-parse --abbrev-ref --symbolic-full-name '@{u}' 2>/dev/null)
if [ -z "$UPSTREAM" ]; then
    alert "current branch has no upstream, not pulling"
    exit 1
fi
if ! git fetch -q "${UPSTREAM%%/*}"; then
    alert "git fetch failed (network or remote); nothing changed locally"
    exit 1
fi
AHEAD=$(git rev-list --count "$UPSTREAM..HEAD")
BEHIND=$(git rev-list --count "HEAD..$UPSTREAM")
[ "$BEHIND" -eq 0 ] && exit 0
MERGES=$(git rev-list --merges --count "$UPSTREAM..HEAD")
MAX_REBASE="${SAFE_PULL_MAX_REBASE:-50}"
if [ "$AHEAD" -eq 0 ]; then
    MODE=ff
elif [ "$MERGES" -gt 0 ] || [ "$AHEAD" -gt "$MAX_REBASE" ]; then
    MODE=merge   # rebasing merges or hundreds of commits breaks partway
else
    MODE=rebase
fi
case "$MODE" in
    ff)     git merge --ff-only -q "$UPSTREAM" ;;
    merge)  git -c merge.autoStash=false merge --ff --no-edit -q --no-autostash "$UPSTREAM" ;;
    rebase) git -c rebase.autoStash=false rebase -q --no-autostash "$UPSTREAM" ;;
esac
RC=$?
if [ "$RC" -ne 0 ]; then
    FILES=$(git diff --name-only --diff-filter=U | head -8 | tr '\n' ' ')
    if abort_op; then
        alert "$MODE onto $UPSTREAM failed (${FILES:-no conflicted files listed}); aborted cleanly, local commits kept, needs a manual merge"
    else
        alert "$MODE onto $UPSTREAM failed and the abort was blocked by a concurrent git writer; repo is mid-$MODE, run git $MODE --abort by hand"
    fi
    exit 1
fi
exit 0
