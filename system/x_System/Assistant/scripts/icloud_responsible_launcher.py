#!/opt/homebrew/bin/python3.14
"""Launch a LaunchAgent job so macOS privacy checks see Python, not /usr/bin/env.

Why: run-cron.sh starts with `#!/usr/bin/env bash`,
so when launchd runs it directly, macOS treats /usr/bin/env as the responsible
app. /usr/bin/env has no "Files and Folders > iCloud Drive" grant, so every
read of ~/Library/Mobile Documents fails with "Operation not permitted" and no
prompt is ever shown. Homebrew python3.14 already holds that grant (verified in
the macOS TCC log), so it must be the process launchd starts. This script
stays alive as the parent and runs the real command as a child; children
inherit the parent's responsibility, so the iCloud read is allowed.

Use only for jobs that must read iCloud Drive. No prompt, no new permission.

Usage (ProgramArguments):
  /opt/homebrew/bin/python3.14 icloud_responsible_launcher.py <command> [args...]
"""
import subprocess
import sys

if len(sys.argv) < 2:
    sys.exit("usage: icloud_responsible_launcher.py <command> [args...]")
sys.exit(subprocess.call(sys.argv[1:]))
