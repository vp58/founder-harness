#!/usr/bin/env bash
# Optional: a browser for agents that keeps running on a computer you choose, so agent work stays off your screen.
# Off until you start it. Give that computer the label "browser" in your network list, and browser_route.py on your
# other computers finds it. It listens on this computer only (localhost). Others reach it through an SSH tunnel they
# open themselves; this computer never connects back. The browser profile starts signed out.
#   agent_browser_server.sh ensure|stop|status
set -uo pipefail
PORT="${AGENT_BROWSER_PORT:-8940}"
RUN="$HOME/.local/state/harness/agent-browser"; mkdir -p -m 700 "$RUN"
PROFILE="$RUN/firefox-profile"; mkdir -p -m 700 "$PROFILE" "$RUN/screens"
CFG="$(cd "$(dirname "$0")" && pwd)/playwright-humanpace.json"      # optional: your own Playwright MCP settings
export PATH="$HOME/.local/share/harness/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin"
up() { (exec 3<>"/dev/tcp/127.0.0.1/$PORT") 2>/dev/null; }
case "${1:-status}" in
  ensure)
    up && { echo "agent browser up on $PORT"; exit 0; }
    cd "$RUN/screens" || exit 1
    set -- npx @playwright/mcp@latest --browser firefox --user-data-dir "$PROFILE" --output-dir "$RUN/screens" \
      --host localhost --port "$PORT" --shared-browser-context
    [ -f "$CFG" ] && set -- "$@" --config "$CFG"
    # A clean environment, so no key or token from this shell reaches the browser.
    env -i HOME="$HOME" USER="${USER:-$(id -un)}" PATH="$PATH" nohup "$@" > "$RUN/server.log" 2>&1 < /dev/null &
    echo $! > "$RUN/server.pid"
    for _ in $(seq 1 40); do up && break; sleep 1; done
    up && echo "agent browser up on $PORT" || { echo "agent browser FAILED, see $RUN/server.log"; exit 1; };;
  stop)
    # Only the process this script started, and what it started.
    p=$(cat "$RUN/server.pid" 2>/dev/null || true)
    if [ -n "$p" ] && ps -o args= -p "$p" 2>/dev/null | grep -q "playwright"; then
      kids=$(pgrep -P "$p"); for k in $kids; do pkill -P "$k" 2>/dev/null; kill "$k" 2>/dev/null; done; kill "$p" 2>/dev/null
    fi
    rm -f "$RUN/server.pid"; echo stopped;;
  status) up && echo "agent browser up on $PORT" || echo "agent browser down";;
esac
