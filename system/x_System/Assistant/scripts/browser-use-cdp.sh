#!/usr/bin/env bash
# browser-use-cdp.sh
# Local, no-cost launcher for Browser Use 3.0 (browser-use CLI).
#
# Why this exists: on macOS, attaching browser-use to your MAIN running Chrome
# requires an interactive "Allow remote debugging" approval sheet that an agent
# cannot click. This script instead launches a DEDICATED headless Chrome with a
# throwaway profile and a CDP port, which needs no approval, then points
# browser-use at it via BU_CDP_URL. Fully local, no Browser Use Cloud, no API key.
#
# Usage:
#   source __HARNESS_HOME__/x_System/Assistant/scripts/browser-use-cdp.sh
#   browser-use <<'PY'
#   new_tab("https://example.com"); wait_for_load()
#   print(page_info()); print(js("document.body.innerText"))
#   PY
#
# Core helpers inside the heredoc: new_tab(url), goto_url(url), page_info(),
#   wait_for_load(), js(code), cdp(method, ...), capture_screenshot(),
#   click_at_xy(x,y), fill_input(sel,text), list_tabs(). See `browser-use skill show`.

export PATH="$HOME/.local/bin:$PATH"

BU_CDP_PORT="${BU_CDP_PORT:-9222}"
BU_CHROME_PROFILE="${BU_CHROME_PROFILE:-/tmp/bu-chrome-profile}"
CHROME_BIN="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

if ! curl -s "http://127.0.0.1:${BU_CDP_PORT}/json/version" >/dev/null 2>&1; then
  mkdir -p "$BU_CHROME_PROFILE"
  "$CHROME_BIN" --headless=new --remote-debugging-port="${BU_CDP_PORT}" \
    --user-data-dir="$BU_CHROME_PROFILE" --no-first-run --no-default-browser-check \
    about:blank >/dev/null 2>&1 &
  for i in $(seq 1 15); do
    curl -s "http://127.0.0.1:${BU_CDP_PORT}/json/version" >/dev/null 2>&1 && break
    sleep 1
  done
fi

export BU_CDP_URL="http://127.0.0.1:${BU_CDP_PORT}"
echo "browser-use ready on ${BU_CDP_URL} (dedicated headless Chrome, no cloud, no API key)"
