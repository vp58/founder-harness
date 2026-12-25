#!/bin/bash
set -euo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "$0")" && pwd)"
VAULT_ROOT="$(cd -- "$SCRIPT_DIR/../../.." && pwd)"
OUTPUT="$VAULT_ROOT/x_System/Attachments/security/credential-reader"
umask 077
mkdir -p "$OUTPUT"
/usr/bin/clang -std=c11 -Wall -Wextra -Werror -O1 -g \
  "$SCRIPT_DIR/test_reader.c" -o "$OUTPUT/test-reader"
"$OUTPUT/test-reader"
