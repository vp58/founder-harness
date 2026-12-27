#!/usr/bin/env bash
# post-upgrade-smoke.sh: run after every `brew upgrade`, npm -g or pipx upgrade on the computer being upgraded.
# Read-only checks of the toolchain and the long-running services. Prints one
# PASS/FAIL line per check and exits non-zero when anything failed.
# Usage: x_System/Assistant/scripts/post-upgrade-smoke.sh [--repin-codex]
#   --repin-codex  if Codex was upgraded, re-pin the bridge (refuses protocol
#                  changes that need a code review) and restart the bridge.
set -u
VAULT=__HARNESS_HOME__
VPY="$HOME/.local/share/harness/venv/bin/python3"
BRIDGE="$VAULT/x_System/Assistant/codex-discord-bridge"
U=$(id -u)
fails=0
pass() { printf 'PASS  %s\n' "$1"; }
fail() { printf 'FAIL  %s: %s\n' "$1" "$2"; fails=$((fails + 1)); }
check() { local name="$1"; shift; local out; if out=$("$@" 2>&1); then pass "$name"; else fail "$name" "$(printf '%s' "$out" | tail -2 | tr '\n' ' ' | cut -c1-200)"; fi; }

# Toolchain
check "node runs" node -e "require('node:sqlite'); require('https')"
check "npm runs" npm -v
check "qmd runs" qmd status
check "claude runs" claude --version
check "vault venv imports" "$VPY" -c "import requests, yaml, googleapiclient, numpy, playwright, websockets"
check "vault venv deps consistent" "$VPY" -m pip check
check "brew python3 runs" /opt/homebrew/bin/python3 -c "import ssl, sqlite3"
check "ffmpeg runs" ffmpeg -version
check "Google calls load" "__HARNESS_HOME__/x_System/Scripts/gws-acct" work --version

# Codex and the Discord bridge pins
if [[ "${1:-}" == "--repin-codex" ]]; then
  if (cd "$BRIDGE" && PYTHONPATH=. "$VPY" scripts/repin_codex.py && PYTHONPATH=. "$VPY" -m unittest -q tests.test_bridge); then
    launchctl kickstart -k "gui/$U/com.harness.codex-discord-bridge" && sleep 20
    pass "codex re-pinned and bridge restarted"
  else
    fail "codex re-pin" "refused or tests failed; the bridge keeps the old pins. Review appserver.py"
  fi
fi
check "codex matches bridge pins (else rerun with --repin-codex)" bash -c "cd '$BRIDGE' && PYTHONPATH=. '$VPY' scripts/repin_codex.py --check"
check "codex ChatGPT login" bash -c "codex login status 2>&1 | grep -q 'Logged in using ChatGPT'"

# Long-running services: running, and their own logs show a healthy start
for job in discord-gateway-client discord-marker-watcher codex-discord-bridge vault-sync; do
  label=$(python3 "$VAULT/x_System/Scripts/owner_settings.py" service "$job")
  state=$(launchctl print "gui/$U/${label:-com.harness.$job}" 2>/dev/null | awk '/^\tstate =/{print $3; exit}')
  if [[ "$job" == vault-sync ]]; then
    [[ -n "$state" ]] && pass "$job loaded" || fail "$job loaded" "not loaded"
  else
    [[ "$state" == running ]] && pass "$job running" || fail "$job running" "state=${state:-missing}"
  fi
done
check "gateway connected to Discord" "$VPY" -c "import json,os,time; h=json.load(open(os.path.expanduser('~/.local/state/discord-gateway/heartbeat.json'))); assert h['live'] and time.time()-h['at']<30, h"
check "bridge healthy in log (ready or resumed, no crash since)" bash -c "tail -40 '$HOME/Library/Logs/Harness/codex-discord-bridge.stderr.log' | tail -r | awk '/appserver_ready|gateway_resumed|gateway_ready/{ok=1; exit} /Traceback|CRITICAL|ModuleNotFound/{exit 1} END{exit !ok}'"

# Live reads through the vault scripts (no sends)
check "Slack auth" "$VPY" "$VAULT/x_System/Skills/utilities/api/slack-api/scripts/healthcheck.py"
check "HubSpot read" "$VPY" "$VAULT/x_System/Skills/utilities/api/hubspot/scripts/hubspot_deals.py" pipelines
check "Discord script loads" "$VPY" "$VAULT/x_System/Skills/utilities/api/discord-api/scripts/request_approval.py" --help
check "Keychain no-UI read (google-seo-token)" bash -c "v=\$('$VAULT/x_System/Scripts/get-secret.sh' google-seo-token 2>/dev/null); [ \${#v} -gt 0 ]"
check "Tailscale reaches Mini" tailscale ping -c 1 192.0.2.183

# Tailscale daemon vs CLI version (daemon restart or unlock needs sudo, report only)
ts_status_err=$(tailscale status 2>&1 >/dev/null || true)
if echo "$ts_status_err" | grep -q 'client version'; then
  ts_cli_v=$(tailscale version 2>/dev/null | head -1)
  ts_srv_v=$(tailscale status --json 2>/dev/null | "$VPY" -c 'import json,sys; d=json.load(sys.stdin); print((d.get("Version") or "").split("-",1)[0])' 2>/dev/null || true)
  ts_lbl=""
  for cand in sh.brew.tailscale homebrew.mxcl.tailscale; do
    if /bin/launchctl print "system/$cand" >/dev/null 2>&1; then ts_lbl="$cand"; break; fi
  done
  ts_cmp=$("$VPY" -c '
import sys
def sv(s):
    p = s.strip().split("-", 1)[0].lstrip("v").split(".")
    return tuple(int(x) for x in p) if p and all(x.isdigit() for x in p) else ()
c, s = sv(sys.argv[1]), sv(sys.argv[2])
print("cli_behind" if c and s and c < s else "daemon_behind" if c and s and s < c else "mismatch")
' "${ts_cli_v:-}" "${ts_srv_v:-}" 2>/dev/null || echo "mismatch")
  if [[ "$ts_cmp" == "cli_behind" ]]; then
    fail "tailscale daemon matches CLI" "CLI (${ts_cli_v}) is behind daemon (${ts_srv_v}), check Homebrew permissions and relink tailscale"
  elif [[ -n "$ts_lbl" ]]; then
    fail "tailscale daemon matches CLI" "daemon (${ts_srv_v:-older}) is behind CLI (${ts_cli_v:-newer}), restart system/${ts_lbl} with launchctl bootout and bootstrap"
  else
    fail "tailscale daemon matches CLI" "CLI (${ts_cli_v:-?}) does not match daemon (${ts_srv_v:-?}), restart tailscaled with launchctl bootout and bootstrap"
  fi
else
  pass "tailscale daemon matches CLI"
fi

echo "---"
[[ $fails -eq 0 ]] && echo "ALL PASS" || echo "$fails FAILED"
exit $(( fails > 0 ))
