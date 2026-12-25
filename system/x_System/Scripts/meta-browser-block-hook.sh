#!/bin/bash
# PreToolUse hook: P0 Meta browser block.
# Never use Computer Use or any browser automation on Facebook, Instagram or any Meta surface.
# Official Meta Graph API calls (graph.facebook.com via curl/python) are allowed.
input=$(cat)
tool=$(printf '%s' "$input" | python3 -c 'import sys,json;print(json.load(sys.stdin).get("tool_name",""))' 2>/dev/null)
payload=$(printf '%s' "$input" | python3 -c 'import sys,json;print(json.dumps(json.load(sys.stdin).get("tool_input",{})).lower())' 2>/dev/null)
meta_re='(^|[^a-z0-9.-])((www|m|web|business|adsmanager|l)\.)?(facebook\.com|instagram\.com|fb\.com|fb\.me|messenger\.com|threads\.net|meta\.com)|business\.facebook\.com|adsmanager|events manager|business suite'
block() {
  echo '{"decision":"block","reason":"META BROWSER BLOCKED (P0): never use Computer Use, browser automation, or any visible or headless browser on Facebook, Instagram or any Meta surface. Use the official Meta APIs, an approved partner tool, or ask the owner to do it by hand."}'
  exit 0
}
case "$tool" in
  mcp__computer-use__*|mcp__plugin_playwright_playwright__*|mcp__playwright__*|mcp__claude-in-chrome__*|mcp__browser*|MCP:browser_*|MCP:computer*)
    printf '%s' "$payload" | grep -Eq "$meta_re" && block ;;
  Bash|Shell)
    # Only a real Meta URL handed to a browser launcher; docs edits and Graph API curl pass.
    if printf '%s' "$payload" | grep -Eq 'https?://([a-z0-9-]+\.)*(facebook\.com|instagram\.com|fb\.com|threads\.net|messenger\.com)' \
       && ! printf '%s' "$payload" | grep -Eq 'https?://graph\.(facebook|instagram)\.com'; then
      printf '%s' "$payload" | grep -Eq '(^|[ ;&|("])(npx playwright|playwright |puppeteer|chromium|browser-use|agent-browser|open (-a [^ ]+ )?https?:|osascript|selenium)|remote-debugging' && block
    fi ;;
esac
exit 0
