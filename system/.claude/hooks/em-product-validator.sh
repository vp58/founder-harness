#!/bin/bash
# Em-YourProduct Validator Hook - PreToolUse on Write and Edit
# Blocks file writes that contain em dashes (-).
# Exit codes:
#   0 = allow
#   2 = block (em dash found, stderr fed back to Claude)

INPUT=$(cat)
TOOL_NAME=$(echo "$INPUT" | python3 -c "import sys,json; print(json.load(sys.stdin).get('tool_name',''))" 2>/dev/null)

case "$TOOL_NAME" in
    Write)
        CONTENT=$(echo "$INPUT" | python3 -c "import sys,json; print(json.load(sys.stdin).get('tool_input',{}).get('content',''))" 2>/dev/null)
        ;;
    Edit)
        CONTENT=$(echo "$INPUT" | python3 -c "import sys,json; print(json.load(sys.stdin).get('tool_input',{}).get('new_string',''))" 2>/dev/null)
        ;;
    *)
        exit 0
        ;;
esac

# Check for em dash (U+2014)
if echo "$CONTENT" | grep -q $'\xe2\x80\x94'; then
    echo "BLOCKED: Em dash (-) found in content. Replace with a comma, semicolon, or period and retry." >&2
    exit 2
fi

exit 0
