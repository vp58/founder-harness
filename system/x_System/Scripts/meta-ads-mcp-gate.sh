#!/bin/bash
# PreToolUse gate for the official Meta Ads MCP server (server name meta-ads).
# Default deny: only tools whose names are read-shaped pass. Anything else,
# including new tools Meta adds later, is blocked. Fails closed on bad input.
# Campaign, budget, status and catalog writes are done by Owner by hand.
name=$(/usr/bin/python3 -I -S -c 'import json,sys;print(json.load(sys.stdin).get("tool_name",""))' 2>/dev/null)
if [[ "$name" =~ ^mcp__meta-ads__(ads_get_|ads_insights_|ads_catalog_get_)[a-z0-9_]+$ ]]; then
  exit 0
fi
# Cursor CLI names MCP calls "MCP:<tool>" with no server, and it
# runs this hook for every MCP call. Pass tools that cannot be Meta Ads tools.
# Meta Ads tool names (ads_*, authenticate, complete_authentication) keep the
# same read-only rule.
if [[ "$name" =~ ^MCP:(.+)$ ]]; then
  bare="${BASH_REMATCH[1]}"
  if [[ "$bare" =~ ^(ads_get_|ads_insights_|ads_catalog_get_)[a-z0-9_]+$ ]]; then
    exit 0
  fi
  if [[ ! "$bare" =~ ^ads_ && ! "$bare" =~ ^(authenticate|complete_authentication)$ && ! "$bare" =~ meta|facebook|instagram ]]; then
    exit 0
  fi
fi
echo "BLOCKED: Meta Ads MCP write or unknown tool (${name:-unparsed}). Agents may read only. Show Owner the exact change; they make it themselves." >&2
exit 2
