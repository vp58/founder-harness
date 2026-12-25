#!/bin/bash
_harness=$(CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]:-$0}")/../.." && pwd)
# YourCompany Blog Hero Validator Hook - PreToolUse on Bash
# Blocks a direct upload of a header picture when the picture has no record, or its
# record fails image_truth.py. The rules are in
# x_System/Skills/marketing/websites/yourcompany/references/image-system.md.
#
# Exit codes:
#   0 = allow
#   2 = block (stderr fed back to Claude)

INPUT=$(cat)
CMD=$(echo "$INPUT" | python3 -c "import sys,json; print(json.load(sys.stdin).get('tool_input',{}).get('command',''))" 2>/dev/null)

# Fast path: not a WP media POST, allow.
if ! echo "$CMD" | grep -qiE 'company\.example/wp-json/wp/v2/media'; then

    exit 0
fi

# Detect hero intent: Content-Disposition filename contains "hero".
HERO_INTENT=0
if echo "$CMD" | grep -qiE 'filename="[^"]*hero[^"]*"'; then
    HERO_INTENT=1
fi
# Or the PNG filename being referenced in open() contains "hero" in its final path component.
if echo "$CMD" | grep -qiE "open\(['\"][^'\"]*hero[^'\"]*\.(png|jpg|jpeg|webp)['\"]"; then
    HERO_INTENT=1
fi

if [ "$HERO_INTENT" -eq 0 ]; then
    # Not a hero upload (e.g., inline post image, quote card, diagram). Allow.
    exit 0
fi

# Header upload found. Check the picture's record with the same rule the upload script uses.
RULE="$_harness/x_System/Skills/marketing/websites/yourcompany/scripts/image_truth.py"
PICTURE=$(echo "$CMD" | grep -oE "[A-Za-z0-9_./~-]*/[A-Za-z0-9_.-]*hero[A-Za-z0-9_.-]*\.(png|jpg|jpeg|webp)" | head -1)
if [ -n "$PICTURE" ] && WHY=$(python3 "$RULE" check --image "$PICTURE" 2>&1); then
    exit 0
fi

cat >&2 <<EOF
BLOCKED: this header picture may not be published.
${WHY:-The picture's path could not be read from the command.}

Correct the picture or its record, then upload it with
x_System/Skills/marketing/websites/yourcompany/scripts/upload_blog_hero.py.
The rules are in yourcompany/references/image-system.md. There is no override.
EOF
exit 2
