#!/usr/bin/env bash
# Installs the weekly AI education video routine on the target machine. Run ONLY after the owner says go
# (approval task). Steps: anchor post in #chat, thread "Weekly AI Education Videos",
# welcome post in the thread, thread id into plist and verifier, job scope entry,
# plutil lint, copy to ~/Library/LaunchAgents, launchctl bootstrap. Never kickstarts a run.
# Usage: install.sh [--dry-run] [--thread-id <existing thread id>]
set -euo pipefail

VAULT=__HARNESS_HOME__
SKILL_DIR="$VAULT/x_System/Skills/automations/education-video-weekly"
DISCORD="$VAULT/x_System/Skills/utilities/api/discord-api/scripts"
TEMPLATE="$VAULT/x_System/Assistant/launchagents/com.harness.education-video-weekly.plist"
TARGET="$HOME/Library/LaunchAgents/com.harness.education-video-weekly.plist"
VERIFY="$VAULT/x_System/Assistant/scripts/job-verify.d/education-video-weekly"
SCOPES="$VAULT/x_System/Assistant/router/job-scopes.json"
CHAT_CHANNEL=YOUR_CHAT_CHANNEL_ID
DRY=0
THREAD_ID=""

while [ $# -gt 0 ]; do
  case "$1" in
    --dry-run) DRY=1 ;;
    --thread-id) THREAD_ID="$2"; shift ;;
    *) echo "unknown arg: $1" >&2; exit 2 ;;
  esac
  shift
done

run() { if [ "$DRY" = 1 ]; then echo "DRY: $*"; else "$@"; fi; }

[ "$(hostname -s)" = "YOUR_HOSTNAME" ] || { echo "Run on the designated machine only." >&2; exit 3; }
[ -f "$TEMPLATE" ] || { echo "Missing plist template: $TEMPLATE" >&2; exit 3; }
[ -e "$TARGET" ] && { echo "Already installed: $TARGET" >&2; exit 4; }

IFS= read -r -d '' WELCOME <<'EOF' || true
Welcome to the weekly AI education video series!

Every week we'll make one short video that explains how an AI app works, in plain language, with a quick real example and no jargon.

Video 1 is "How an AI App Works Under the Hood": what really happens when you ask an agent to build you a daily automation, from the simple script that gathers the information to the team of helper agents that does the thinking.

The idea list and the shooting outline for video 1 are here: https://docs.google.com/document/d/GOOGLE_FILE_ID/edit

Got an idea for a future video? Drop it in this thread and it goes on the list. Every draft shows up here for review before anything goes public.
EOF

if [ -z "$THREAD_ID" ]; then
  if [ "$DRY" = 1 ]; then
    echo "DRY: post anchor 'Weekly AI Education Videos' in #chat ($CHAT_CHANNEL) and create thread off it"
    THREAD_ID=DRYRUN_THREAD_ID
  else
    out=$(/usr/bin/python3 "$DISCORD/send_message.py" --channel-id "$CHAT_CHANNEL" --message "Weekly AI Education Videos: one short plain-English video about an AI app every Monday. Drafts land in the thread below.")
    anchor=$(printf '%s' "$out" | sed -n 's/.*(id: \([0-9]*\)).*/\1/p')
    [ -n "$anchor" ] || { echo "Anchor post failed: $out" >&2; exit 5; }
    THREAD_ID=$(/usr/bin/python3 "$DISCORD/create_thread.py" --channel-id "$CHAT_CHANNEL" --message-id "$anchor" --name "Weekly AI Education Videos" --auto-archive 10080 | /usr/bin/python3 -c 'import json,sys;print(json.load(sys.stdin).get("id",""))')
    [ -n "$THREAD_ID" ] || { echo "Thread creation failed" >&2; exit 5; }
  fi
fi
echo "Thread: $THREAD_ID"

run /usr/bin/python3 "$DISCORD/send_message.py" --channel-id "$THREAD_ID" --message "$WELCOME"

if [ "$DRY" = 1 ]; then
  echo "DRY: write $TARGET from template with thread $THREAD_ID"
else
  sed "s/__THREAD_ID__/$THREAD_ID/g" "$TEMPLATE" > "$TARGET"
  plutil -lint "$TARGET"
  cat > "$VERIFY" <<EOF
#!/usr/bin/env bash
# Registered end-asset verifier for education-video-weekly. End asset: the job's
# "WEEKLY EDUCATION VIDEO" post in the series Discord thread since the Monday slot.
exec /usr/bin/python3 __HARNESS_HOME__/x_System/Assistant/scripts/check-weekly-end-asset.py \\
  --job education-video-weekly \\
  --discord $THREAD_ID --marker "WEEKLY EDUCATION VIDEO" "\$@"
EOF
  chmod +x "$VERIFY"
  /usr/bin/python3 - "$SCOPES" <<'PY'
import json, sys
p = sys.argv[1]
d = json.load(open(p))
d["jobs"].setdefault("education-video-weekly", {"scope": "company", "task_type": "video"})
open(p, "w").write(json.dumps(d, indent=2) + "\n")
PY
  sed -i '' "s/| Discord thread | \"Weekly AI Education Videos\" under #chat; id written into the plist by \`install.sh\` |/| Discord thread | \"Weekly AI Education Videos\" under #chat, id $THREAD_ID |/" "$SKILL_DIR/SKILL.md"
fi

run launchctl bootstrap "gui/$(id -u)" "$TARGET"
if [ "$DRY" = 0 ]; then
  launchctl print "gui/$(id -u)/com.harness.education-video-weekly" | grep -E "state|next" || true
fi
echo "Installed. First run: next Monday 9:00 AM ET. Commit the verifier, job-scopes.json and SKILL.md with [education-video-weekly]."
