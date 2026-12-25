#!/usr/bin/env bash
# Date-only artifact check remains available to catch-up and humans.
# Runner finalization additionally requires its exact run ID and source delivery.
set -euo pipefail
SCRIPTS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ "$#" -eq 0 ] && [ -n "${JOB_OCCURRENCE_DATE:-}" ]; then
  set -- "${JOB_OCCURRENCE_DATE}"
fi
exec /usr/bin/python3 "${SCRIPTS_DIR}/job_outcome.py" brief "$@"
