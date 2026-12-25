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

INPUT=$(cat)

# Delegate the heavy lifting (finding the file, reading the record) to the Python validator. This keeps the bash hook tiny.
echo "$INPUT" | python3 __HARNESS_HOME__/.claude/hooks/product-inline-image-validator.py
exit $?
