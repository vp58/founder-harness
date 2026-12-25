#!/usr/bin/env python3
"""Retired JSON picker. Compatibility reads use the live Posts spreadsheet."""
import subprocess
import sys
from pathlib import Path
if len(sys.argv) == 2 and sys.argv[1] in {"status", "next"}:
    command = "status" if sys.argv[1] == "status" else "dry-run"
    raise SystemExit(subprocess.call([sys.executable, str(Path(__file__).with_name("site_b_alternatives_run.py")), command]))
raise SystemExit("Legacy JSON mutations are disabled. Use the existing sheet-backed alternatives runner; rank IDs are no longer queue identities.")
