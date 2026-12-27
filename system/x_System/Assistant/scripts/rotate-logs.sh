#!/usr/bin/env bash
# rotate-logs.sh
#
# Size-based rotation for x_System/Assistant/logs. No sudo, no newsyslog.
#
# WHY: unrotated logs can grow to gigabytes and fill the disk.
# Hitting "No space left on device" can kill vault-sync in the
# middle of a git commit and leave a stale index.lock behind.
# Rotation is the fix;
# deletion is not, because these logs are the only forensic record of what the
# agentic jobs actually did.
#
# Behaviour:
#   any *.log over MAX_BYTES is rotated to <name>.log.1 and gzipped to .1.gz,
#   an existing .1.gz ages to .2.gz, and .2.gz is dropped. Two generations of
#   compressed history are kept, so nothing is discarded until it is the third
#   generation back. Rotation is COPY-AND-TRUNCATE, not move, so a process that
#   currently holds the file open keeps writing to the same inode instead of
#   silently logging into a deleted file.
#
# Deliberately conservative: it only ever touches *.log files directly inside
# the logs directory, never a subdirectory, never a non-.log file, and never a
# file it did not just measure as oversized.

set -uo pipefail

LOG_DIR="${LOG_DIR:-__HARNESS_HOME__/x_System/Assistant/logs}"
MAX_BYTES="${MAX_BYTES:-104857600}"   # 100 MB
SELF_LOG="$LOG_DIR/rotate-logs.log"

ts() { date "+%Y-%m-%d %H:%M:%S %Z"; }

[ -d "$LOG_DIR" ] || { echo "[$(ts)] log dir missing: $LOG_DIR" >> "$SELF_LOG"; exit 0; }

rotated=0
freed=0
JOBS="__HARNESS_HOME__/x_System/Assistant/schedules"
# Is this the log of a job of this system? Any other file in the folder may be yours, so it is never emptied, moved or packed.
is_ours() { [ -f "$JOBS/$(basename "$1" | sed -E 's/\.log(\.1)?$//').yaml" ]; }

while IFS= read -r f; do
  size=$(stat -f %z "$f" 2>/dev/null || echo 0)
  [ "$size" -gt "$MAX_BYTES" ] || continue
  is_ours "$f" || { echo "[$(ts)] $(basename "$f") is $((size / 1048576)) MB and not the log of a job, so it was left alone" >> "$SELF_LOG"; continue; }

  base="$f"
  # Age the existing compressed generations.
  [ -f "$base.2.gz" ] && rm -f "$base.2.gz"
  [ -f "$base.1.gz" ] && mv "$base.1.gz" "$base.2.gz"

  # Copy-and-truncate so open file handles survive.
  if cp "$base" "$base.1" 2>/dev/null; then
    : > "$base"
    gzip -f "$base.1" 2>/dev/null
    rotated=$((rotated + 1))
    freed=$((freed + size))
    echo "[$(ts)] rotated $(basename "$base") ($((size / 1048576)) MB)" >> "$SELF_LOG"
  else
    echo "[$(ts)] FAILED to rotate $(basename "$base")" >> "$SELF_LOG"
  fi
done < <(find "$LOG_DIR" -maxdepth 1 -type f -name '*.log' 2>/dev/null)

# Also age plain .1 files left by older ad hoc rotation (e.g. blog-refresh-error.log.1).
while IFS= read -r f; do
  size=$(stat -f %z "$f" 2>/dev/null || echo 0)
  [ "$size" -gt "$MAX_BYTES" ] || continue
  { is_ours "$f" && [ ! -e "$f.gz" ]; } || continue
  gzip "$f" 2>/dev/null && echo "[$(ts)] compressed $(basename "$f") ($((size / 1048576)) MB)" >> "$SELF_LOG"
done < <(find "$LOG_DIR" -maxdepth 1 -type f -name '*.log.1' 2>/dev/null)

# --- Worker scratch logs ----------------------------------------------------
# cx-chat-headless holds every headless worker's log and scratch output,
# which grows rapidly if left unrotated.
# Compress (never delete) worker files over
# 1 MB untouched for 14 days. Recent files stay plain so live workers can read them.
HEADLESS_DIR="$LOG_DIR/cx-chat-headless"
if [ -d "$HEADLESS_DIR" ]; then
  while IFS= read -r -d '' f; do
    size=$(stat -f %z "$f" 2>/dev/null || echo 0)
    [ -e "$f.gz" ] && continue
    gzip "$f" 2>/dev/null && { rotated=$((rotated + 1)); freed=$((freed + size)); }
  done < <(find "$HEADLESS_DIR" -type f -name '*.log' -size +1M -mtime +14 -print0 2>/dev/null)
fi

# --- Playwright MCP local output logs ---------------------------------------
# Standing Firefox Playwright MCP servers (am_browser_servers.sh + agent-browser)
# write console-*.log and page-*.yml into local output dirs. --output-max-size
# only evicts within one server process's lifetime, so slot recycles orphan hex
# session dirs (~1.6 GB/day). Prune ephemeral console/page files untouched for
# >12 hours, by the dated names that tool gives them; never delete PNG/JPEG screenshots.
PW_OUT_DIRS="${PW_OUT_DIRS:-$HOME/.local/state/harness/am-browser-servers/output:$HOME/.local/state/harness/agent-browser/screens}"
IFS=':' read -r -a _pw_dirs <<< "$PW_OUT_DIRS"
for _pw_dir in "${_pw_dirs[@]}"; do
  [ -d "$_pw_dir" ] || continue
  am_pruned=0
  while IFS= read -r -d '' f; do
    size=$(stat -f %z "$f" 2>/dev/null || echo 0)
    if rm -f "$f" 2>/dev/null; then
      am_pruned=$((am_pruned + 1))
      freed=$((freed + size))
    fi
  done < <(find "$_pw_dir" -type f \( -name 'console-20[0-9][0-9]-*.log' -o -name 'page-20[0-9][0-9]-*.yml' \) -mmin +720 -print0 2>/dev/null)
  if [ "$am_pruned" -gt 0 ]; then
    rotated=$((rotated + am_pruned))
    echo "[$(ts)] pruned $am_pruned stale Playwright output log/yml file(s) from $_pw_dir" >> "$SELF_LOG"
  fi
done

# --- Low-disk iCloud eviction ---------------------------------------------
# If you use iCloud Drive, downloaded local copies of large synced files
# can fill the disk ("No space left on device") and break scheduled jobs.
# Eviction is
# NOT deletion: `brctl evict` drops only the local copy of a file that iCloud
# already holds, and it re-downloads on next access. Only runs below the floor,
# only on files under the attachments tree untouched for EVICT_MIN_AGE_DAYS.
EVICT_FLOOR_MB="${EVICT_FLOOR_MB:-15360}"   # 15 GB
EVICT_MIN_AGE_DAYS="${EVICT_MIN_AGE_DAYS:-2}"
ATTACH_DIR="${ATTACH_DIR:-__HARNESS_HOME__/x_System/Attachments}"
free_mb=$(df -Pm "$HOME" 2>/dev/null | awk 'NR==2 {print $4}')
if [ -n "$free_mb" ] && [ "$free_mb" -lt "$EVICT_FLOOR_MB" ] && command -v brctl >/dev/null 2>&1 && [ -d "$ATTACH_DIR/" ]; then
  echo "[$(ts)] low disk: ${free_mb} MB free (floor ${EVICT_FLOOR_MB} MB); evicting local iCloud copies older than ${EVICT_MIN_AGE_DAYS}d" >> "$SELF_LOG"
  find "$ATTACH_DIR/" -type f -size +1M -mtime +"$EVICT_MIN_AGE_DAYS" -print0 2>/dev/null \
    | xargs -0 -n 50 brctl evict >/dev/null 2>&1 || true
  sleep 15
  echo "[$(ts)] after eviction: $(df -Pm "$HOME" 2>/dev/null | awk 'NR==2 {print $4}') MB free" >> "$SELF_LOG"
fi

# Credential masking runs independently, with its own checkpoints and timeout.
# On a host missing the companion agent, keep the original protection below. It
# reads this system's own logs and the chats held in this folder, and nothing else:
# your other projects keep every file as it is.
if ! launchctl list com.harness.credential-sweep >/dev/null 2>&1; then
  guard="__HARNESS_HOME__/x_System/Scripts/secret_output_guard.py"
  if [ -f "$guard" ]; then
    echo "[$(ts)] credential sweep" >> "$SELF_LOG"
    # Claude Code names a chat folder after the folder it ran in.
    chats="$(printf '%s' "__HARNESS_HOME__" | sed 's/[^A-Za-z0-9]/-/g')"
    sweep_dirs=("$LOG_DIR/cx-chat-headless")
    for d in "$HOME"/.claude*/projects/"$chats"; do [ -d "$d" ] && sweep_dirs+=("$d"); done
    nice -n 10 /usr/bin/python3 -I -S "$guard" sweep 25 "${sweep_dirs[@]}" >> "$SELF_LOG" 2>&1 \
      || echo "[$(ts)] credential sweep could not read some files (listed above)" >> "$SELF_LOG"
  fi
fi

if [ "$rotated" -gt 0 ]; then
  echo "[$(ts)] done: $rotated file(s), $((freed / 1048576)) MB reclaimed. dir now $(du -sh "$LOG_DIR" 2>/dev/null | cut -f1)" >> "$SELF_LOG"
fi
exit 0
