#!/usr/bin/env bash
# Value-free check of every Linear read path on this host. Never prompts, never prints a secret.
# Usage: linear_access_probe.sh   (exit 0 if at least one path reads the yourcompany workspace)
set -u
DIR="$(cd "$(dirname "$0")" && pwd)"
ok=0
# 1. Keychain API key (linear-api-key)
out="$(timeout 30 bash "$DIR/linear_gql.sh" '{ viewer { organization { urlKey } } }' 2>&1)"
if echo "$out" | grep -q '"urlKey": *"yourcompany"'; then echo "api-key: OK (yourcompany)"; ok=1
else echo "api-key: FAIL $(echo "$out" | grep -o '"message": *"[^"]*"' | head -1)"; fi
# 2. Diagnostics must not spend a model turn. This is configuration,
# not evidence of successful OAuth; only the real API read counts as success.
if command -v codex >/dev/null; then
  if timeout 30 codex mcp get linear >/dev/null 2>&1; then
    echo "codex-mcp: configured (read not tested)"
  else
    echo "codex-mcp: configuration unverified"
  fi
fi
# 3. Claude Code profiles (status only; a real read needs a signed-in session)
for d in "$HOME/.claude"; do
  [ -d "$d" ] || continue
  s="$(CLAUDE_CONFIG_DIR="$d" timeout 60 claude mcp list 2>/dev/null | grep -i 'mcp.linear.app' | sed 's/.* - //' | tr '\n' ';')"
  echo "claude $(basename "$d"): ${s:-linear MCP not configured}"
done
[ $ok = 1 ] && exit 0 || exit 2
