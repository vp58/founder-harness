#!/bin/sh
# Install the vault asset guard as the active pre-commit hook in BLOCK-NEW
# mode.
#
# Why this installer exists: core.hooksPath points at .git/hooks (an untracked
# directory). So the live hook must live at .git/hooks/pre-commit, which git does NOT track. Run this script
# once per clone / machine to (re)install the hook. It is idempotent.
#
# The hook calls guard-vault-assets.py --warn-unstage, which fails the commit
# by name when a staged binary asset is new to git (not in HEAD or any
# merge/rebase/cherry-pick parent). It never unstages, so merges can no longer
# silently drop tracked binaries. vault-sync holds new binaries back first.
set -e

REPO_ROOT="$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
HOOKS_DIR="$(git -C "$REPO_ROOT" rev-parse --git-path hooks)"
HOOK="$HOOKS_DIR/pre-commit"

mkdir -p "$HOOKS_DIR"
if [ -e "$HOOK" ] && ! grep -q 'This file is NOT tracked by git; reinstall it with' "$HOOK"; then
  echo "You already have a pre-commit hook of your own, so nothing was changed: $HOOK" >&2
  echo "Ask your agent to add the checks from $0 to it, or rename yours and run this again." >&2
  exit 1
fi
NEW="$(mktemp)"
cat > "$NEW" <<'HOOK_EOF'
#!/bin/sh
# Vault asset guard, BLOCK-NEW mode.
# Fails the commit, naming each file, when a staged binary asset (video, image,
# archive, PDF, etc.) is genuinely new to git. Binaries already in HEAD or in any
# merge/rebase/cherry-pick parent pass, so merges keep tracked files. It never
# unstages anything. vault-sync holds new binaries back itself and alerts, so
# the backup commit is never failed by this guard.
# This file is NOT tracked by git; reinstall it with
# x_System/Assistant/scripts/install-guard-hook.sh after a fresh clone.
REPO="$(git rev-parse --show-toplevel)"
python3 "$REPO/x_System/Assistant/scripts/guard-vault-assets.py" --warn-unstage || exit 1
# Skill resolver auto-regeneration: when any SKILL.md is staged,
# rebuild skills.json, _index.md and RESOLVER.md and stage them. Never fails.
if git diff --cached --name-only | grep -q '^x_System/Skills/.*SKILL\.md$'; then
  python3 "$REPO/x_System/Assistant/bootstrap/build_skills.py" >/dev/null 2>&1 && \
    git add "$REPO/x_System/Skills/skills.json" "$REPO/x_System/Skills/_index.md" "$REPO/x_System/Skills/RESOLVER.md" "$REPO/x_System/Assistant/bootstrap/skill_subjects.yaml" 2>/dev/null || true
fi
# Conflict-marker guard: the ONE hard fail. Refuses staged .md files
# with <<<<<<< / ======= / >>>>>>> markers. vault-sync holds such files back before
# committing, so this never blocks the backup.
if [ -f "$REPO/x_System/Scripts/check-conflict-markers.py" ]; then
  python3 "$REPO/x_System/Scripts/check-conflict-markers.py" --staged || exit 1
fi
exit 0
HOOK_EOF
if [ -e "$HOOK" ] && ! cmp -s "$HOOK" "$NEW"; then      # lines you added stay in a copy, and no copy is replaced
  n=1
  while [ -e "$HOOK.before-$n" ]; do n=$((n + 1)); done
  cp "$HOOK" "$HOOK.before-$n"
  echo "Your earlier version is kept: $HOOK.before-$n"
fi
cat "$NEW" > "$HOOK"
rm -f "$NEW"

chmod +x "$HOOK"
echo "Installed block-new pre-commit hook at: $HOOK"

# Pre-push conflict-marker guard. Inserted after the shebang of any
# existing pre-push hook, idempotent.
PUSH="$HOOKS_DIR/pre-push"
[ -f "$PUSH" ] || printf '#!/bin/bash\nexit 0\n' > "$PUSH"
if ! grep -q 'check-conflict-markers.py' "$PUSH"; then
  { head -n 1 "$PUSH"
    cat <<'PUSH_EOF'
# Conflict-marker guard: refuse pushing .md files with git markers.
_CM_REPO="$(git rev-parse --show-toplevel)"
if [ -f "$_CM_REPO/x_System/Scripts/check-conflict-markers.py" ]; then
  python3 "$_CM_REPO/x_System/Scripts/check-conflict-markers.py" --push || exit 1
fi
PUSH_EOF
    tail -n +2 "$PUSH"; } > "$PUSH.tmp" && mv "$PUSH.tmp" "$PUSH"
fi
chmod +x "$PUSH"
echo "Ensured conflict-marker guard in pre-push hook at: $PUSH"
