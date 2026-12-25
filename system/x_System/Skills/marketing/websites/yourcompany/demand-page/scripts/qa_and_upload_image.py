#!/usr/bin/env python3
"""Check a page picture against its record, then upload it.

The rule is in yourcompany/scripts/image_truth.py: a picture never passes for
something it is not. A missing or failing record stops the upload.

Usage:
    qa_and_upload_image.py \\
        --image-path /tmp/dp_xxx.png \\
        --qa-json /tmp/dp_xxx.png.qa.json \\
        --target-filename best-ai-coding-agents-cursor.png

Exit:
    0 = uploaded, prints attachment_id + source_url JSON
    1 = record missing or failing, or a body check failed
    2 = WP upload failed
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys
from io import BytesIO
from pathlib import Path
import requests
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import image_truth

# company.example fronts WordPress with an nginx reverse proxy whose client_max_body_size
# caps upload bodies at ~2 MB. gpt-image-2 renders inline slots at 2048x1152
# photographic PNG that routinely land 2-4 MB and get rejected with a 413 "Request
# Entity Too Large" at the proxy before WordPress ever sees them; one 413 fails the
# whole Phase 2 and leaves the demand page in DRAFT. Live-accepted inline PNGs have
# measured up to 1,717,320 bytes, so 1.6 MB is a safe target that stays under the
# observed cap. We downscale oversized PNGs BEFORE the QA sha + quality gate so the
# gated, hashed, and uploaded bytes are all identical, and we shrink-and-retry on a
# real 413 to self-calibrate against the true cap without hardcoding a guess.
UPLOAD_SOFT_LIMIT = 1_600_000  # target max upload bytes (below the observed ~1.72 MB accepted)
MIN_SAFE_WIDTH = 900  # hard width floor; the quality gate floor is 800px, so 900 stays safely above


SECRET_SCRIPT = Path("__HARNESS_HOME__/x_System/Scripts/get-secret.sh")


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()



def get_secret(name: str) -> str:
    env = dict(os.environ)
    env["THE_SYSTEM_SECRET_DISABLE_FILE_FALLBACK"] = "1"
    try:
        result = subprocess.run(
            [str(SECRET_SCRIPT), name],
            check=True,
            capture_output=True,
            text=True,
            env=env,
        )
    except subprocess.CalledProcessError as exc:
        raise SystemExit(
            f"Failed to read Keychain secret {name}: {exc.stderr.strip() or exc}"
        ) from exc
    secret = result.stdout.strip()
    if not secret:
        raise SystemExit(f"Keychain secret {name} was empty")
    return secret


def shrink_png_to_target(
    image_path: Path,
    target_bytes: int = UPLOAD_SOFT_LIMIT,
    min_width: int = MIN_SAFE_WIDTH,
) -> bool:
    """Downscale an oversized PNG in place until it is <= target_bytes.

    Only touches the file when it already exceeds target_bytes. Iteratively
    LANCZOS-downscales from the native width toward min_width (never below),
    re-encoding PNG with optimize=True, until the on-disk bytes fit under
    target_bytes or the width floor is reached. Returns True if the file was
    rewritten (bytes changed, so the caller must re-hash), False if untouched.

    Downscaling preserves the image's visual content (the person, the anchor,
    the absence of a logo) that the QA criteria describe, so re-hashing the
    smaller file keeps the QA paperwork honest against the shipped pixels.
    """
    if image_path.stat().st_size <= target_bytes:
        return False

    img = Image.open(image_path)
    # Flatten to a mode Pillow can re-encode to PNG cleanly.
    if img.mode not in ("RGB", "RGBA", "L"):
        img = img.convert("RGB")
    width, height = img.size

    while True:
        buf = BytesIO()
        img.save(buf, format="PNG", optimize=True)
        if buf.getbuffer().nbytes <= target_bytes or width <= min_width:
            # Either we hit the byte target, or we are at the width floor and
            # cannot shrink further without breaking the quality gate; write the
            # best-effort result and let any 413 retry step down again.
            image_path.write_bytes(buf.getvalue())
            return True
        new_width = max(min_width, int(width * 0.9))
        new_height = max(1, round(height * new_width / width))
        img = img.resize((new_width, new_height), Image.Resampling.LANCZOS)
        width, height = new_width, new_height


def upload(
    image_path: Path, target_filename: str, wp_username: str, app_password: str
) -> tuple[dict, bytes]:
    """POST the PNG to WP media, shrinking-and-retrying on a proxy 413.

    Returns (media_json, uploaded_bytes). The caller records a receipt sha over
    uploaded_bytes so the receipt always reflects what actually shipped, even
    when a 413 forced a further downscale after the QA/quality gate ran.
    """
    img_data = image_path.read_bytes()
    # Progressively smaller byte targets self-calibrate against the real proxy
    # cap if the first POST 413s. Each retry shrinks the PNG further but never
    # below MIN_SAFE_WIDTH, so the visual-quality floor (width >= 800) holds.
    retry_targets = [1_200_000, 900_000, 600_000]
    attempt = 0
    while True:
        resp = requests.post(
            "https://company.example/wp-json/wp/v2/media",
            auth=(wp_username, app_password),
            headers={
                "Content-Disposition": f'attachment; filename="{target_filename}"',
                "Content-Type": "image/png",
            },
            data=img_data,
            timeout=120,
        )
        if resp.ok:
            return resp.json(), img_data
        if resp.status_code == 413 and attempt < len(retry_targets):
            resized = False
            while attempt < len(retry_targets) and not resized:
                target = retry_targets[attempt]
                attempt += 1
                resized = shrink_png_to_target(image_path, target_bytes=target)
            if not resized:
                raise SystemExit(
                    "WP upload failed: 413 after exhausting the permitted "
                    f"compression targets at the {MIN_SAFE_WIDTH}px width floor."
                )
            img_data = image_path.read_bytes()
            continue
        raise SystemExit(f"WP upload failed: {resp.status_code} {resp.text[:300]}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--image-path", required=True)
    parser.add_argument("--qa-json", required=True)
    parser.add_argument("--target-filename", required=True)
    parser.add_argument("--alt-text")
    parser.add_argument("--post-id", type=int)
    parser.add_argument("--media-title")
    args = parser.parse_args()

    image_path = Path(args.image_path).resolve()
    qa_path = Path(args.qa_json).resolve()

    if not image_path.exists():
        print(f"ERROR: image not found: {image_path}", file=sys.stderr)
        return 1
    if not qa_path.exists():
        print(
            f"ERROR: QA JSON not found at {qa_path}. "
            "Every picture needs a record. Start one with: image_truth.py template <kind>",
            file=sys.stderr,
        )
        return 1

    try:
        qa = json.loads(qa_path.read_text())
    except json.JSONDecodeError as exc:
        print(f"ERROR: QA JSON is not valid JSON: {exc}", file=sys.stderr)
        return 1

    # Downscale oversized PNGs BEFORE the QA sha check and the visual-quality
    # gate, so the hashed, gated, and uploaded bytes are all the same file.
    # Guard it behind the original tamper check: only resize (and re-hash) when
    # the QA paperwork already matches the current pixels. If the QA sha is
    # genuinely stale, we leave the file untouched and let the check report the
    # canonical mismatch error instead of masking it.
    if qa.get("image_sha256") == sha256_file(image_path):
        if shrink_png_to_target(image_path):
            qa["image_sha256"] = sha256_file(image_path)

    if args.alt_text:
        qa["alt_text"] = args.alt_text  # checked below like the rest of the record
    errors = image_truth.check_record(qa, image_path)
    if errors:
        print("This picture may not be published:", file=sys.stderr)
        for e in errors:
            print(f"  - {e}", file=sys.stderr)
        return 1

    # Generated people often gain a spare hand or arm. A separate vision judge
    # looks for that in illustrations. No verdict means no upload.
    if qa["kind"] == "illustration":
        body_script = Path(__file__).resolve().parents[2] / "scripts" / "human_body_integrity_qa.py"
        try:
            bproc = subprocess.run(
                [sys.executable, str(body_script), "--image", str(image_path), "--json"],
                capture_output=True, text=True, timeout=420,
            )
        except Exception as e:
            print(f"ERROR: the body check could not run: {e!r}. Not uploading.", file=sys.stderr)
            return 1
        if bproc.returncode != 0:
            print("The body check failed or could not run. Not uploading.", file=sys.stderr)
            print((bproc.stdout or "") + (bproc.stderr or ""), file=sys.stderr)
            return 1

    wp_username = get_secret("yourco-wp-username")
    app_password = get_secret("yourco-wp-app-password")

    result, uploaded_bytes = upload(
        image_path, args.target_filename, wp_username, app_password
    )
    metadata = {"alt_text": args.alt_text or qa["alt_text"], "caption": qa["caption"]}
    if args.post_id:
        metadata["post"] = args.post_id
    if args.media_title:
        metadata["title"] = args.media_title
    update = requests.post(
        f"https://company.example/wp-json/wp/v2/media/{result['id']}",
        auth=(wp_username, app_password), json=metadata, timeout=60,
    )
    if not update.ok:
        print(
            f"WP media metadata update failed: {update.status_code} {update.text[:300]}",
            file=sys.stderr,
        )
        return 2
    result = update.json()
    # Hash the bytes that actually shipped (post pre-gate resize and any 413
    # shrink-and-retry) so the receipt sha never drifts from the uploaded image.
    receipt = {
        "attachment_id": result["id"],
        "source_url": result["source_url"],
        "image_sha256": hashlib.sha256(uploaded_bytes).hexdigest(),
        "record": qa,
        "qa_json_path": str(qa_path),
        "image_path": str(image_path),
    }
    receipt_path = image_path.with_suffix(".upload-receipt.json")
    receipt_path.write_text(json.dumps(receipt, indent=2))
    print(json.dumps(receipt, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
