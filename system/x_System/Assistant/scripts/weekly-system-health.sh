#!/usr/bin/env bash
# weekly-system-health.sh: weekly security sweep and smoke test. It reports, and upgrades your tools only with --updates.
# Runs under run-cron.sh (LaunchAgent com.harness.weekly-system-health).
# 1. Read-only security checks on this computer (and an optional read-only posture check of a second computer over SSH, if configured).
# 2. Only with --updates, because it changes tools your other projects use too: Homebrew formulas (not tmux while a tmux server runs, not casks),
#    npm globals, pipx, Claude Code, Codex (with bridge re-pin and test).
# 3. post-upgrade-smoke.sh.
# Posts the report to the security sweep Discord thread; any failure also goes to #errors.
# Never uses sudo, never reboots, never changes security settings, never prints secret values.
# Usage: weekly-system-health.sh [--updates] [--no-post]
set -u
VAULT=__HARNESS_HOME__
SCRIPTS="$VAULT/x_System/Assistant/scripts"
VPY="$HOME/.local/share/harness/bin/python3"
SEND="$VAULT/x_System/Scripts/notify.py"
REPORT_CHANNEL=100000000000758458   # "Cloudflare Tunnel Upgrade" / security sweep thread in #chat
ERRORS_CHANNEL=100000000007366903
STATE="$HOME/Library/Application Support/Harness/weekly-system-health"
mkdir -p "$STATE"
DO_UPDATES=0; DO_POST=1
for a in "$@"; do case "$a" in --updates) DO_UPDATES=1;; --no-updates) DO_UPDATES=0;; --no-post) DO_POST=0;; esac; done

needs=(); findings=(); updated=(); failures=()

# ---------- 1. Security checks (read-only) ----------
if [[ "$(uname -s)" == Darwin ]]; then   # these settings exist only on a Mac
fw=$(/usr/libexec/ApplicationFirewall/socketfilterfw --getglobalstate 2>&1)
[[ "$fw" == *enabled* ]] || needs+=("Turn on the firewall: System Settings > Network > Firewall, plus stealth mode")
fdesetup status 2>&1 | grep -q "FileVault is On" || findings+=("FileVault is OFF")
csrutil status 2>&1 | grep -q enabled || findings+=("SIP is disabled")
spctl --status 2>&1 | grep -q "assessments enabled" || findings+=("Gatekeeper is disabled")
xp_date=$(stat -f %m /Library/Apple/System/Library/CoreServices/XProtect.bundle/Contents/Info.plist 2>/dev/null || echo 0)
xp_age=$(( ( $(date +%s) - xp_date ) / 86400 ))
(( xp_age > 30 )) && needs+=("XProtect is ${xp_age} days old: turn on Software Update > Automatic Updates > Install Security Responses and system files")
au=$(defaults read /Library/Preferences/com.apple.SoftwareUpdate CriticalUpdateInstall 2>/dev/null || echo 0)
[[ "$au" == 1 ]] || needs+=("Automatic security responses are off (Software Update > Automatic Updates)")
osu=$(softwareupdate -l 2>&1 | grep -E "^\* Label" | sed 's/^\* Label: //' | tr '\n' ' ')
[[ -n "$osu" ]] && needs+=("macOS update ready: ${osu}(System Settings > General > Software Update, needs a restart)")
fi

ports=$(lsof -nP -iTCP -sTCP:LISTEN 2>/dev/null | awk 'NR>1{print $1" "$9}' | grep -vE "127\.0\.0\.1|\[::1\]" | sort -u)
agents=$( (ls "$HOME/Library/LaunchAgents" /Library/LaunchAgents /Library/LaunchDaemons 2>/dev/null; \
  osascript -e 'tell application "System Events" to get the name of every login item' 2>/dev/null | tr ',' '\n' | sed 's/^ *//') \
  | grep -v "^com.harness\." | grep -v "^$" | grep -v ":$" | sort -u)
snapshot=$(printf 'PORTS\n%s\nAGENTS\n%s\n' "$ports" "$agents")
if [[ -f "$STATE/baseline.txt" ]]; then
  new_items=$(comm -13 <(sort -u "$STATE/baseline.txt") <(printf '%s\n' "$snapshot" | sort -u) | grep -vE "^(PORTS|AGENTS)$")
  [[ -n "$new_items" ]] && findings+=("New since last week (listening ports, LaunchAgents/Daemons, login items): $(echo "$new_items" | tr '\n' ';' | cut -c1-500)")
fi
printf '%s\n' "$snapshot" > "$STATE/baseline.txt"
echo "$ports" | grep -qE "^ControlCe" && findings+=("AirPlay Receiver listens on all interfaces (ports 5000/7000)")
echo "$agents" | grep -qi rustdesk && findings+=("RustDesk remote-access service is installed and runs at login")

if launchctl print system/com.openssh.sshd >/dev/null 2>&1; then
  nkeys=$(grep -cE "^(ssh|ecdsa|sk-)" "$HOME/.ssh/authorized_keys" 2>/dev/null || echo 0)
  findings+=("SSH login is on with ${nkeys} authorized keys")
fi
perm=$(stat -c %a "$HOME/.ssh" 2>/dev/null || stat -f %Lp "$HOME/.ssh" 2>/dev/null); [[ "$perm" == 700 ]] || findings+=("~/.ssh permissions are $perm, expected 700")

secret_hits=$(cd "$VAULT" && git ls-files -z | xargs -0 grep -lIE "(sk-ant-[A-Za-z0-9_-]{20,}|sk-proj-[A-Za-z0-9_-]{20,}|xox[bpa]-[0-9]{6,}-[A-Za-z0-9-]{10,}|ghp_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{40,}|AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY-----|lin_api_[A-Za-z0-9]{30,})" 2>/dev/null \
  | grep -vE "/tests/|security/audit\.log$" | head -10)
[[ -n "$secret_hits" ]] && findings+=("Possible plaintext secrets in vault files (locations only): $(echo "$secret_hits" | tr '\n' ';')")
dot_hits=$(grep -lE "(sk-ant-|sk-proj-|xox[bp]-|ghp_|github_pat_|AKIA[0-9A-Z]{16})" "$HOME/.zshrc" "$HOME/.zprofile" "$HOME/.zshenv" "$HOME/.npmrc" "$HOME/.codex/config.toml" 2>/dev/null)
[[ -n "$dot_hits" ]] && findings+=("Possible plaintext secrets in shell or tool config: $(echo "$dot_hits" | tr '\n' ' ')")

# Browser hardening guard: bundled Playwright Chromium lags Chrome security fixes,
# and sandbox-off flags let a hostile page escape. Vault scripts must use channel chrome, sandbox on.
pw_old=$(ls -d "$HOME/Library/Caches/ms-playwright"/chromium* 2>/dev/null | xargs -n1 basename 2>/dev/null | tr '\n' ' ')
[[ -n "$pw_old" ]] && failures+=("Bundled Playwright Chromium reappeared: ${pw_old}(delete it and find the script that ran playwright install)")
sb_hits=$(grep -rlE -e "--no-sandbox|chromiumSandbox: *false|chromium_sandbox *= *False" "$VAULT/x_System" "$VAULT/Efforts" \
  --include="*.py" --include="*.js" --include="*.cjs" --include="*.mjs" --include="*.ts" --include="*.json" --include="*.sh" 2>/dev/null \
  | grep -vE "/node_modules/|/x_System/Skills/gstack/|/x_System/Assistant/logs/|weekly-system-health\.sh$" | head -10)
[[ -n "$sb_hits" ]] && failures+=("Sandbox-off browser flag in vault scripts: $(echo "$sb_hits" | sed "s|$VAULT/||" | tr '\n' ' ')")

# ---------- 2. Safe updates ----------
codex_before=$(codex --version 2>/dev/null)
if (( DO_UPDATES )); then
  umask 022  # run-cron.sh sets 077; installing tools under 077 restricts permissions and can break system tools
  brew update >/dev/null 2>&1
  outdated=$(brew outdated --formula --quiet 2>/dev/null)
  skip_tmux=""
  if tmux list-sessions >/dev/null 2>&1 && echo "$outdated" | grep -qx tmux; then
    skip_tmux=tmux; needs+=("tmux has an update but live tmux sessions use it: run brew upgrade tmux when the listener can restart")
  fi
  to_up=$(echo "$outdated" | grep -vx "${skip_tmux:-__none__}" | tr '\n' ' ')
  if [[ -n "${to_up// /}" ]]; then
    if out=$(HOMEBREW_NO_INSTALL_CLEANUP=1 brew upgrade --formula $to_up 2>&1); then updated+=("Homebrew: $(echo $to_up | wc -w | tr -d ' ') formulas")
    else failures+=("brew upgrade: $(echo "$out" | grep -iE "error" | head -2 | tr '\n' ' ' | cut -c1-200)"); fi
  fi
  casks=$(brew outdated --cask --greedy --quiet 2>/dev/null | tr '\n' ' ')
  [[ -n "${casks// /}" ]] && needs+=("App updates waiting (may need your password or the app closed): ${casks}")
  npm_out=$(npm outdated -g --parseable 2>/dev/null | awk -F: '{print $4}' | sed 's/@[^@]*$//' | grep -v "^$" | sort -u | tr '\n' ' ')
  if [[ -n "${npm_out// /}" ]]; then
    pkgs=$(for p in $npm_out; do printf '%s@latest ' "$p"; done)
    if out=$(npm i -g $pkgs 2>&1); then updated+=("npm globals: ${npm_out}"); else failures+=("npm -g: $(echo "$out" | tail -2 | tr '\n' ' ' | cut -c1-200)"); fi
  fi
  if px=$(pipx upgrade-all 2>&1); then
    echo "$px" | grep -q "upgraded package" && updated+=("pipx: $(echo "$px" | grep -oE "upgraded package [^ ]+" | awk '{print $3}' | tr '\n' ' ')")
  else failures+=("pipx upgrade-all failed"); fi
  cl_before=$(claude --version 2>/dev/null | awk '{print $1}')
  claude update >/dev/null 2>&1
  cl_after=$(claude --version 2>/dev/null | awk '{print $1}')
  [[ "$cl_before" != "$cl_after" ]] && updated+=("Claude Code ${cl_before} to ${cl_after}")
  "$VPY" -m pip install -q --upgrade pip >/dev/null 2>&1
fi
codex_after=$(codex --version 2>/dev/null)
# Hold Codex at the reviewed version when a new release changes its protocol.
# Without holding the version, an incompatible upgrade causes the re-pin check
# to refuse (for example, when a ServerRequest method is removed) and the Discord
# bridge stayed down for 3 days, alerting #errors every hour. The pin is a
# security control and stays strict: instead of leaving the bridge broken, put
# back the reviewed version and ask for the code review the re-pin asks for.
if [[ "$codex_before" != "$codex_after" ]]; then
  bridge_dir="$VAULT/x_System/Assistant/codex-discord-bridge"
  repin_out=$(cd "$bridge_dir" && PYTHONPATH=. "$VPY" scripts/repin_codex.py 2>&1)
  repin_rc=$?
  if (( repin_rc == 2 )); then
    pinned=$("$VPY" -c 'import json,sys; print(json.load(open(sys.argv[1]))["version"])' "$bridge_dir/codex_discord_bridge/codex_pins.json" 2>/dev/null)
    pinned_ver="${pinned#codex-cli }"
    if [[ -n "$pinned_ver" ]] && npm i -g "@openai/codex@${pinned_ver}" >/dev/null 2>&1 && [[ "$(codex --version 2>/dev/null)" == "$pinned" ]]; then
      needs+=("Codex ${codex_after#codex-cli } held back, kept the reviewed ${pinned_ver} so the Codex Discord bridge stays up. The new version changed its protocol ($(echo "$repin_out" | grep REFUSED | cut -c1-200)). Moving to it needs a bridge code review and your approval.")
    else
      failures+=("Codex ${codex_after#codex-cli } changed its protocol and putting back ${pinned_ver:-the reviewed version} failed: the Codex Discord bridge is down until reviewed")
    fi
    codex_after=$(codex --version 2>/dev/null)
  fi
fi
[[ "$codex_before" != "$codex_after" ]] && updated+=("Codex ${codex_before#codex-cli } to ${codex_after#codex-cli }")

# ---------- 3. Smoke test (re-pins the Codex bridge if Codex moved) ----------
smoke_args=()
(cd "$VAULT/x_System/Assistant/codex-discord-bridge" && PYTHONPATH=. "$VPY" scripts/repin_codex.py --check >/dev/null 2>&1) || smoke_args=(--repin-codex)
smoke=$(bash "$SCRIPTS/post-upgrade-smoke.sh" ${smoke_args[@]+"${smoke_args[@]}"} 2>&1)
smoke_rc=$?
smoke_fails=$(echo "$smoke" | grep "^FAIL")
ts_smoke_line=$(echo "$smoke" | grep "^FAIL  tailscale daemon matches" | head -1)
[[ -n "$ts_smoke_line" ]] && needs+=("Tailscale version mismatch: ${ts_smoke_line#FAIL  tailscale daemon matches CLI: }")
[[ -n "$smoke_fails" ]] && failures+=("Smoke test: $(echo "$smoke_fails" | sed 's/^FAIL  //' | tr '\n' ';' | cut -c1-600)")
npass=$(echo "$smoke" | grep -c "^PASS")
(( npass == 0 )) && failures+=("Smoke test did not run: $(echo "$smoke" | tail -2 | tr '\n' ' ' | cut -c1-200)")

# ---------- Report ----------
umask 077
{
  if (( ${#failures[@]} )); then echo "**Weekly system health: ${#failures[@]} problem(s) need a look.**"
  else echo "**Weekly system health: all good.** ${npass} smoke checks passed."; fi
  echo
  if (( ${#updated[@]} )); then echo "**Updated**"; for x in "${updated[@]}"; do echo "- $x"; done; echo; fi
  if (( ${#failures[@]} )); then echo "**Failed**"; for x in "${failures[@]}"; do echo "- $x"; done; echo; fi
  if (( ${#needs[@]} )); then echo "**Needs you**"; for x in "${needs[@]}"; do echo "- $x"; done; echo; fi
  if (( ${#findings[@]} )); then echo "**Security findings**"; for x in "${findings[@]}"; do echo "- $x"; done; echo; fi
} > "$STATE/last-report.md"
cat "$STATE/last-report.md"

if (( DO_POST )); then
  "$VPY" "$SEND" --channel-id "$REPORT_CHANNEL" --message "$(cat "$STATE/last-report.md")" >/dev/null || echo "report post failed" >&2
  if (( ${#failures[@]} )); then
    "$VPY" "$SEND" --channel-id "$ERRORS_CHANNEL" --message "weekly-system-health on $(hostname -s): $(printf '%s; ' "${failures[@]}" | cut -c1-1500)" >/dev/null || true
  fi
fi
(( ${#failures[@]} == 0 ))
