#!/usr/bin/env python3
"""
Batch Content Publisher - Cron-invoked auto-publisher for the content queue.

Reads _queue.json, finds slots that are due (status: approved, scheduled_at <= now + 10 min),
and publishes each to LinkedIn, X/Twitter, and owner-blog.

Usage:
    python3 run.py            # Standard cron run
    python3 run.py --dry-run  # Preview what would be published without posting
    python3 run.py --force    # Publish all approved slots regardless of schedule time
    python3 run.py --approve SLOT_ID --expect MARK  # After the owner's yes: record exactly what they said yes to. With --dry-run it only shows it and its mark

A slot goes out only with exactly the texts, picture, article, accounts and time the owner said yes to. After any later change it waits for a new yes.

Cron example:
    55 8 * * * /usr/bin/python3 __HARNESS_HOME__/x_System/Skills/personal/batch-content-publish/run.py >> /tmp/batch-content-publish.log 2>&1
"""

import argparse
import fcntl
import hashlib
import importlib.util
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


def when(text):
    """The moment a slot goes out, or None when it names no time or no time zone."""
    try:
        at = datetime.fromisoformat(str(text or "").replace("Z", "+00:00"))
    except ValueError:
        return None
    return at if at.tzinfo else None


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
        scheduled = when(scheduled_str)
        if not scheduled:
            log(f"WARN: Could not parse scheduled_at '{scheduled_str}' for slot {slot.get('slot_id')}. It needs a date, a time and a time zone")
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


class Held(Exception):
    """Stopped before anything was sent. `again`: a new yes may send it."""
    again = True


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
    result = subprocess.run(cmd, capture_output=True, text=True, cwd=str(VAULT_ROOT), timeout=900)      # a service that never answers ends here

    if result.returncode != 0:
        said = " ".join((result.stdout + " " + result.stderr).split())
        # the posting script says "Posting to" right before it sends, so one that stopped by itself without a word of that sent nothing
        if result.returncode > 0 and "Posting to" not in result.stdout:
            raise Held(f"not sent, because a check before it said no: {said[-600:]}")
        number = re.search(r"Submitted: (\S+)", result.stdout)
        raise RuntimeError(f"Blotato {platform} failed: {'post number ' + number[1] + '. ' if number else ''}{said[-600:]}")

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


def accounts() -> dict:
    """The accounts the posting script would use today."""
    spec = importlib.util.spec_from_file_location("blotato_post", BLOTATO_SCRIPT)
    post = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(post)
    return {p: f"{a.get('username') or a.get('fullname') or 'no name'}, account {a['id']}" for p in ("linkedin", "twitter") if p in post.ACCOUNTS for a in [post.ACCOUNTS[p]]}


def picture(url: str) -> str:
    """The picture itself, because another one can be put at the same address."""
    if not url:
        return ""
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=60) as r:
        data = r.read()
    if not data.startswith((b"\x89PNG", b"\xff\xd8\xff", b"GIF8")) and data[8:12] != b"WEBP":
        raise ValueError(f"{url} opens a page, not a picture. Use the direct address of the picture")
    return hashlib.sha256(data).hexdigest()


def content_of(slot: dict) -> dict:
    """Everything a slot would put in public, read the way publish_slot reads it. After a stopped run: only what is still missing."""
    known = accounts()
    what = {"time": slot.get("scheduled_at"), "accounts": {p: known[p] for p in to_send(slot)}}
    if "linkedin" in to_send(slot):
        what["linkedin"] = read_working_doc(slot["linkedin_working_doc"])["copy"]
    if "twitter" in to_send(slot):
        tweet = read_working_doc(slot["tweet_working_doc"])
        what["x"], what["x_image"] = tweet["copy"], slot.get("tweet_image_url") or tweet["image_url"]
        what["x_picture"] = picture(what["x_image"])
    if not slot.get("not_sent"):
        post = WEBSITES_ROOT / slot["al_post_file"]
        image = post.parents[3] / "public/images/posts" / f"{post.stem}.png" if len(post.parents) > 3 else None
        what["blog"], what["blog_post"] = slot["al_post_file"], hashlib.sha256(post.read_bytes()).hexdigest()
        what["blog_image"] = hashlib.sha256(image.read_bytes()).hexdigest() if image and image.is_file() else ""
    return what


def shown(what: dict) -> str:
    """What the owner says yes to."""
    parts = []
    if "linkedin" in what:
        parts.append(f"LinkedIn ({what['accounts']['linkedin']}):\n{what['linkedin']}")
    if "x" in what:
        parts.append(f"X ({what['accounts']['twitter']}):\n{what['x']}\nPicture: {what['x_image'] or 'none'}")
    parts.append(f"Blog post: {what['blog']}" if "blog" in what else "Only this goes out. The rest was handled before.")
    return "\n\n".join(parts)


def to_send(slot: dict) -> list:
    """Both accounts, or after a stopped run only those that surely did not get the post."""
    return slot.get("not_sent") or ["linkedin", "twitter"]


def fingerprint(what: dict) -> str:
    return hashlib.sha256(json.dumps(what, sort_keys=True).encode()).hexdigest()


def approve(q: dict, slot_id: str, dry_run: bool = False, expect: str = "") -> int:
    """Record the owner's yes to the finished texts of one slot. A dry run only shows them."""
    slot = next((s for s in q.get("queue", []) if s.get("slot_id") == slot_id), None)
    if slot is None or not (slot.get("status") in ("pending_review", "approved", "failed") or slot.get("status") == "partial_publish" and slot.get("not_sent")):
        print(f"{slot_id} is not a slot that can be approved")
        return 1
    if errors := validate_slot(slot):
        print(f"{slot_id} is not finished: {'; '.join(errors)}")
        return 1
    if not when(slot.get("scheduled_at")):
        print(f"{slot_id} has no time to go out, so it cannot be approved. Set scheduled_at first, with its time zone, like 2026-01-31T09:00:00-05:00")
        return 1
    try:
        what = content_of(slot)
    except Exception as e:
        print(f"{slot_id} could not be read, so it was not approved: {e}")
        return 1
    mark = fingerprint(what)
    print(f"{shown(what)}\nDue: {what['time']}. It goes out with the first run from {LOOKAHEAD_MINUTES} minutes before that. The job runs once a day, at 8:55 unless you changed that, so a later time waits for the next day\nMark: {mark}\n")
    if expect and expect != mark:
        print(f"{slot_id} was changed after it was shown, so nothing was approved. Show it again")
        return 1
    if dry_run:
        print("DRY RUN: nothing was approved.")
        return 0
    if not expect:
        print(f"Nothing was approved. After the owner's yes to exactly this: run.py --approve {slot_id} --expect {mark}")
        return 1
    # a run may have taken or sent it while this read the picture: that one is never opened again
    if not change_slot(slot_id, {"status": "approved", "approved_content": mark, "approved_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "notes": ""}, {k: slot.get(k) for k in ("status", "notes", "approved_content", "scheduled_at", "not_sent")}):
        print(f"{slot_id} was changed or sent meanwhile, so nothing was approved")
        return 1
    print(f"{slot_id} is approved with exactly these texts. After any change it waits for a new yes.")
    return 0


def validate_slot(slot: dict) -> list[str]:
    """Check that all required files/URLs exist for a slot. Returns list of errors."""
    errors = []

    if not str(slot.get("idea_id") or "").strip():
        errors.append("No idea_id in slot")

    li_doc = slot.get("linkedin_working_doc", "")
    if "linkedin" not in to_send(slot):
        pass
    elif li_doc:
        p = VAULT_ROOT / li_doc if not li_doc.startswith("/") else Path(li_doc)
        if not p.exists():
            errors.append(f"LinkedIn working doc missing: {li_doc}")
    else:
        errors.append("No linkedin_working_doc in slot")

    tweet_doc = slot.get("tweet_working_doc", "")
    if "twitter" not in to_send(slot):
        pass
    elif tweet_doc:
        p = VAULT_ROOT / tweet_doc if not tweet_doc.startswith("/") else Path(tweet_doc)
        if not p.exists():
            errors.append(f"Tweet working doc missing: {tweet_doc}")
    else:
        errors.append("No tweet_working_doc in slot")

    al_post = slot.get("al_post_file", "")
    if slot.get("not_sent"):
        pass      # the article is out already
    elif al_post:
        p = WEBSITES_ROOT / al_post
        if not p.exists():
            errors.append(f"AL post file missing: {al_post}")
    else:
        errors.append("No al_post_file in slot")

    return errors


UNSURE = ("It may be live already or still on its way, so it was not sent again. Check its status in the posting service. "
          "An account where you do not see it yet proves nothing: post it by hand only when the service says it failed")


def still_approved(slot: dict, what: dict, platform: str):
    """The last look, right before each post. The article takes minutes to go out, and a run that hung may wake up hours later."""
    why = ""
    try:
        if platform == "twitter" and picture(what["x_image"]) != what["x_picture"]:
            why = "the picture is not the one you said yes to"
        elif accounts()[platform] != what["accounts"][platform]:
            why = "the account is not the one you said yes to"
    except Exception as e:
        why = f"the last check before it failed ({e})"
    # last, because the picture can take a minute
    if not any(s.get("slot_id") == slot.get("slot_id") and s.get("status") == "publishing" and s.get("notes") == slot.get("notes") for s in load_queue().get("queue", [])):
        late = Held("not sent by this run, because it woke up after you were told to check it yourself. That advice stands")
        late.again = False
        raise late
    if why:
        raise Held(f"not sent, because {why}")


def publish_slot(slot: dict, what: dict, dry_run: bool = False) -> dict:
    """
    Publish a single queue slot to all 3 platforms, with the texts in `what`: they were read once and are the approved ones,
    so a draft that is saved while the blog goes out changes nothing here.
    Deploys owner-blog FIRST so a failed blog deploy never strands
    already-posted LinkedIn or X announcements (partial campaigns).
    Returns dict with published_urls and any partial_failure info.
    """
    slot_id = slot.get("slot_id", "unknown")
    idea_title = slot.get("idea_title", "untitled")
    log(f"\n--- Publishing slot: {slot_id} - '{idea_title}' ---")

    urls = {"linkedin": None, "twitter": None, "owner-blog": None}
    errors, not_sent = [], []
    again = slot.get("not_sent")      # the article is out already

    # owner-blog FIRST: abort social posts if canonical blog deploy fails.
    try:
        al_url = (slot.get("published_urls") or {}).get("owner-blog") if again else run_al_deploy(slot, dry_run=dry_run)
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
            return {"urls": urls, "errors": errors, "not_sent": again or []}

    # LinkedIn
    if "linkedin" in to_send(slot):
        try:
            # LinkedIn is configured for text-only posts. Never attach images referenced by older slots.
            if slot.get("linkedin_image_url"):
                log("  LinkedIn is text only: ignoring the image named in this slot.")
            if not dry_run:
                still_approved(slot, what, "linkedin")
            li_url = run_blotato("linkedin", what["linkedin"], dry_run=dry_run)
            urls["linkedin"] = li_url
            log(f"  LinkedIn: {li_url}")
        except Exception as e:
            log(f"  ERROR: LinkedIn publish failed: {e}")
            errors.append(f"LinkedIn: {e}" if isinstance(e, Held) else f"LinkedIn: {e}. {UNSURE}")
            if getattr(e, "again", False):
                not_sent.append("linkedin")

    # X/Twitter
    if "twitter" in to_send(slot):
        try:
            image_url = what["x_image"]
            if not dry_run:
                still_approved(slot, what, "twitter")
            tw_url = run_blotato("twitter", what["x"], media_url=image_url, dry_run=dry_run)
            urls["twitter"] = tw_url
            log(f"  Twitter: {tw_url}")
        except Exception as e:
            log(f"  ERROR: Twitter publish failed: {e}")
            errors.append(f"Twitter: {e}" if isinstance(e, Held) else f"Twitter: {e}. {UNSURE}")
            if getattr(e, "again", False):
                not_sent.append("twitter")

    return {"urls": urls, "errors": errors, "not_sent": not_sent}


def change_slot(slot_id: str, updates: dict, only_if: dict = None) -> bool:
    """Change one slot in the queue as it is on disk now. Another slot may have been approved while this one went out.
    With only_if, nothing changes unless the slot still says that. Returns whether it changed."""
    changed = False
    with open(str(QUEUE_FILE) + ".lock", "w") as gate:
        fcntl.flock(gate, fcntl.LOCK_EX)
        q = load_queue()
        for slot in q.get("queue", []):
            if slot.get("slot_id") == slot_id and all(slot.get(k) == v for k, v in (only_if or {}).items()):
                slot.update(updates)
                changed = True
        if changed:
            save_queue(q)
    return changed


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
    parser.add_argument("--approve", metavar="SLOT_ID", help="Record the owner's yes to the finished texts of one slot")
    parser.add_argument("--expect", default="", metavar="MARK", help="With --approve: the mark of what the owner was shown. Anything else is refused")
    args = parser.parse_args()

    now = datetime.now(timezone.utc)
    log(f"=== Batch Content Publisher started {'[DRY RUN]' if args.dry_run else ''} ===")
    log(f"Time: {now.strftime('%Y-%m-%dT%H:%M:%SZ')}")

    q = load_queue()
    if args.approve:
        return approve(q, args.approve, args.dry_run, args.expect)
    if not args.dry_run:      # a run that was cut off may have posted already: nobody but the owner can tell, so it is never sent again by itself
        for slot in q.get("queue", []):
            since = re.match(r"Going out since (\S+)$", str(slot.get("notes") or ""))
            if slot.get("status") == "publishing" and since and now - when(since.group(1)) > timedelta(hours=3):
                said = f"{slot.get('slot_id')} was cut off while it went out. It is not sent again by itself. {UNSURE}"
                if change_slot(slot.get("slot_id"), {"notes": said}, {"status": "publishing"}):
                    log(said)
                    send_discord(DISCORD_ERRORS, f"<@{ZP_USER_ID}> {said}")
    due_slots = find_due_slots(q, now, force=args.force)

    if not due_slots:
        log("No slots due for publishing. Exiting.")
        return 0

    log(f"Found {len(due_slots)} slot(s) to publish.")

    published_count = 0
    failed_count = 0

    for slot in due_slots:
        slot_id = slot.get("slot_id", "unknown")
        idea_title = slot.get("idea_title", "untitled")

        as_read = {k: slot.get(k) for k in ("status", "scheduled_at", "approved_content", "not_sent")}

        # Pre-publish validation
        validation_errors = validate_slot(slot)
        if validation_errors:
            log(f"VALIDATION FAILED for {slot_id}: {'; '.join(validation_errors)}")
            if args.dry_run:      # a preview changes nothing and tells nobody
                failed_count += 1
                continue
            if not args.dry_run and not change_slot(slot_id, {"status": "failed", "notes": f"Validation failed: {'; '.join(validation_errors)}"}, as_read):
                continue      # another run took it meanwhile
            send_discord(
                DISCORD_ERRORS,
                f"<@{ZP_USER_ID}> Batch publish FAILED for slot {slot_id} ('{idea_title}')\n"
                f"Validation errors:\n" + "\n".join(f"- {e}" for e in validation_errors)
            )
            failed_count += 1
            continue

        unread = ""
        try:
            what = content_of(slot)
        except Exception as e:      # what cannot be read cannot be compared, so it waits
            what, unread = {}, str(e)
        if slot.get("approved_content") != fingerprint(what):
            why = f"it could not be read ({unread})" if unread else "it is not exactly what you said yes to"
            said = f"{slot_id} ('{idea_title}') was not published: {why}. Read it, then approve again: run.py --approve {slot_id} --dry-run"
            log(said)
            failed_count += 1
            if not args.dry_run:
                if not change_slot(slot_id, {"status": "pending_review", "notes": f"Could not be read: {unread}" if unread else "Changed after approval, or never approved in its final form"}, as_read):
                    continue      # another run took it meanwhile
                send_discord(DISCORD_ERRORS, f"<@{ZP_USER_ID}> {said}")
            continue

        if args.dry_run:
            publish_slot(slot, what, dry_run=True)
            log(f"DRY RUN: {slot_id} validated and previewed. No state was changed.")
            continue

        # Taken once, before anything goes out: a second start finds it taken, and a slot that was skipped, moved or changed meanwhile stays here.
        claim = {"status": "publishing", "notes": f"Going out since {now.strftime('%Y-%m-%dT%H:%M:%SZ')}"}
        if not change_slot(slot_id, claim, as_read):
            log(f"{slot_id} was changed or taken since this run started, so it was left alone")
            continue
        slot.update(claim)
        result = publish_slot(slot, what, dry_run=False)
        before = slot.get("published_urls") or {} if slot.get("not_sent") else {}
        fresh = {k: v if str(v).startswith("http") else None for k, v in result["urls"].items()}      # words in place of a link confirm nothing
        urls = {k: v or before.get(k) for k, v in fresh.items()}
        errors = result["errors"]
        for p, name in (("linkedin", "LinkedIn"), ("twitter", "Twitter")):
            if not urls[p] and p not in result["not_sent"] and not any(e.startswith(name) for e in errors):
                errors.append(f"{name}: no link has come back for it. {UNSURE}")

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

        receipt_errors = record_publication_receipts(slot, {k: v for k, v in fresh.items() if v != before.get(k)}, published_at)
        errors.extend(receipt_errors)
        if receipt_errors:
            status = "partial_publish" if any(urls.values()) else "failed"

        offer = [f"Safe to send again: {' and '.join(result['not_sent'])}. Say yes again and only that goes out"] if result["not_sent"] else []
        saved = {"status": status, "published_at": published_at, "published_urls": urls, "not_sent": result["not_sent"], "notes": "; ".join(errors + offer)}
        # once the owner was told to check it, only a complete result replaces that advice
        if change_slot(slot_id, saved, None if status == "published" else claim):
            errors += offer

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
    return 1 if failed_count else 0


if __name__ == "__main__":
    sys.exit(main())
