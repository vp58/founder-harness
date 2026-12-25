#!/bin/bash
# watchdog.sh - Check all proj-* sessions for staleness
# Run via launchd every 10 minutes
# Posts alert to Discord #errors channel if a session has been idle 10+ min

DISCORD_SCRIPT="__HARNESS_HOME__/x_System/Scripts/notify.py"
ERRORS_CHANNEL="100000000007366903"
HIVE_MIND="__HARNESS_HOME__/x_System/Assistant/hive-mind.md"

for session in $(tmux list-sessions -F "#{session_name}" 2>/dev/null | grep "^proj-"); do
  last_activity=$(tmux display-message -t "$session" -p "#{session_activity}" 2>/dev/null)
  now=$(date +%s)

  if [ -z "$last_activity" ]; then
    continue
  fi

  idle=$((now - last_activity))

  if [ $idle -gt 600 ]; then  # 10+ min no activity
    python3 "$DISCORD_SCRIPT" \
      --channel-id "$ERRORS_CHANNEL" \
      --message "Session \`$session\` has been idle ${idle}s, possible stall. Attach: \`tmux attach -t $session\`" \
      --mention-owner \
      2>/dev/null

    echo "[$(date '+%Y-%m-%d %H:%M %Z')] WATCHDOG: $session idle ${idle}s, alert posted" >> "$HIVE_MIND"
  fi
done
