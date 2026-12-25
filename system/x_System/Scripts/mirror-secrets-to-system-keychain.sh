#!/bin/bash
# Legacy entry point: metadata audit only. No credential reads or writes.
set -euo pipefail
BASE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
if [[ "${1:-}" == "--audit" ]]; then
  shift
  exec /usr/bin/python3 -I -S "$BASE/keychain-inventory.py" "$@"
fi
if [[ "${1:-}" == "--help" || "${1:-}" == "-h" ]]; then
  echo 'Usage: mirror-secrets-to-system-keychain.sh --audit [--summary] [--account NAME]'
  echo 'Metadata presence only; failures remain unknown. All mirror writes are disabled.'
  exit 0
fi
echo 'BLOCKED: credential mirroring is disabled. No narrow protected provisioner exists. No reads or writes were attempted.' >&2
exit 78
