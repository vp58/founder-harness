#!/usr/bin/env bash
# Compatibility entry point for existing .zshenv/.zprofile and runner sources.
# Shell startup must not read credentials or inherit unrelated MCP credentials.
# Explicit service launchers resolve their own System credential when needed.
# No strict-mode changes, subprocesses, network calls, or Keychain access here.
unset BLOTATO_API_KEY SECONDARY_WORDPRESS_APP_PASSWORD N8N_MCP_BEARER_TOKEN
unset YOURCO_ILLUSTRATIONS_MCP_TOKEN YOURCO_WORDPRESS_APP_PASSWORD yourproduct_MCP_KEY
unset PIPEBOARD_META_ADS_TOKEN
export THE_SYSTEM_SECRET_SYSTEM_ONLY=1
export THE_SYSTEM_SECRET_DISABLE_OP_FALLBACK=1
true
