#!/bin/bash
# Picture check, run before a Bash command.
#
# Blocks a direct picture upload to the site when the picture has no record, or its
# record fails image_truth.py. The rules are in
# x_System/Skills/marketing/websites/yourcompany/references/image-system.md.
#
# Exit codes:
#   0 = allow
#   2 = block (stderr fed back to Claude)

INPUT=$(cat) || exit 2
CMD=$(/usr/bin/jq -er '.tool_input.command // ""' <<<"$INPUT") || exit 2

# BOFU verifier scripts read WP media metadata to check featured image dimensions.
# They are read-only verifier gates, not demand-page inline image uploads.
if [[ "$CMD" == *x_System/Skills/marketing/websites/yourcompany/bofu-page/verifier/verify.py* ]]; then
    exit 0
fi

# Delegate the heavy lifting (finding the file, reading the record) to the Python validator. This keeps the bash hook tiny.
exec python3 -I -S __HARNESS_HOME__/.claude/hooks/product-inline-image-validator.py <<<"$INPUT"
