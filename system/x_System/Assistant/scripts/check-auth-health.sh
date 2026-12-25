#!/bin/bash
# Google credential health is unavailable until a validated account-bound probe
# exists. Preserve the legacy metadata state schema without probing any store,
# invoking gws, reading a notification credential or recommending interactive repair.
set -euo pipefail

STATE_FILE="__HARNESS_HOME__/x_System/Assistant/logs/auth-health-state.json"
while [[ $# -gt 0 ]]; do
  case "$1" in
    --alert) shift ;; # Legacy flag retained; no outbound notification lookup.
    --job-name)
      if [[ $# -lt 2 ]]; then echo 'Invalid health-check arguments.' >&2; exit 64; fi
      shift 2 ;;
    *) echo 'Unsupported health-check argument.' >&2; exit 64 ;;
  esac
done

# Only fixed labels, status and timestamp are recorded. No job argument or service
# response enters the state file. Failed state writes must propagate as failures.
/usr/bin/python3 -I -S - "$STATE_FILE" <<'PY'
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
import tempfile

path = Path(sys.argv[1])
labels = ['Personal Gmail', 'Work Gmail', 'Personal Drive', 'Personal Calendar']
state = {
    'timestamp': datetime.now(timezone.utc).isoformat(),
    'status': 'unavailable',
    'reason': 'No validated account-bound no-UI health probe is deployed.',
    'healthy': [],
    'failures': labels,
    'all_healthy': False,
    'authentication_attempted': False,
}
path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
fd, temporary = tempfile.mkstemp(prefix='.auth-health-', dir=path.parent)
try:
    with os.fdopen(fd, 'w') as handle:
        json.dump(state, handle, indent=2)
        handle.write('\n')
    os.replace(temporary, path)
finally:
    if os.path.exists(temporary): os.unlink(temporary)
PY

echo 'Google health: UNAVAILABLE. No credential or API probe was attempted; this is not a finding that tokens expired.' >&2
echo 'Dependent checks stay unavailable until a validated account-bound no-UI probe is deployed. No automatic notification, login or credential repair was attempted.' >&2
exit 78
