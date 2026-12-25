#!/usr/bin/env python3
"""Check a header picture against its record, then upload it.

The rule is in image_truth.py: a picture never passes for something it is not.
The record is <picture>.qa.json. Its alt text and caption go to the site with the
picture, so a label such as "Illustration" is stored with it. Notes on how it was
made stay in the .json file beside the picture and are never uploaded.

Usage:
  upload_blog_hero.py --png /tmp/blog_hero_final_<slug>.png --post-id 12345

  # Or with explicit slug if --post-id is not yet known:
  upload_blog_hero.py --png /tmp/blog_hero_final_<slug>.png --slug <slug>


On success prints the new media id on stdout. Returns non-zero exit on any
upload error, sidecar issue, or verification failure.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import subprocess
import sys

import requests

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import image_truth

VAULT = pathlib.Path("__HARNESS_HOME__")
GET_SECRET = str(VAULT / "x_System" / "Scripts" / "get-secret.sh")
WP_BASE = "https://company.example/wp-json/wp/v2"

SIDECAR_BEGIN = "<!--BEGIN-YourCompany-HERO-SIDECAR-->"
SIDECAR_END = "<!--END-YourCompany-HERO-SIDECAR-->"


def auth() -> tuple[str, str]:
    user = subprocess.check_output([GET_SECRET, "yourco-wp-username"], text=True).strip()
    pw = subprocess.check_output([GET_SECRET, "yourco-wp-app-password"], text=True).strip()
    return (user, pw)



def upload(
    png_path: pathlib.Path,
    slug: str | None = None,
    post_id: int | None = None,
    replace_media_id: int | None = None,
    post_type: str = "posts",
) -> dict:
    if not png_path.exists():
        raise FileNotFoundError(png_path)
    if not png_path.name.startswith("blog_hero_final_"):
        raise ValueError(
            f"PNG filename must start with 'blog_hero_final_': {png_path.name}"
        )

    problems = image_truth.check_file(png_path)
    if problems:
        raise ValueError("this picture may not be published: " + "; ".join(problems))
    record = json.loads(image_truth.record_path(png_path).read_text())
    sidecar_path = png_path.with_suffix(".json")
    sidecar = json.loads(sidecar_path.read_text()) if sidecar_path.exists() else None

    derived_slug = png_path.stem[len("blog_hero_final_"):]
    if slug and slug != derived_slug:
        raise ValueError(
            f"slug mismatch: arg={slug!r} but PNG filename derives {derived_slug!r}"
        )
    slug = slug or derived_slug

    a = auth()

    # A failed verifier run may need one regenerated hero under the same
    # canonical filename. Only replace the current hero of the exact draft
    # page, and only when the attachment filename belongs to this slug.
    if replace_media_id is not None:
        if post_id is None:
            raise ValueError("--replace-media-id requires --post-id")
        page_resp = requests.get(
            f"{WP_BASE}/{post_type}/{post_id}",
            auth=a,
            params={"context": "edit", "_fields": "id,status,featured_media"},
            timeout=30,
        )
        page_resp.raise_for_status()
        page = page_resp.json()
        if page.get("status") != "draft" or int(page.get("featured_media") or 0) != replace_media_id:
            raise RuntimeError("replacement guard failed: page is not the matching draft")
        old_resp = requests.get(
            f"{WP_BASE}/media/{replace_media_id}",
            auth=a,
            params={"context": "edit", "_fields": "id,post,source_url"},
            timeout=30,
        )
        old_resp.raise_for_status()
        old = old_resp.json()
        expected_name = f"blog_hero_final_{slug}.png"
        if int(old.get("post") or 0) != post_id or not (old.get("source_url") or "").endswith(expected_name):
            raise RuntimeError("replacement guard failed: attachment ownership or filename mismatch")
        delete_resp = requests.delete(
            f"{WP_BASE}/media/{replace_media_id}",
            auth=a,
            params={"force": "true"},
            timeout=60,
        )
        delete_resp.raise_for_status()

    # Upload the PNG bytes. WP REST media defaults status to "inherit" when
    # not specified; we don't pass it explicitly because the REST enum doesn't
    # accept that value even though it's the underlying DB default.
    with png_path.open("rb") as fh:
        upload_resp = requests.post(
            f"{WP_BASE}/media",
            auth=a,
            files={"file": (png_path.name, fh, "image/png")},
            data={"title": png_path.stem},
            timeout=120,
        )
    if upload_resp.status_code not in (200, 201):
        raise RuntimeError(
            f"upload failed: HTTP {upload_resp.status_code} body={upload_resp.text[:500]}"
        )
    media = upload_resp.json()
    media_id = media["id"]

    update_body = {
        "alt_text": record["alt_text"],
        "title": png_path.stem,
        "caption": record["caption"],
    }
    # The making notes stay in the file beside the picture: a media description is public.
    if post_id is not None:
        update_body["post"] = post_id

    update_resp = requests.post(
        f"{WP_BASE}/media/{media_id}",
        auth=a,
        json=update_body,
        timeout=60,
    )
    if update_resp.status_code not in (200, 201):
        raise RuntimeError(
            f"media update failed: HTTP {update_resp.status_code} body={update_resp.text[:500]}"
        )

    # Verify the alt_text and description stuck (paranoia: WP sometimes filters)
    verify_resp = requests.get(
        f"{WP_BASE}/media/{media_id}",
        auth=a,
        params={"_fields": "id,alt_text,description,title,source_url"},
        timeout=30,
    )
    verify_resp.raise_for_status()
    final = verify_resp.json()
    if not (final.get("alt_text") or "").strip():
        raise RuntimeError(f"alt_text did not persist on media {media_id}")

    return final


def cleanup_orphans(
    slug: str,
    media_ids: list[int],
    post_id: int | None = None,
    post_type: str = "pages",
) -> None:
    """Delete only superseded hero uploads for one exact slug.

    Attached media is allowed only when it belongs to the supplied draft page,
    is not the current featured image, and is absent from the page body.
    """
    a = auth()
    expected_prefix = f"blog_hero_final_{slug}"
    for media_id in media_ids:
        response = requests.get(
            f"{WP_BASE}/media/{media_id}",
            auth=a,
            params={"context": "edit", "_fields": "id,post,slug,source_url"},
            timeout=30,
        )
        response.raise_for_status()
        media = response.json()
        parent = int(media.get("post") or 0)
        if parent:
            if post_id is None or parent != post_id:
                raise RuntimeError(f"refusing attached media cleanup target {media_id}")
            page_response = requests.get(
                f"{WP_BASE}/{post_type}/{post_id}",
                auth=a,
                params={"context": "edit", "_fields": "id,status,featured_media,content"},
                timeout=30,
            )
            page_response.raise_for_status()
            page = page_response.json()
            raw = (page.get("content") or {}).get("raw", "")
            source_url = media.get("source_url") or ""
            if page.get("status") != "draft" or int(page.get("featured_media") or 0) == media_id:
                raise RuntimeError(f"refusing active attached media cleanup target {media_id}")
            if str(media_id) in raw or source_url in raw:
                raise RuntimeError(f"refusing referenced attached media cleanup target {media_id}")
        if expected_prefix not in (media.get("slug") or ""):
            raise RuntimeError(f"refusing unexpected media cleanup target {media_id}")
        response = requests.delete(
            f"{WP_BASE}/media/{media_id}",
            auth=a,
            params={"force": "true"},
            timeout=60,
        )
        response.raise_for_status()
        if not response.json().get("deleted"):
            raise RuntimeError(f"WordPress did not confirm cleanup of media {media_id}")
        print(f"removed superseded hero media {media_id}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--png", help="Absolute path to the picture")
    ap.add_argument("--slug", help="Slug; defaults to derived from PNG filename")
    ap.add_argument("--post-id", type=int, help="WP post id to attach as parent")
    ap.add_argument(
        "--replace-media-id",
        type=int,
        help="Replace the current canonical hero of the supplied draft page",
    )
    ap.add_argument(
        "--post-type",
        choices=("posts", "pages"),
        default="posts",
        help="WordPress parent type used by the guarded replacement path",
    )
    ap.add_argument("--json", action="store_true", help="Print verified media JSON instead of just the media id")
    ap.add_argument("--cleanup-orphan-id", type=int, action="append")
    args = ap.parse_args()

    try:
        if args.cleanup_orphan_id:
            if not args.slug:
                raise ValueError("--cleanup-orphan-id requires --slug")
            cleanup_orphans(args.slug, args.cleanup_orphan_id, args.post_id, args.post_type)
            return 0
        if not args.png:
            raise ValueError("--png is required unless cleaning orphan uploads")
        media = upload(
            pathlib.Path(args.png),
            slug=args.slug,
            post_id=args.post_id,
            replace_media_id=args.replace_media_id,
            post_type=args.post_type,
        )
    except Exception as e:
        print(f"upload error: {e}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(media, separators=(",", ":")))
    else:
        print(media["id"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
