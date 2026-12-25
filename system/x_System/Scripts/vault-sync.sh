#!/usr/bin/env bash
# Vault sync: commit local changes, pull, push.
# When configured, launchd (com.harness.vault-sync) checks every minute.

CODE_VAULT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
VAULT="${HARNESS_SYNC_ROOT:-$CODE_VAULT}"
SYNC_REPO="${HARNESS_SYNC_REPO:-your-github-user/harness}"
SYNC_BRANCH="${HARNESS_SYNC_BRANCH:-main}"
LOG="${HARNESS_SYNC_LOG:-$CODE_VAULT/x_System/Assistant/logs/vault-sync.log}"
cd "$VAULT" || exit 1
if [ -f x_System/Assistant/network.json ]; then      # several computers share this folder
    echo "This folder is shared by several computers. Use .harness/bin/harness network sync, which looks for keys and private files first." >&2
    exit 1
fi
# Serialize manual and scheduled runs. The OS releases this lock on process exit.
if [ "${1:-}" != --lock-held ]; then
    exec /usr/bin/python3 - "$0" <<'PYTHON'
import fcntl, os, sys
fd = os.open('.git/vault-sync.lock', os.O_CREAT | os.O_RDWR, 0o600)
try:
    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
except BlockingIOError:
    print('Sync already running; this attempt did not verify cloud state.', file=sys.stderr)
    raise SystemExit(75)
os.set_inheritable(fd, True)
os.execv('/bin/bash', ['/bin/bash', sys.argv[1], '--lock-held'])
PYTHON
fi
export GIT_TERMINAL_PROMPT=0
export GIT_SSH_COMMAND='ssh -o BatchMode=yes -o ConnectTimeout=10 -o ServerAliveInterval=15 -o ServerAliveCountMax=2'

echo "$(date '+%Y-%m-%d %H:%M:%S') - sync started" >> "$LOG"

# Never publish a stale main ref while another branch is checked out.
fail_sync() {
    echo "$(date '+%Y-%m-%d %H:%M:%S') - CRITICAL: $*; NOT cloud-synced" | tee -a "$LOG" >&2
    exit 1
}
[ "$(git branch --show-current)" = "$SYNC_BRANCH" ] || fail_sync "checkout is not on the configured branch"
case "$(git remote get-url --push origin)" in
    "git@github.com:$SYNC_REPO.git"|"https://github.com/$SYNC_REPO.git") ;;
    *) fail_sync "unexpected GitHub push destination" ;;
esac
# Never discard any computer's work or abort somebody else's resolution.
if [ -f .git/MERGE_HEAD ] || [ -d .git/rebase-merge ] || [ -d .git/rebase-apply ]; then
    fail_sync "merge/rebase needs resolution; all work preserved"
fi

# The conversation registry is live JSON read by Discord dispatch; merge it with its
# JSON-aware driver (see .gitattributes). Git config is per host, so register it here.
[ -f x_System/Scripts/merge-convo-registry.py ] && \
    git config merge.convo-registry.driver '/usr/bin/python3 x_System/Scripts/merge-convo-registry.py %O %A %B'
[ -f x_System/Scripts/merge-task-note.py ] && \
    git config merge.task-note.driver '/usr/bin/python3 x_System/Scripts/merge-task-note.py %O %A %B %P'
[ -f x_System/Scripts/merge-primeindexer-state.py ] && \
    git config merge.primeindexer-state.driver '/usr/bin/python3 x_System/Scripts/merge-primeindexer-state.py %O %A %B'
[ -f x_System/Scripts/merge-state-json.py ] && \
    git config merge.state-json.driver '/usr/bin/python3 x_System/Scripts/merge-state-json.py %O %A %B %P'
# Files read live by dispatch: conflict markers in them break every thread lookup.
LIVE_FILES="x_System/Assistant/conversations/_registry.json x_System/Assistant/conversations/INDEX.md x_System/Assistant/hive-mind.md"

# Retry transient GitHub network failures, including intermittent port 22
# timeouts that can interrupt pulls and pushes. Conflicts are never retried.
# Last attempt goes over GitHub's official SSH-over-443 endpoint (same keys; host key
# still verified against the known github.com entry) if port 22 is unreliable.
SSH_443="$GIT_SSH_COMMAND -o Hostname=ssh.github.com -o Port=443 -o HostKeyAlias=github.com"
retry_net() {
    local attempt
    for attempt in 1 2 3; do
        if [ "$attempt" = 3 ]; then
            GIT_SSH_COMMAND="$SSH_443" "$@" >> "$LOG" 2>&1 && return 0
        else
            "$@" >> "$LOG" 2>&1 && return 0
        fi
        [ -f .git/MERGE_HEAD ] && return 1
        echo "$(date '+%Y-%m-%d %H:%M:%S') - network step failed (attempt $attempt): $1 $2" >> "$LOG"
        sleep $((attempt * 5))
    done
    return 1
}

# Rotate append-only logs by month before they cross the 5 MB tracked-file warning
# (lossless, current month stays live).
/usr/bin/python3 x_System/Scripts/rotate_jsonl_by_month.py x_System/Assistant/triage/archive-log.jsonl \
    x_System/Assistant/triage/archive >> "$LOG" 2>&1 || true

# A crashed git process can leave .git/index.lock behind and prevent a later
# run from staging changes. Clear it only when it is over 10 minutes old and no git
# process is working in this repo, so a live git command is never interrupted.
# Limit the check to this repository because editors can keep idle git watchers open for
# hours in unrelated directories and prevent stale locks from clearing.
# If lsof cannot answer, assume git is working and leave the lock alone.
git_working_here() {
    pgrep -x git >/dev/null || return 1
    local dirs
    dirs="$(/usr/sbin/lsof -a -c git -d cwd -Fn 2>/dev/null)"
    [ -n "$dirs" ] || return 0
    # Only a process that started before the lock appeared can own it. Frequent
    # read-only "git status" calls can otherwise prevent stale lock cleanup.
    # An unreadable start time counts as working.
    local lock_at line pid="" lstart started
    lock_at="$(stat -f %m .git/index.lock 2>/dev/null)" || return 0
    while IFS= read -r line; do
        case "$line" in
            p*) pid="${line#p}" ;;
            "n$(pwd -P)"|"n$(pwd -P)"/*)
                lstart="$(LC_ALL=C ps -o lstart= -p "$pid" 2>/dev/null | sed 's/ *$//')"
                [ -n "$lstart" ] || continue  # it has already exited
                started="$(LC_ALL=C date -j -f '%a %b %d %T %Y' "$lstart" +%s 2>/dev/null)" || return 0
                [ "$started" -le "$((lock_at + 1))" ] && return 0 ;;
        esac
    done <<< "$dirs"
    return 1
}
if [ -f .git/index.lock ] && [ -n "$(find .git/index.lock -mmin +10 2>/dev/null)" ] && ! git_working_here; then
    rm -f .git/index.lock && echo "$(date '+%Y-%m-%d %H:%M:%S') - removed stale .git/index.lock (over 10 min old, no git process working in this repo)" >> "$LOG"
fi

# Commit any local changes first
if ! git add -A >> "$LOG" 2>&1; then
    echo "$(date '+%Y-%m-%d %H:%M:%S') - staging FAILED (git add error above); leaving changes for the next cycle" >> "$LOG"
    exit 1
fi
# Secret guard on exactly what is about to be committed. Files with findings are
# unstaged (never committed, never printed) and the run fails so #errors hears it.
SECRET_HOLD=0
if command -v gitleaks >/dev/null 2>&1 && ! git diff --cached --quiet; then
    GL_REPORT="$(mktemp -t vault-sync-gitleaks)"
    if ! gitleaks protect --staged --redact --no-banner --exit-code 1 \
            --report-format json --report-path "$GL_REPORT" >/dev/null 2>&1; then
        HELD=$(/usr/bin/python3 -c 'import json,sys; print("\n".join(sorted({f["File"] for f in json.load(open(sys.argv[1]))})))' "$GL_REPORT" 2>/dev/null)
        if [ -n "$HELD" ]; then
            while IFS= read -r f; do [ -n "$f" ] && git reset -q -- "$f"; done <<< "$HELD"
            SECRET_HOLD=1
            echo "$(date '+%Y-%m-%d %H:%M:%S') - SECRET GUARD: held back $(printf '%s\n' "$HELD" | wc -l | tr -d ' ') file(s) with possible credentials: $(printf '%s ' $HELD)" >> "$LOG"
        fi
    fi
    rm -f "$GL_REPORT"
fi
# Never commit conflict markers into the live dispatch files.
MARKER_HOLD=""
for f in $LIVE_FILES; do
    if git diff --cached --quiet -- "$f" 2>/dev/null; then continue; fi
    if git show ":$f" 2>/dev/null | grep -q -E '^(<<<<<<<|>>>>>>>)( |$)'; then
        git reset -q -- "$f"; MARKER_HOLD="$MARKER_HOLD $f"
    fi
done
# Same for any staged Markdown note: hold it back here so the
# pre-commit conflict-marker guard never fails the whole backup commit.
if [ -f x_System/Scripts/check-conflict-markers.py ]; then
    while IFS= read -r -d '' f; do
        case "$f" in *.md) ;; *) continue ;; esac
        if [ -n "$f" ] && git show ":$f" 2>/dev/null | grep -q -E '^<<<<<<<( |$)' \
            && ! python3 x_System/Scripts/check-conflict-markers.py --staged-path "$f" >/dev/null 2>&1; then
            git reset -q -- "$f"; MARKER_HOLD="$MARKER_HOLD $f"
        fi
    done < <(git diff --cached --name-only --diff-filter=ACMR -z)
fi
# New binary assets: the pre-commit asset guard blocks rather
# than silently unstaging, so hold genuinely new binaries back here, by name, and
# alert. Binaries already in git (including ones arriving through a merge) pass.
ASSET_HOLD=""
if [ -f x_System/Assistant/scripts/guard-vault-assets.py ]; then
    ASSET_LIST=$(mktemp)
    if python3 x_System/Assistant/scripts/guard-vault-assets.py --list-new > "$ASSET_LIST" 2>> "$LOG"; then
        while IFS= read -r -d '' f; do
            [ -n "$f" ] || continue
            git reset -q -- "$f"; ASSET_HOLD="$ASSET_HOLD $f"
        done < "$ASSET_LIST"
    else
        echo "$(date '+%Y-%m-%d %H:%M:%S') - ASSET GUARD: --list-new failed; pre-commit hook still blocks new binaries" >> "$LOG"
    fi
    rm -f "$ASSET_LIST"
fi
[ -z "$ASSET_HOLD" ] || echo "$(date '+%Y-%m-%d %H:%M:%S') - ASSET GUARD: held back new binary file(s), move to x_System/Attachments:$ASSET_HOLD" >> "$LOG"
[ -z "$MARKER_HOLD" ] || echo "$(date '+%Y-%m-%d %H:%M:%S') - MARKER GUARD: held back file(s) containing merge conflict markers:$MARKER_HOLD" >> "$LOG"
if ! git diff --cached --quiet; then
    if ! git commit -m "vault backup: $(date '+%Y-%m-%d %H:%M:%S')" >> "$LOG" 2>&1; then
        echo "$(date '+%Y-%m-%d %H:%M:%S') - commit FAILED; preserving staged changes for the next cycle" >> "$LOG"
        exit 1
    fi
    echo "$(date '+%Y-%m-%d %H:%M:%S') - committed local changes" >> "$LOG"
else
    echo "$(date '+%Y-%m-%d %H:%M:%S') - no local changes" >> "$LOG"
fi

# Merge nonconflicting changes. Conflicts must never silently choose one machine.
# safe-merge.sh builds the merge away from the folder, so a merge that cannot land
# never resets files another session is writing during a pull.
merge_remote() {
    git fetch -q origin "$SYNC_BRANCH" >> "$LOG" 2>&1 || retry_net git fetch -q origin "$SYNC_BRANCH" || return 2
    MERGE_OUT=$(bash "$CODE_VAULT/x_System/Scripts/safe-merge.sh" FETCH_HEAD "Merge branch '$SYNC_BRANCH' of github.com:$SYNC_REPO" 2>&1)
    local rc=$?
    [ -z "$MERGE_OUT" ] || printf '%s\n' "$MERGE_OUT" >> "$LOG"
    [ "$rc" -eq 0 ] && return 0
    return 1
}
merge_remote
case $? in
    0) ;;
    2) fail_sync "pull failed (network or remote); all work preserved" ;;
    *)  # Name the files so the #errors alert is actionable instead of a silent stall.
        FILES=$(printf '%s\n' "$MERGE_OUT" | sed -n 's/^CONFLICT: //p' | head -8 | tr '\n' ' ')
        [ -z "$FILES" ] || fail_sync "merge conflict in ${FILES% }; nothing merged, both sides kept in their commits, needs a manual merge"
        FILES=$(printf '%s\n' "$MERGE_OUT" | sed -n 's/^\t//p' | head -8 | tr '\n' ' ')
        [ -n "${FILES% }" ] || fail_sync "merge step failed: $(printf '%s\n' "$MERGE_OUT" | tail -1); all work preserved"
        fail_sync "pull blocked by files edited during this cycle: ${FILES% }; all work preserved, the next cycle commits them and retries" ;;
esac

# Verify privacy even when another checkout has no installed pre-push hook.
if [ "$VAULT" != "$CODE_VAULT" ]; then
    "$CODE_VAULT/.git/hooks/pre-push" origin "$(git remote get-url --push origin)" >> "$LOG" 2>&1 || \
        fail_sync "private repository verification failed"
fi
# Push the checked-out branch, never some other local ref.
# The other host pushes every minute too. When it lands between our pull and push,
# pull again instead of repeating a push that cannot succeed.
push_branch() {
    local round
    for round in 1 2 3; do
        git push origin "$SYNC_BRANCH" >> "$LOG" 2>&1 && return 0
        git fetch -q origin "$SYNC_BRANCH" >> "$LOG" 2>&1 || break
        git merge-base --is-ancestor FETCH_HEAD HEAD && break   # remote did not move: a network failure
        echo "$(date '+%Y-%m-%d %H:%M:%S') - GitHub moved during this cycle, pulling again (round $round)" >> "$LOG"
        merge_remote || return 1
    done
    retry_net git push origin "$SYNC_BRANCH"
}
push_branch || {
    echo "$(date '+%Y-%m-%d %H:%M:%S') - CRITICAL: GitHub push failed; local work is NOT cloud-synced" | tee -a "$LOG" >&2
    exit 1
}

# A successful local command is not proof that the cloud holds this checkout.
LOCAL_HEAD=$(git rev-parse HEAD) || fail_sync "cannot read local commit"
REMOTE_HEAD=$(git ls-remote --exit-code origin "refs/heads/$SYNC_BRANCH" 2>/dev/null) || { sleep 5; REMOTE_HEAD=$(GIT_SSH_COMMAND="$SSH_443" git ls-remote --exit-code origin "refs/heads/$SYNC_BRANCH"); } || fail_sync "remote readback failed"
REMOTE_HEAD=${REMOTE_HEAD%%[[:space:]]*}
[ "$REMOTE_HEAD" = "$LOCAL_HEAD" ] || fail_sync "cloud branch differs from local branch"
# The pushed commit is verified. In a busy vault other sessions keep writing, so
# edits that land after the commit are normal and go out next cycle; they are not
# a failure of this cycle. Treating them as failures creates false alarms.
LATE=$(git status --porcelain | wc -l | tr -d ' ')
echo "$(date '+%Y-%m-%d %H:%M:%S') - sync complete; verified GitHub $SYNC_BRANCH=$REMOTE_HEAD; $LATE later edit(s) queued for next cycle" >> "$LOG"
[ "$SECRET_HOLD" = 0 ] || fail_sync "secret guard held back $(printf '%s\n' "$HELD" | head -5 | tr '\n' ';'); review them before they can sync"
[ -z "$MARKER_HOLD" ] || fail_sync "conflict markers in live file(s):$MARKER_HOLD; held back, fix the file content"
[ -z "$ASSET_HOLD" ] || fail_sync "new binary file(s) held back from git:$ASSET_HOLD; move them to x_System/Attachments"
