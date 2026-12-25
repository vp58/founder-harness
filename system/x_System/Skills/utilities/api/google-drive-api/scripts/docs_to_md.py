#!/usr/bin/env python3
"""
docs_to_md.py: Export a Google Doc to Markdown via gws.

Usage:
  docs_to_md.py <doc-id-or-url> [--account work|personal] [--out PATH]

Examples:
  docs_to_md.py 1abc...xyz
  docs_to_md.py https://docs.google.com/document/d/1abc.../edit --account work
  docs_to_md.py 1abc... --out ~/Desktop/note.md
"""

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

ACCOUNT_CONFIG_DIRS = {
    "personal": os.path.expanduser("~/.config/gws-personal"),
    "work": os.path.expanduser("~/.config/gws-work"),
}

DOC_ID_RE = re.compile(r"/document/d/([a-zA-Z0-9_-]+)")


def extract_doc_id(raw: str) -> str:
    m = DOC_ID_RE.search(raw)
    if m:
        return m.group(1)
    return raw.strip()


def detect_account(raw: str) -> str:
    if "/u/1/" in raw:
        return "work"
    return "personal"


def export_doc(doc_id: str, account: str, out_path: str, only: bool = False) -> None:
    """Export via the reviewed token supplier + Drive REST (export_file.py).

    Bare `gws` can block on the native keyring and `gws-acct` has no
    export route, so avoid shelling out to gws.
    """
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from export_file import ExportFailed, export
    data = None
    errors = []
    # The URL hint is weak (a work doc opened without /u/1/ looks personal),
    # so try the hinted account first, then the other one. With --account, only that one is used.
    for acct in [account] + ([] if only else [a for a in ("work", "personal") if a != account]):
        try:
            data, _ = export(doc_id, acct, "text/markdown")
            sys.stderr.write("read with the %s account\n" % acct)
            break
        except ExportFailed as e:
            errors.append("%s: %s" % (acct, e))
    if data is None:
        sys.stderr.write("; ".join(errors) + "\n")
        sys.exit(1)
    if out_path == "/dev/stdout":
        sys.stdout.buffer.write(data)
        sys.stdout.flush()
    else:
        Path(out_path).write_bytes(data)


def main() -> None:
    p = argparse.ArgumentParser(description="Export a Google Doc to Markdown via gws.")
    p.add_argument("doc", help="Google Doc ID or full URL")
    p.add_argument(
        "--account",
        choices=["work", "personal"],
        help="Use only this account. Without it, both are tried, the likelier one first",
    )
    p.add_argument("--out", help="Output file path (default: stdout)")
    args = p.parse_args()

    doc_id = extract_doc_id(args.doc)
    account = args.account or detect_account(args.doc)

    if args.out:
        out_path = Path(os.path.expanduser(args.out)).resolve()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        export_doc(doc_id, account, str(out_path), only=bool(args.account))
        size = out_path.stat().st_size
        print(f"Wrote {size} bytes to {out_path}", file=sys.stderr)
    else:
        export_doc(doc_id, account, "/dev/stdout", only=bool(args.account))


if __name__ == "__main__":
    main()
