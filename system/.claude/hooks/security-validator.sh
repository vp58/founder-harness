#!/bin/bash
# Two checks on every shell command, for Claude Code and Codex: security_validator.py (destructive and unsafe commands)
# and skill_source_gate.py (new skills only from a source the owner named). Either one can refuse; no clean yes means no.
root=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd) && cd "$root" || exit 2
validator="security_validator.py"
call=$(cat; printf x) || exit 2      # the x keeps a last line break
printf '%s' "${call%x}" | x_System/Scripts/hook-python -I -S ".claude/hooks/$validator" --detector "$root/x_System/Scripts/hook_command_detect.py" || exit 2
printf '%s' "${call%x}" | x_System/Scripts/hook-python -I -S x_System/Scripts/skill_source_gate.py || exit 2
exit 0
