#!/usr/bin/env bash
# qmd-reindex.sh - Re-index and embed all qmd collections
# Runs every 6 hours via launchd/cron to keep semantic search fresh

set -euo pipefail

export PATH="/opt/homebrew/bin:$PATH"
# QMD's launcher switches to Bun when BUN_INSTALL is present. Bun cannot load
# sqlite-vec reliably here, so force the Node path for vector embedding.
unset BUN_INSTALL

LOG_DIR="__HARNESS_HOME__/x_System/Assistant/logs"
LOG_FILE="${LOG_DIR}/qmd-reindex.log"
TIMESTAMP=$(date '+%Y-%m-%d %H:%M:%S %Z')

mkdir -p "${LOG_DIR}"

echo "" >> "${LOG_FILE}"
echo "[${TIMESTAMP}] Starting qmd reindex" >> "${LOG_FILE}"

# Re-index all collections (picks up new/changed/deleted files)
/opt/homebrew/bin/qmd update >> "${LOG_FILE}" 2>&1

# Generate embeddings for any new content
/opt/homebrew/bin/qmd embed >> "${LOG_FILE}" 2>&1

# Drop vectors and docs left behind by edited or deleted notes, then vacuum.
# Without this the index grew with orphaned vectors and docs.
echo "[$(date '+%Y-%m-%d %H:%M:%S %Z')] Running qmd cleanup" >> "${LOG_FILE}"
/opt/homebrew/bin/qmd cleanup >> "${LOG_FILE}" 2>&1
# The vacuum leaves a WAL the size of the index; fold it back in and truncate it.
/usr/bin/sqlite3 "${HOME}/.cache/qmd/index.sqlite" "PRAGMA busy_timeout=20000; PRAGMA wal_checkpoint(TRUNCATE);" >> "${LOG_FILE}" 2>&1 || true

END_TIMESTAMP=$(date '+%Y-%m-%d %H:%M:%S %Z')
echo "[${END_TIMESTAMP}] qmd reindex complete" >> "${LOG_FILE}"
