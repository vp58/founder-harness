#!/bin/bash
# Locked launcher for Google's Chrome DevTools MCP (debugging rung only).
# Owner approved adding it. Pinned version, isolated throwaway
# profile, headless, usage statistics and CrUX speed lookups off, no update
# checks. Never attaches to a signed-in Chrome: any extra argument is refused.
set -euo pipefail
if [ "$#" -ne 0 ]; then
  echo "chrome_devtools_mcp_isolated: extra arguments refused (locked config)" >&2
  exit 64
fi
VERSION="1.16.0"
CONF="$(cd "$(dirname "$0")" && pwd)/chrome_devtools_mcp_config.json"
export CHROME_DEVTOOLS_MCP_NO_USAGE_STATISTICS=1
export CHROME_DEVTOOLS_MCP_NO_UPDATE_CHECKS=1
unset PLUGIN_DATA
exec npx -y "chrome-devtools-mcp@${VERSION}" \
  --config "$CONF" \
  --isolated=true \
  --headless=true \
  --no-usage-statistics \
  --no-performance-crux
