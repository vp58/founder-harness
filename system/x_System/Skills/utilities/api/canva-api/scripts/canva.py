#!/usr/bin/env python3
"""
Canva Connect API - template suggest, fill, and export.

Usage:
  python3 canva.py list
  python3 canva.py suggest --query "LinkedIn post" --image /path/to/img.png [--auto]
  python3 canva.py fill --template-id <ID> --image /path/to/img.png [--output /path/out.png]
"""

import argparse
import json
import math
import os
import sys
import time
from datetime import datetime
from pathlib import Path

import requests

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
BASE_URL = "https://api.canva.com/rest/v1"
ROOT = next(p for p in Path(__file__).resolve().parents if (p / "x_System").is_dir())      # this folder, wherever it is
DEFAULT_EXPORT_DIR = ROOT / "x_System" / "Attachments" / "canva-exports"

# Aspect ratio hints per common use-case keyword
ASPECT_HINTS = {
    "linkedin": [(1.0, "square"), (1.91, "landscape")],
    "instagram": [(1.0, "square"), (0.8, "portrait")],
    "story": [(0.5625, "9:16")],
    "facebook": [(1.91, "landscape")],
    "twitter": [(1.91, "landscape")],
    "x post": [(1.91, "landscape")],
    "youtube": [(1.78, "16:9")],
    "thumbnail": [(1.78, "16:9")],
    "banner": [(3.0, "wide")],
    "portrait": [(0.7071, "A4 portrait")],
    "presentation": [(1.78, "16:9")],
    "slide": [(1.78, "16:9")],
}

# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------

def load_token() -> str:
    # Try env var first
    token = os.environ.get("CANVA_API_TOKEN", "").strip()
    if token:
        return token
    import subprocess
    token = subprocess.run([str(ROOT / "x_System/Scripts/get-secret.sh"), "canva-api-key"], capture_output=True, text=True).stdout.strip()
    if token:
        return token
    print("ERROR: Canva API token not found. Store it with:")
    print("  python3 x_System/Scripts/keychain_login_write.py --prompt --allow-agents canva-api-key")
    print()
    print("Get a token at: https://www.canva.com/developers/")
    sys.exit(1)


def headers(token: str) -> dict:
    return {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }


# ---------------------------------------------------------------------------
# API helpers
# ---------------------------------------------------------------------------

def api_get(token: str, path: str, params: dict = None) -> dict:
    url = f"{BASE_URL}{path}"
    resp = requests.get(url, headers=headers(token), params=params, timeout=30)
    if resp.status_code == 429:
        retry_after = int(resp.headers.get("Retry-After", 5))
        print(f"  Rate limited. Waiting {retry_after}s...")
        time.sleep(retry_after)
        resp = requests.get(url, headers=headers(token), params=params, timeout=30)
    resp.raise_for_status()
    return resp.json()


def api_post(token: str, path: str, body: dict) -> dict:
    url = f"{BASE_URL}{path}"
    resp = requests.post(url, headers=headers(token), json=body, timeout=60)
    if resp.status_code == 429:
        retry_after = int(resp.headers.get("Retry-After", 5))
        print(f"  Rate limited. Waiting {retry_after}s...")
        time.sleep(retry_after)
        resp = requests.post(url, headers=headers(token), json=body, timeout=60)
    resp.raise_for_status()
    return resp.json()


def poll_job(token: str, path: str, job_id: str, timeout: int = 60) -> dict:
    """Poll an async job endpoint until status == success or failure."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        result = api_get(token, f"{path}/{job_id}")
        job = result.get("job", result)
        status = job.get("status", "")
        if status == "success":
            return job
        if status == "failed":
            raise RuntimeError(f"Job {job_id} failed: {job}")
        print(f"  Waiting for job {job_id} (status: {status})...")
        time.sleep(2)
    raise TimeoutError(f"Job {job_id} timed out after {timeout}s")


# ---------------------------------------------------------------------------
# Template fetching
# ---------------------------------------------------------------------------

def list_brand_templates(token: str) -> list[dict]:
    """Fetch all brand templates, handling pagination."""
    templates = []
    params = {"limit": 50}
    while True:
        data = api_get(token, "/brand-templates", params=params)
        batch = data.get("items", [])
        templates.extend(batch)
        cursor = data.get("continuation")
        if not cursor:
            break
        params["continuation"] = cursor
    return templates


# ---------------------------------------------------------------------------
# Ranking
# ---------------------------------------------------------------------------

def score_template(template: dict, query: str) -> tuple[float, str]:
    """
    Returns (score 0..1, reason string).

    Scoring breakdown:
      keyword_match   40%
      aspect_ratio    30%
      recency         15%
      image_slots     15%
    """
    title = (template.get("title") or "").lower()
    query_lower = query.lower()
    query_words = set(query_lower.split())

    # --- Keyword match (40%) ---
    title_words = set(title.split())
    overlap = query_words & title_words
    kw_score = min(len(overlap) / max(len(query_words), 1), 1.0)

    # Also do substring match for partial hits
    substr_hits = sum(1 for w in query_words if w in title)
    kw_score = max(kw_score, min(substr_hits / max(len(query_words), 1), 1.0))

    # --- Aspect ratio match (30%) ---
    ar_score = 0.0
    thumbnail = template.get("thumbnail") or {}
    tw = thumbnail.get("width", 0)
    th = thumbnail.get("height", 1)
    actual_ar = tw / th if th else 1.0

    best_ar_score = 0.0
    for kw, hints in ASPECT_HINTS.items():
        if kw in query_lower:
            for target_ar, _ in hints:
                # Score = 1 - normalized distance
                diff = abs(actual_ar - target_ar) / max(target_ar, 1.0)
                s = max(0.0, 1.0 - diff)
                best_ar_score = max(best_ar_score, s)
    ar_score = best_ar_score if best_ar_score > 0 else 0.5  # neutral if no hint matched

    # --- Recency (15%) ---
    updated_at = template.get("updated_at", 0) or 0
    now = time.time()
    age_days = (now - updated_at / 1000) / 86400 if updated_at else 365
    recency_score = max(0.0, 1.0 - age_days / 365)

    # --- Image slots (15%) ---
    # The brand-templates list endpoint doesn't include element counts in all versions.
    # We score based on title keywords suggesting single-image use.
    single_image_keywords = {"post", "card", "banner", "cover", "thumbnail", "image", "photo"}
    multi_image_keywords = {"carousel", "collage", "grid", "multiple"}
    img_score = 0.5
    if any(k in title for k in single_image_keywords):
        img_score = 1.0
    if any(k in title for k in multi_image_keywords):
        img_score = 0.2

    # --- Composite ---
    score = (kw_score * 0.40) + (ar_score * 0.30) + (recency_score * 0.15) + (img_score * 0.15)

    reasons = []
    if overlap:
        reasons.append(f"title matches: {', '.join(sorted(overlap))}")
    if best_ar_score > 0.7:
        reasons.append("good aspect ratio for use case")
    if recency_score > 0.7:
        reasons.append("recently updated")

    reason = "; ".join(reasons) if reasons else "general match"
    return score, reason


def rank_templates(templates: list[dict], query: str) -> list[dict]:
    """Return templates sorted by score descending, with score/reason attached."""
    scored = []
    for t in templates:
        score, reason = score_template(t, query)
        scored.append({**t, "_score": score, "_reason": reason})
    scored.sort(key=lambda x: x["_score"], reverse=True)
    return scored


# ---------------------------------------------------------------------------
# Asset upload
# ---------------------------------------------------------------------------

def upload_image(token: str, image_path: Path) -> str:
    """Upload a local image to Canva and return the asset ID."""
    import base64

    image_bytes = image_path.read_bytes()
    b64 = base64.b64encode(image_bytes).decode()
    mime = "image/png" if image_path.suffix.lower() == ".png" else "image/jpeg"

    # Canva asset upload uses a multipart upload flow
    # Step 1: initiate upload
    init_resp = api_post(token, "/asset-uploads", {
        "name": image_path.name,
        "content_type": mime,
    })
    upload_url = init_resp.get("asset_upload_url") or init_resp.get("url", "")
    upload_id = init_resp.get("job", {}).get("id") or init_resp.get("id", "")

    if upload_url:
        # Step 2: PUT the file bytes to the pre-signed URL
        put_resp = requests.put(
            upload_url,
            data=image_bytes,
            headers={"Content-Type": mime},
            timeout=120,
        )
        put_resp.raise_for_status()

    # Step 3: poll for completion if we have a job ID
    if upload_id:
        job = poll_job(token, "/asset-uploads", upload_id)
        asset_id = job.get("asset", {}).get("id") or job.get("id")
        if asset_id:
            return asset_id

    # Fallback: asset ID may be in init response directly
    asset = init_resp.get("asset", {})
    if asset.get("id"):
        return asset["id"]

    raise RuntimeError(f"Could not determine asset ID from upload response: {init_resp}")


# ---------------------------------------------------------------------------
# Autofill
# ---------------------------------------------------------------------------

def autofill_template(token: str, template_id: str, asset_id: str) -> str:
    """
    Create a design from a brand template with the given image asset.
    Returns the new design ID.
    """
    # Fetch template to find the first image data field name
    tmpl = api_get(token, f"/brand-templates/{template_id}")
    data_fields = tmpl.get("dataset", {}).get("data_fields") or []

    # Find first image-type field
    image_field = None
    for field in data_fields:
        if field.get("type") == "image":
            image_field = field.get("name")
            break

    if not image_field:
        # Some templates expose elements differently; try "image" as default key
        image_field = "image"
        print(f"  Warning: no image data field found in template. Trying key 'image'.")

    body = {
        "brand_template_id": template_id,
        "title": f"Export {datetime.now().strftime('%Y-%m-%d %H:%M')}",
        "data": {
            image_field: {
                "type": "image",
                "asset_id": asset_id,
            }
        },
    }

    resp = api_post(token, "/autofills", body)
    job_id = resp.get("job", {}).get("id") or resp.get("id")
    job = poll_job(token, "/autofills", job_id)
    design_id = job.get("design", {}).get("id")
    if not design_id:
        raise RuntimeError(f"Autofill did not return a design ID: {job}")
    return design_id


# ---------------------------------------------------------------------------
# Export
# ---------------------------------------------------------------------------

def export_design(token: str, design_id: str) -> str:
    """Export a design as PNG and return the download URL."""
    resp = api_post(token, "/exports", {
        "design_id": design_id,
        "format": "png",
    })
    job_id = resp.get("job", {}).get("id") or resp.get("id")
    job = poll_job(token, "/exports", job_id)
    urls = job.get("urls", [])
    if not urls:
        raise RuntimeError(f"Export did not return download URLs: {job}")
    return urls[0]


def download_file(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    resp = requests.get(url, timeout=120, stream=True)
    resp.raise_for_status()
    with open(dest, "wb") as f:
        for chunk in resp.iter_content(chunk_size=8192):
            f.write(chunk)


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------

def cmd_list(args, token: str) -> None:
    print("Fetching brand templates...")
    templates = list_brand_templates(token)
    if not templates:
        print("No brand templates found.")
        return
    print(f"\nFound {len(templates)} brand template(s):\n")
    for t in templates:
        print(f"  ID:    {t.get('id')}")
        print(f"  Title: {t.get('title', '(untitled)')}")
        thumb = (t.get("thumbnail") or {}).get("url", "")
        if thumb:
            print(f"  Thumb: {thumb}")
        print()


def cmd_suggest(args, token: str) -> None:
    query = args.query
    image_path = Path(args.image) if args.image else None
    auto = args.auto

    print(f"Fetching brand templates...")
    templates = list_brand_templates(token)
    if not templates:
        print("No brand templates found in your Canva account.")
        sys.exit(1)

    print(f"Ranking {len(templates)} template(s) against: \"{query}\"\n")
    ranked = rank_templates(templates, query)
    top3 = ranked[:3]

    # Display top 3
    print("=" * 60)
    print("TOP 3 TEMPLATE SUGGESTIONS")
    print("=" * 60)
    for i, t in enumerate(top3, 1):
        marker = " <-- #1 PICK" if i == 1 else ""
        print(f"\n[{i}]{marker}")
        print(f"  Name:  {t.get('title', '(untitled)')}")
        print(f"  ID:    {t.get('id')}")
        print(f"  Score: {t['_score']:.2f}")
        print(f"  Why:   {t['_reason']}")
        thumb = (t.get("thumbnail") or {}).get("url", "")
        if thumb:
            print(f"  Thumb: {thumb}")
    print()

    # Determine which template to use
    chosen = top3[0]
    if not auto:
        print(f"Auto-pick is OFF. Proceeding with #1: \"{chosen.get('title', chosen['id'])}\"")
        print("(Pass --auto to skip this prompt, or re-run with --template-id to override.)\n")
        resp = input("Press Enter to use #1, or type 2/3 to use another suggestion: ").strip()
        if resp == "2" and len(top3) >= 2:
            chosen = top3[1]
        elif resp == "3" and len(top3) >= 3:
            chosen = top3[2]
    else:
        print(f"Auto-pick ON. Using #1: \"{chosen.get('title', chosen['id'])}\"")

    if not image_path:
        print("\nNo --image provided. Showing suggestions only (no fill/export).")
        return

    _fill_and_export(token, chosen["id"], chosen.get("title", chosen["id"]), image_path, args.output)


def cmd_fill(args, token: str) -> None:
    template_id = args.template_id
    image_path = Path(args.image)
    _fill_and_export(token, template_id, template_id, image_path, args.output)


def _fill_and_export(token, template_id, template_name, image_path, output_arg):
    if not image_path.exists():
        print(f"ERROR: Image not found: {image_path}")
        sys.exit(1)

    print(f"\nUploading image: {image_path.name}...")
    asset_id = upload_image(token, image_path)
    print(f"  Asset ID: {asset_id}")

    print(f"\nAutofilling template \"{template_name}\"...")
    design_id = autofill_template(token, template_id, asset_id)
    print(f"  Design ID: {design_id}")

    print(f"\nExporting as PNG...")
    download_url = export_design(token, design_id)

    # Determine output path
    if output_arg:
        dest = Path(output_arg)
    else:
        slug = template_name.lower().replace(" ", "-").replace("/", "-")[:40]
        ts = datetime.now().strftime("%Y%m%d-%H%M%S")
        dest = DEFAULT_EXPORT_DIR / f"{slug}-{ts}.png"

    print(f"  Downloading to: {dest}")
    download_file(download_url, dest)

    print(f"\nDone! PNG saved to:\n  {dest.resolve()}")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Canva Connect API tool")
    sub = parser.add_subparsers(dest="command", required=True)

    # list
    sub.add_parser("list", help="List all brand templates")

    # suggest
    p_suggest = sub.add_parser("suggest", help="Rank templates and suggest top 3")
    p_suggest.add_argument("--query", required=True, help="Describe the use case (e.g. 'LinkedIn post with screenshot')")
    p_suggest.add_argument("--image", help="Path to replacement image (optional; if omitted, shows suggestions only)")
    p_suggest.add_argument("--auto", action="store_true", help="Auto-pick #1 without prompting")
    p_suggest.add_argument("--output", help="Output PNG path (optional)")

    # fill
    p_fill = sub.add_parser("fill", help="Fill a specific template with an image and export")
    p_fill.add_argument("--template-id", required=True, help="Canva brand template ID")
    p_fill.add_argument("--image", required=True, help="Path to replacement image")
    p_fill.add_argument("--output", help="Output PNG path (optional)")

    args = parser.parse_args()
    token = load_token()

    if args.command == "list":
        cmd_list(args, token)
    elif args.command == "suggest":
        cmd_suggest(args, token)
    elif args.command == "fill":
        cmd_fill(args, token)


if __name__ == "__main__":
    main()
