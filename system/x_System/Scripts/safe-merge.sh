#!/usr/bin/env bash
# safe-merge.sh: merge a fetched ref into the current branch of a shared checkout
# without ever resetting files other sessions are writing.
#
# Why: `git merge` in a folder with unsaved edits first saves them aside. When the
# merge cannot start ("local changes would be overwritten"), git hard-resets the
# folder and puts the saved copy back; if a file changed meanwhile, that second step
# fails ("Index was not unstashed") and every unsaved edit is lost. For example,
# a background job lost another session's unsaved records this way.
#
# How: build the merge commit away from the folder (git merge-tree, which uses the
# same .gitattributes drivers), then fast-forward to it. A fast-forward checks every
# file first and refuses, changing nothing, when an unsaved edit is in the way.
#
# Usage: safe-merge.sh <ref> [message]      (run inside the repo)
# Exit: 0 merged or already up to date; 1 conflict (files listed, nothing changed);
#       3 an unsaved edit is in the way (nothing changed, commit it and retry).
set -u
if [ -f "$(git rev-parse --show-toplevel)/x_System/Assistant/network.json" ]; then
    echo "safe-merge: this folder is shared by several computers, so changes come in only through: .harness/bin/harness network sync" >&2
    exit 2
fi
REF="${1:?usage: safe-merge.sh <ref> [message]}"
MSG="${2:-Merge $REF}"
THEIRS=$(git rev-parse --verify --quiet "$REF^{commit}") || { echo "safe-merge: unknown ref $REF" >&2; exit 2; }
if [ -f "$(git rev-parse --git-path MERGE_HEAD)" ]; then
    echo "safe-merge: a merge is already in progress; resolve it first" >&2
    exit 1
fi

# Another session may commit while we build the merge: rebuild on the new HEAD.
for _ in 1 2 3 4 5; do
    OURS=$(git rev-parse HEAD) || exit 2
    git merge-base --is-ancestor "$THEIRS" "$OURS" && exit 0
    if git merge-base --is-ancestor "$OURS" "$THEIRS"; then
        NEW="$THEIRS"
    else
        OUT=$(git merge-tree --write-tree --name-only --no-messages "$OURS" "$THEIRS")
        RC=$?
        if [ "$RC" -eq 1 ]; then
            echo "safe-merge: conflict, nothing changed. Conflicting files:"
            printf '%s\n' "$OUT" | sed 1d | sed '/^$/d; s/^/CONFLICT: /'
            exit 1
        elif [ "$RC" -ne 0 ]; then
            echo "safe-merge: git merge-tree failed (exit $RC), nothing changed" >&2
            exit 2
        fi
        TREE=$(printf '%s\n' "$OUT" | head -1)
        NEW=$(git commit-tree "$TREE" -p "$OURS" -p "$THEIRS" -m "$MSG") || exit 2
    fi
    if ERR=$(git -c merge.autoStash=false merge --ff-only --no-autostash -q "$NEW" 2>&1); then
        exit 0
    fi
    [ "$(git rev-parse HEAD)" = "$OURS" ] || continue
    case "$ERR" in
        *"index.lock"*) sleep 1; continue ;;
    esac
    printf '%s\n' "$ERR"
    echo "safe-merge: an unsaved edit is in the way; nothing changed"
    exit 3
done
echo "safe-merge: another git writer kept the checkout busy; nothing changed" >&2
exit 3
