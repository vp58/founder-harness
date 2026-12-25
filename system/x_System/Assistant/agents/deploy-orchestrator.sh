#!/bin/bash
# deploy-orchestrator.sh - Deploy the orchestrator system
# Run this script to set up the cx-router and supporting infrastructure
#
# Prerequisites:
# - All cx-* sessions already running (cx-tasks, cx-triage, cx-content, cx-admin, cx-chat)
# - Claude Code installed with --permission-mode acceptEdits available
# - Discord plugin configured

set -e

VAULT="__HARNESS_HOME__"
AGENTS_DIR="$VAULT/x_System/Assistant/agents"

echo "=== Orchestrator Deployment ==="

# Step 1: Verify hive-mind.md exists
if [ -f "$VAULT/x_System/Assistant/hive-mind.md" ]; then
  echo "[OK] hive-mind.md exists"
else
  echo "[CREATING] hive-mind.md"
  cat > "$VAULT/x_System/Assistant/hive-mind.md" << 'EOF'
# Hive Mind

Shared append-only log for all cx-* and proj-* agent sessions.

**Format:** `[YYYY-MM-DD HH:MM PT] agent-name: one-line summary`

**Retention:** Keep last 7 days.

---

EOF
fi

# Step 2: Verify agent identity files exist
for agent in cx-router cx-tasks cx-triage cx-content cx-admin proj-template; do
  if [ -f "$AGENTS_DIR/$agent.md" ]; then
    echo "[OK] $agent.md exists"
  else
    echo "[MISSING] $agent.md - run task-helper to regenerate"
    exit 1
  fi
done

# Step 3: Make watchdog executable
chmod +x "$AGENTS_DIR/watchdog.sh"
echo "[OK] watchdog.sh is executable"

# Step 4: List current sessions
echo ""
echo "Current tmux sessions:"
tmux list-sessions 2>&1 | grep -E 'cx-|proj-' || echo "  (none)"

# Step 5: Prompt for cx-router launch
echo ""
echo "=== Ready to Launch ==="
echo ""
echo "To launch cx-router:"
echo "  tmux new-session -d -s cx-router -c __HARNESS_HOME__"
echo "  tmux send-keys -t cx-router 'claude --permission-mode acceptEdits --channels plugin:discord@claude-plugins-official' Enter"
echo ""
echo "To install watchdog launchd plist:"
echo "  See instructions in the task file for the LaunchAgent plist"
echo ""
echo "Deployment prep complete."
