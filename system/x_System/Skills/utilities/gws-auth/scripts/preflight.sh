#!/bin/bash
# Compatibility entry point. No native gws/auth or credential access here.
set -eu
script_dir="$(cd -- "$(/usr/bin/dirname "${BASH_SOURCE[0]}")" && pwd)"
exec /usr/bin/env -i PATH=/usr/bin:/bin /usr/bin/python3 -I -S "$script_dir/preflight.py" "$@"
