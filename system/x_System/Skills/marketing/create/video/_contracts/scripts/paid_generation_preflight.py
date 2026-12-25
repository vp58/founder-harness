#!/usr/bin/env python3
"""Write or check a paid-video-generation preflight file.

This script never calls a paid API. It only records an estimate and
refuses to report status=approved unless the file already contains
Owner's explicit OK.

usage:
  paid_generation_preflight.py write --out PATH --recipe ID --provider NAME \\
      --model ID --seconds N --clips N --retakes N --unit-price 0.10 \\
      --estimate 4.80 --cap 10 --why "..."
  paid_generation_preflight.py check PATH
  paid_generation_preflight.py approve PATH   # dry reminder only; does not approve
"""
from __future__ import annotations
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(next(p for p in _Path(__file__).resolve().parents if (p / "x_System").is_dir()) / "x_System/Scripts"))
import owner_settings as _owner_settings      # the owner's time zone (owner.yaml), read each time this runs

import argparse
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ET = ZoneInfo(_owner_settings.time_zone())

SHUTDOWN_PREVIEW_IDS = {
    "veo-3.1-generate-preview",
    "veo-3.1-fast-generate-preview",
    "veo-3.1-lite-generate-preview",
}


def now_et() -> str:
    return datetime.now(ET).strftime("%Y-%m-%d %-I:%M %p ET")


def write(args: argparse.Namespace) -> int:
    estimate = float(args.estimate)
    cap = float(args.cap)
    if args.model in SHUTDOWN_PREVIEW_IDS:
        print(
            f"ERROR: {args.model} was shut down on 2026-10-22. "
            "See _contracts/veo-model-status.md. Pick a live model after list_veo_models.py.",
            file=sys.stderr,
        )
        return 2
    fits = estimate <= cap
    status = "pending-owner"
    body = f"""# Paid generation preflight

- written: {now_et()}
- recipe: {args.recipe}
- provider: {args.provider}
- model: {args.model}
- resolution: {args.resolution}
- seconds_per_clip: {args.seconds}
- clips: {args.clips}
- planned_retakes: {args.retakes}
- unit_price_usd: {args.unit_price}
- all_in_estimate_usd: {estimate:.2f}
- cap_usd: {cap:.2f}
- fits_cap: {str(fits).lower()}
- why: {args.why}
- status: {status}
- approved: no
- approved_by:
- approved_at:
- approved_cap_usd:

Ask Owner: OK to spend up to ${estimate:.2f} on this run, cap ${cap:.2f}?
Do not start the paid generate call until status is approved.
"""
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(body)
    print(out)
    print(body)
    if not fits:
        print("ERROR: estimate is above the cap. Do not run. Ask Owner to raise the cap or shrink the job.", file=sys.stderr)
        return 3
    return 0


def parse_fields(path: Path) -> dict[str, str]:
    fields: dict[str, str] = {}
    for line in path.read_text().splitlines():
        line = line.strip()
        if line.startswith("- ") and ":" in line:
            key, val = line[2:].split(":", 1)
            fields[key.strip()] = val.strip()
    return fields


def check(path: Path) -> int:
    if not path.is_file():
        print(f"ERROR: no preflight file at {path}", file=sys.stderr)
        return 1
    fields = parse_fields(path)
    model = fields.get("model", "")
    if model in SHUTDOWN_PREVIEW_IDS:
        print(f"ERROR: preflight names shut-down model {model}.", file=sys.stderr)
        return 2
    status = fields.get("status", "")
    approved = fields.get("approved", "no").lower()
    if status == "approved" and approved in {"yes", "true"} and fields.get("approved_by"):
        print(f"OK: approved by {fields.get('approved_by')} at {fields.get('approved_at')} cap ${fields.get('approved_cap_usd')}")
        return 0
    print(
        "BLOCKED: paid generation is not approved. "
        "Present the estimate to Owner and wait. See _contracts/paid-generation-preflight.md.",
        file=sys.stderr,
    )
    return 4


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)

    w = sub.add_parser("write")
    w.add_argument("--out", required=True)
    w.add_argument("--recipe", required=True)
    w.add_argument("--provider", required=True)
    w.add_argument("--model", required=True)
    w.add_argument("--seconds", default="8")
    w.add_argument("--clips", default="1")
    w.add_argument("--retakes", default="0")
    w.add_argument("--unit-price", default="0")
    w.add_argument("--estimate", required=True)
    w.add_argument("--cap", default="10")
    w.add_argument("--resolution", default="720p")
    w.add_argument("--why", default="")

    c = sub.add_parser("check")
    c.add_argument("path")

    a = sub.add_parser("approve")
    a.add_argument("path")

    args = p.parse_args()
    if args.cmd == "write":
        return write(args)
    if args.cmd == "check":
        return check(Path(args.path))
    print(
        "This script cannot approve a spend. Owner has to say yes on the estimate, "
        "then someone records approved: yes, approved_by, approved_at, and approved_cap_usd in the file.",
        file=sys.stderr,
    )
    return 5


if __name__ == "__main__":
    raise SystemExit(main())
