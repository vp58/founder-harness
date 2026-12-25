#!/bin/bash
# Existing 5-minute launchd entrypoint. One host-local recovery arbiter.
set -eu
export PATH="$HOME/.local/share/harness/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"
exec python3 "$(dirname "$0")/chat_listener.py" cx-chat "$@"
