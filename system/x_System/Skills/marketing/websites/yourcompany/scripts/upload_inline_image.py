#!/usr/bin/env python3
"""Upload a blog inline image to YourCompany WP media library.

Direct WP REST upload for non-demand-page inline images (blog / blog-refresh).
Sets alt_text, attaches to a post, and prints the verified media JSON.

Usage:
    upload_inline_image.py --png /tmp/inline_x.png --alt "..." --post-id 12345 [--slug hr-tools-toolname]
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
import image_truth

VAULT = next((p for p in Path(__file__).resolve().parents if (p / "x_System").is_dir()), Path("__HARNESS_HOME__"))      # this folder, wherever it is
GET_SECRET = str(VAULT / "x_System" / "Scripts" / "get-secret.sh")
WP_BASE = "https://company.example/wp-json/wp/v2"


def sec(name):
    return subprocess.check_output([GET_SECRET, name], text=True).strip()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--png", required=True)

    p.add_argument("--post-id", type=int, default=0)
    p.add_argument("--slug", default="")
    args = p.parse_args()

    png = Path(args.png)
    problems = image_truth.check_file(png)
    if problems:
        print("This picture may not be published:\n- " + "\n- ".join(problems), file=sys.stderr)
        return 1
    record = json.loads(image_truth.record_path(png).read_text())

    auth = (sec("yourco-wp-username"), sec("yourco-wp-app-password"))
    stem = args.slug or png.stem
    fname = f"{stem}.png"

    with open(png, "rb") as fh:
        data = fh.read()
    r = requests.post(
        f"{WP_BASE}/media",
        auth=auth,
        headers={
            "Content-Disposition": f'attachment; filename="{fname}"',
            "Content-Type": "image/png",
        },
        data=data,
        timeout=180,
    )
    r.raise_for_status()
    media = r.json()
    mid = media["id"]

    # Set alt_text + title + parent
    payload = {"alt_text": record["alt_text"], "caption": record["caption"], "title": stem}
    if args.post_id:
        payload["post"] = args.post_id
    r2 = requests.post(f"{WP_BASE}/media/{mid}", auth=auth, json=payload, timeout=60)
    r2.raise_for_status()
    verified = r2.json()

    out = {
        "id": mid,
        "source_url": verified.get("source_url"),
        "alt_text": verified.get("alt_text"),
    }
    # verify alt stuck
    if (verified.get("alt_text") or "").strip() != record["alt_text"].strip():
        print(f"WARNING: alt_text mismatch: {verified.get('alt_text')!r}", file=sys.stderr)
    print(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
