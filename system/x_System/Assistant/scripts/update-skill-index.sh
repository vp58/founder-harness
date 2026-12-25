#!/usr/bin/env bash
_harness=$(CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]:-$0}")/../../.." && pwd)
# update-skill-index.sh - Auto-add new skills to _index.md
# Called by a PostToolUse hook when a SKILL.md is written.
# Receives the file path as $1 (from hook context via stdin JSON).
#
# Checks if the skill's parent folder is already in _index.md.
# If not, appends it to the end of the folder tree.

set -euo pipefail

VAULT="$_harness"
INDEX="${VAULT}/x_System/Skills/_index.md"

# Read the file path from the hook's JSON stdin
INPUT=$(cat)
FILE_PATH=$(echo "${INPUT}" | python3 -c "import sys,json; d=json.load(sys.stdin); print(d.get('tool_input',{}).get('file_path',''))" 2>/dev/null || echo "")

# Only act on SKILL.md files under x_System/Skills/
if [[ "${FILE_PATH}" != *"x_System/Skills/"*"SKILL.md"* ]]; then
    exit 0
fi

# Extract the relative skill folder path (e.g., "utilities/api/example-api")
RELATIVE=$(echo "${FILE_PATH}" | sed "s|.*x_System/Skills/||" | sed "s|/SKILL.md||")

# Skip vendor packs
if echo "${RELATIVE}" | grep -qE "seomachine|microsoft-skills|marketingskills|financial-services-plugins|cybersecurity-skills"; then
    exit 0
fi

# Check if already in index
FOLDER_NAME=$(basename "${RELATIVE}")
if grep -q "${FOLDER_NAME}/" "${INDEX}" 2>/dev/null; then
    exit 0
fi

# Get the skill description from frontmatter
DESC=$(head -10 "${FILE_PATH}" | grep "^description:" | sed 's/^description: *//' | head -c 80)

# Append notification - we don't try to insert into the tree (too fragile),
# instead append to an "Auto-detected new skills" section
if ! grep -q "## Auto-detected New Skills" "${INDEX}"; then
    echo "" >> "${INDEX}"
    echo "## Auto-detected New Skills" >> "${INDEX}"
    echo "" >> "${INDEX}"
    echo "Skills detected after last full index rebuild. Merge into folder tree on next rebuild." >> "${INDEX}"
    echo "" >> "${INDEX}"
fi

echo "- \`${RELATIVE}/\` -- ${DESC}" >> "${INDEX}"
