#!/usr/bin/env python3
"""
Batch Content Publisher - Cron-invoked auto-publisher for the content queue.

Reads _queue.json, finds slots that are due (status: approved, scheduled_at <= now + 10 min),
and publishes each to LinkedIn, X/Twitter, and owner-blog.

Usage:
    python3 run.py            # Standard cron run
    python3 run.py --dry-run  # Preview what would be published without posting
    python3 run.py --force    # Publish all approved slots regardless of schedule time

Cron example:
    55 8 * * * /usr/bin/python3 __HARNESS_HOME__/x_System/Skills/personal/batch-content-publish/run.py >> /tmp/batch-content-publish.log 2>&1
"""

import argparse
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone, timedelta
from pathlib import Path

# ─── Paths ─────────────────────────────────────────────────────────────────────
VAULT_ROOT = Path("__HARNESS_HOME__")
WEBSITES_ROOT = Path("__HOME__/Websites")
QUEUE_FILE = VAULT_ROOT / "x_System/Skills/personal/daily-content-written/_queue.json"
LOG_FILE = Path("/tmp/batch-content-publish.log")
BLOTATO_SCRIPT = VAULT_ROOT / "x_System/Skills/utilities/api/blotato-api/scripts/post.py"
DISCORD_SCRIPT = VAULT_ROOT / "x_System/Scripts/notify.py"
PUBLICATION_RECORDER = VAULT_ROOT / "x_System/Skills/content/scripts/record_publication.py"
AL_REPO = WEBSITES_ROOT / "owner-blog"

# ─── Discord channel IDs ────────────────────────────────────────────────────────
DISCORD_REVIEW_CHANNEL = "100000000003287721"
DISCORD_CONTENT = "100000000001057723"
DISCORD_ERRORS = "100000000007366903"
ZP_USER_ID = "000000000000000000"  # Owner mention

# ─── Timing ────────────────────────────────────────────────────────────────────
LOOKAHEAD_MINUTES = 10  # Publish slots scheduled within this window


def log(msg: str):
    """Write to stdout (captured by cron >> log file) with timestamp."""
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    line = f"[{ts}] {msg}"
    print(line, flush=True)


def load_queue() -> dict:
    """Load and return the queue JSON."""
    if not QUEUE_FILE.exists():
        log(f"ERROR: Queue file not found at {QUEUE_FILE}")
        sys.exit(1)
    with open(QUEUE_FILE) as f:
        return json.load(f)


def save_queue(q: dict):
    """Write queue back to disk atomically."""
    tmp = str(QUEUE_FILE) + ".tmp"
    with open(tmp, "w") as f:
        json.dump(q, f, indent=2)
    os.replace(tmp, str(QUEUE_FILE))


def find_due_slots(q: dict, now: datetime, force: bool = False) -> list[dict]:
    """Return slots that should be published now."""
    cutoff = now + timedelta(minutes=LOOKAHEAD_MINUTES)
    due = []
    for slot in q.get("queue", []):
        if slot.get("status") != "approved":
            continue
        if force:
            due.append(slot)
            continue
        scheduled_str = slot.get("scheduled_at", "")
        if not scheduled_str:
            continue
        try:
            scheduled = datetime.fromisoformat(scheduled_str.replace("Z", "+00:00"))
        except ValueError:
            log(f"WARN: Could not parse scheduled_at '{scheduled_str}' for slot {slot.get('slot_id')}")
            continue
        if scheduled <= cutoff:
            due.append(slot)
    return due


def read_working_doc(path: str) -> dict:
    """
    Read a vault working doc and extract post copy.
    Returns dict with keys: 'copy', 'image_url', 'title'
    Expects markdown frontmatter + body.
    """
    full_path = VAULT_ROOT / path if not path.startswith("/") else Path(path)
    if not full_path.exists():
        raise FileNotFoundError(f"Working doc not found: {full_path}")
    content = full_path.read_text()

    # Extract title from frontmatter
    title = ""
    title_match = re.search(r"^title:\s*['\"]?(.+?)['\"]?\s*$", content, re.MULTILINE)
    if title_match:
        title = title_match.group(1).strip()

    # Extract image URL from frontmatter
    image_url = ""
    image_match = re.search(r"^image[_-]?url:\s*(.+?)\s*$", content, re.MULTILINE | re.IGNORECASE)
    if image_match:
        image_url = image_match.group(1).strip().strip('"\'')

    # Extract post copy: everything after the frontmatter separator (---)
    # The body is everything after the second --- block
    parts = re.split(r"^---\s*$", content, flags=re.MULTILINE)
    if len(parts) >= 3:
        body = parts[2].strip()
    elif len(parts) == 2:
        body = parts[1].strip()
    else:
        body = content.strip()

    # Remove any markdown headers that are metadata, not post copy
    # Convention: the actual post copy starts after any ## heading that says "Post Copy" or similar
    copy_match = re.search(r"(?:## Post Copy|## LinkedIn Copy|## Copy)\s*\n([\s\S]+?)(?=\n## |\Z)", body)
    if copy_match:
        body = copy_match.group(1).strip()

    return {"copy": body, "image_url": image_url, "title": title}


def run_blotato(platform: str, text: str, media_url: str = "", dry_run: bool = False) -> str:
    """
    Run Blotato post script and return the public URL of the post.
    Raises on failure.
    """
    cmd = [sys.executable, str(BLOTATO_SCRIPT), "--platform", platform, "--text", text]
    if media_url:
        cmd += ["--media", media_url]
    if dry_run:
        cmd += ["--dry-run"]

    log(f"  Posting to {platform} {'(dry run)' if dry_run else ''}...")
    result = subprocess.run(cmd, capture_output=True, text=True, cwd=str(VAULT_ROOT))

    if result.returncode != 0:
        raise RuntimeError(f"Blotato {platform} failed: {result.stderr.strip() or result.stdout.strip()}")

    output = result.stdout.strip()
    log(f"  {platform} output: {output[:200]}")

    # Try to extract URL from output
    url_match = re.search(r"https?://\S+", output)
    return url_match.group(0) if url_match else output


def run_al_deploy(slot: dict, dry_run: bool = False) -> str:
    """Deploy owner-blog post via scripts/deploy-post.sh. Returns the live URL."""
    al_post_file = slot.get("al_post_file", "")
    if not al_post_file:
        raise ValueError("No al_post_file in queue slot")

    slug = Path(al_post_file).stem
    live_url = f"https://blog.example/posts/{slug}/"

    if dry_run:
        log(f"  [dry-run] Would deploy AL post via scripts/deploy-post.sh: {slug} ({al_post_file})")
        return live_url

    log(f"  Deploying owner-blog post: {al_post_file}")
    post_path = WEBSITES_ROOT / al_post_file
    if not post_path.exists():
        raise FileNotFoundError(f"AL post file not found: {post_path}")

    deploy_script = AL_REPO / "scripts/deploy-post.sh"
    if not deploy_script.exists():
        raise FileNotFoundError(f"AL deploy script not found: {deploy_script}")

    # Isolated Cloudflare Pages deploy.
    # deploy-post.sh builds with stealth-draft isolation, deploys to CF Pages,
    # verifies HTTP 200 live + 0 em dashes, and commits the target slug assets.
    r = subprocess.run(
        ["/bin/bash", str(deploy_script), slug],
        capture_output=True, text=True, cwd=str(AL_REPO)
    )
    if r.returncode != 0:
        raise RuntimeError(f"deploy-post.sh failed: {(r.stderr or r.stdout).strip()}")

    r_push = subprocess.run(
        ["git", "push", "origin", "main"],
        capture_output=True, text=True, cwd=str(AL_REPO)
    )
    if r_push.returncode != 0:
        raise RuntimeError(f"git push failed after AL deploy: {(r_push.stderr or r_push.stdout).strip()}")

    log(f"  AL deployed and verified live: {live_url}")
    return live_url


def send_discord(channel_id: str, message: str, mention_owner: bool = False):
    """Post a message to Discord via send_message.py."""
    cmd = [
        sys.executable, str(DISCORD_SCRIPT),
        "--channel-id", channel_id,
        "--message", message,
    ]
    if mention_owner:
        cmd += ["--mention-owner"]
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=str(VAULT_ROOT))
    if r.returncode != 0:
        log(f"WARN: Discord send failed: {r.stderr.strip()}")


def validate_slot(slot: dict) -> list[str]:
    """Check that all required files/URLs exist for a slot. Returns list of errors."""
    errors = []

    if not str(slot.get("idea_id", "")).strip():
        errors.append("No idea_id in slot")

    li_doc = slot.get("linkedin_working_doc", "")
    if li_doc:
        p = VAULT_ROOT / li_doc if not li_doc.startswith("/") else Path(li_doc)
        if not p.exists():
            errors.append(f"LinkedIn working doc missing: {li_doc}")
    else:
        errors.append("No linkedin_working_doc in slot")

    tweet_doc = slot.get("tweet_working_doc", "")
    if tweet_doc:
        p = VAULT_ROOT / tweet_doc if not tweet_doc.startswith("/") else Path(tweet_doc)
        if not p.exists():
            errors.append(f"Tweet working doc missing: {tweet_doc}")
    else:
        errors.append("No tweet_working_doc in slot")

    al_post = slot.get("al_post_file", "")
    if al_post:
        p = WEBSITES_ROOT / al_post
        if not p.exists():
            errors.append(f"AL post file missing: {al_post}")
    else:
        errors.append("No al_post_file in slot")

    return errors


def publish_slot(slot: dict, dry_run: bool = False) -> dict:
    """
    Publish a single queue slot to all 3 platforms.
    Deploys owner-blog FIRST so a failed blog deploy never strands
    already-posted LinkedIn or X announcements (partial campaigns).
    Returns dict with published_urls and any partial_failure info.
    """
    slot_id = slot.get("slot_id", "unknown")
    idea_title = slot.get("idea_title", "untitled")
    log(f"\n--- Publishing slot: {slot_id} - '{idea_title}' ---")

    urls = {"linkedin": None, "twitter": None, "owner-blog": None}
    errors = []

    # owner-blog FIRST: abort social posts if canonical blog deploy fails.
    try:
        al_url = run_al_deploy(slot, dry_run=dry_run)
        urls["owner-blog"] = al_url
        log(f"  owner-blog: {al_url}")
    except Exception as e:
        log(f"  ERROR: AL deploy failed: {e}")
        try:
            time.sleep(30)
            al_url = run_al_deploy(slot, dry_run=dry_run)
            urls["owner-blog"] = al_url
            log(f"  owner-blog (retry): {al_url}")
        except Exception as e2:
            errors.append(f"owner-blog: {e2}")
            log("  Aborting LinkedIn and X posts because owner-blog deploy failed.")
            return {"urls": urls, "errors": errors}

    # LinkedIn
    try:
        li_doc = read_working_doc(slot["linkedin_working_doc"])
        # LinkedIn is configured for text-only posts. Never attach images referenced by older slots.
        if slot.get("linkedin_image_url") or li_doc["image_url"]:
            log("  LinkedIn is text only: ignoring the image named in this slot.")
        li_url = run_blotato("linkedin", li_doc["copy"], dry_run=dry_run)
        urls["linkedin"] = li_url
        log(f"  LinkedIn: {li_url}")
    except Exception as e:
        log(f"  ERROR: LinkedIn publish failed: {e}")
        # Retry once
        try:
            time.sleep(60)
            li_url = run_blotato("linkedin", li_doc["copy"], dry_run=dry_run)
            urls["linkedin"] = li_url
            log(f"  LinkedIn (retry): {li_url}")
        except Exception as e2:
            errors.append(f"LinkedIn: {e2}")

    # X/Twitter
    try:
        tw_doc = read_working_doc(slot["tweet_working_doc"])
        image_url = slot.get("tweet_image_url") or tw_doc["image_url"]
        tw_url = run_blotato("twitter", tw_doc["copy"], media_url=image_url, dry_run=dry_run)
        urls["twitter"] = tw_url
        log(f"  Twitter: {tw_url}")
    except Exception as e:
        log(f"  ERROR: Twitter publish failed: {e}")
        try:
            time.sleep(60)
            tw_url = run_blotato("twitter", tw_doc["copy"], media_url=image_url, dry_run=dry_run)
            urls["twitter"] = tw_url
            log(f"  Twitter (retry): {tw_url}")
        except Exception as e2:
            errors.append(f"Twitter: {e2}")

    return {"urls": urls, "errors": errors}


def update_slot_in_queue(q: dict, slot_id: str, updates: dict):
    """Update a slot in the queue dict in-place."""
    for slot in q.get("queue", []):
        if slot.get("slot_id") == slot_id:
            slot.update(updates)
            break


def record_publication_receipts(slot: dict, urls: dict, published_at: str) -> list[str]:
    """Write verified destination receipts into the canonical content ledger."""
    idea_id = slot.get("idea_id", "").strip()
    if not idea_id:
        return ["canonical ledger: queue slot has no idea_id"]
    errors = []
    mapping = {"linkedin": "linkedin", "twitter": "x", "owner-blog": "owner-blog"}
    for key, platform in mapping.items():
        url = urls.get(key)
        if not url:
            continue
        cmd = [sys.executable, str(PUBLICATION_RECORDER), "--idea-id", idea_id,
               "--platform", platform, "--url", url, "--published-at", published_at,
               "--publisher", "batch-content-publish"]
        if slot.get("experiment_id"):
            cmd += ["--experiment-id", slot["experiment_id"]]
        proc = subprocess.run(cmd, cwd=str(VAULT_ROOT), capture_output=True, text=True)
        if proc.returncode:
            errors.append(f"canonical ledger {platform}: {(proc.stderr or proc.stdout).strip()[:300]}")
    return errors


def main():
    parser = argparse.ArgumentParser(description="Batch content auto-publisher")
    parser.add_argument("--dry-run", action="store_true", help="Preview without posting")
    parser.add_argument("--force", action="store_true", help="Publish all approved slots")
    args = parser.parse_args()

    now = datetime.now(timezone.utc)
    log(f"=== Batch Content Publisher started {'[DRY RUN]' if args.dry_run else ''} ===")
    log(f"Time: {now.strftime('%Y-%m-%dT%H:%M:%SZ')}")

    q = load_queue()
    due_slots = find_due_slots(q, now, force=args.force)

    if not due_slots:
        log("No slots due for publishing. Exiting.")
        return

    log(f"Found {len(due_slots)} slot(s) to publish.")

    published_count = 0
    failed_count = 0

    for slot in due_slots:
        slot_id = slot.get("slot_id", "unknown")
        idea_title = slot.get("idea_title", "untitled")

        # Pre-publish validation
        validation_errors = validate_slot(slot)
        if validation_errors:
            log(f"VALIDATION FAILED for {slot_id}: {'; '.join(validation_errors)}")
            if args.dry_run:      # a preview changes nothing and tells nobody
                failed_count += 1
                continue
            update_slot_in_queue(q, slot_id, {
                "status": "failed",
                "notes": f"Validation failed: {'; '.join(validation_errors)}"
            })
            save_queue(q)
            send_discord(
                DISCORD_ERRORS,
                f"<@{ZP_USER_ID}> Batch publish FAILED for slot {slot_id} ('{idea_title}')\n"
                f"Validation errors:\n" + "\n".join(f"- {e}" for e in validation_errors)
            )
            failed_count += 1
            continue

        if args.dry_run:
            publish_slot(slot, dry_run=True)
            log(f"DRY RUN: {slot_id} validated and previewed. No state was changed.")
            continue

        result = publish_slot(slot, dry_run=False)
        urls = result["urls"]
        errors = result["errors"]

        if not errors:
            # Full success
            status = "published"
            log(f"SUCCESS: {slot_id} published to all 3 platforms.")
        elif urls["linkedin"] or urls["twitter"] or urls["owner-blog"]:
            # Partial success
            status = "partial_publish"
            log(f"PARTIAL: {slot_id} published with errors: {errors}")
        else:
            # Complete failure
            status = "failed"
            log(f"FAILED: {slot_id} - {errors}")

        published_at = now.strftime("%Y-%m-%dT%H:%M:%SZ")

        receipt_errors = record_publication_receipts(slot, urls, published_at)
        errors.extend(receipt_errors)
        if receipt_errors:
            status = "partial_publish" if any(urls.values()) else "failed"

        update_slot_in_queue(q, slot_id, {
            "status": status,
            "published_at": published_at,
            "published_urls": urls,
            "notes": "; ".join(errors) if errors else "",
        })
        save_queue(q)

        if status == "published":
            published_count += 1
            # Review channel notification
            send_discord(
                    DISCORD_REVIEW_CHANNEL,
                    f"Published today's post: \"{idea_title}\"\n"
                    f"LinkedIn: {urls['linkedin'] or 'n/a'}\n"
                    f"X: {urls['twitter'] or 'n/a'}\n"
                    f"owner-blog: {urls['owner-blog'] or 'n/a'}",
                    mention_owner=True
            )
            # Content channel notification
            send_discord(
                    DISCORD_CONTENT,
                    f"PUBLISHED: \"{idea_title}\" - {now.strftime('%Y-%m-%d')}\n"
                    f"LinkedIn: {urls['linkedin'] or 'n/a'}\n"
                    f"X: {urls['twitter'] or 'n/a'}\n"
                    f"owner-blog: {urls['owner-blog'] or 'n/a'}"
            )
        elif status in ("failed", "partial_publish"):
            failed_count += 1
            send_discord(
                DISCORD_ERRORS,
                f"<@{ZP_USER_ID}> Publish {status} for slot {slot_id} ('{idea_title}')\n"
                f"Errors: {'; '.join(errors)}\n"
                f"Partial URLs: LinkedIn={urls['linkedin']}, X={urls['twitter']}, AL={urls['owner-blog']}"
            )

    # Summary
    log(f"\n=== Batch publish complete: {published_count} published, {failed_count} failed ===")


if __name__ == "__main__":
    main()
