#!/bin/bash
set -euo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "$0")" && pwd)"
VAULT_ROOT="$(cd -- "$SCRIPT_DIR/../../.." && pwd)"
OUTPUT="$VAULT_ROOT/x_System/Attachments/security/credential-reader"
umask 077
mkdir -p "$OUTPUT"
# Explicit SDK API deprecation exception; all other warnings remain errors.
/usr/bin/clang -std=c11 -Wall -Wextra -Werror -Wno-deprecated-declarations \
  -O2 -fstack-protector-strong "$SCRIPT_DIR/reader.c" \
  -framework Security -framework CoreFoundation -o "$OUTPUT/reader-candidate"
/usr/bin/codesign --force --sign - --options runtime "$OUTPUT/reader-candidate"
/usr/bin/codesign --verify --strict "$OUTPUT/reader-candidate"
/usr/bin/shasum -a 256 "$OUTPUT/reader-candidate"
