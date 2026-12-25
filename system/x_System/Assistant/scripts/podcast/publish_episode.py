#!/usr/bin/env python3
"""
publish_episode.py - DETERMINISTIC, self-healing publisher for Owner's Personal Podcast.

This is the mechanical publish pipeline, decoupled from the fragile creative LLM step.
Given a curated brief and a cover already exist for a week (which the weekly cron's LLM
produces), THIS script takes it the rest of the way with NO LLM in the loop:

    curated brief -> NotebookLM audio -> transcode -> feed.xml (append-only)
                  -> wrangler deploy -> verify live -> post link to Discord

The weekly cron's LLM worker can generate the curated brief and cover,
then exit while NotebookLM audio is still
pending. No mp3, no feed item, no deploy, episode silently never published. The creative
step needs an LLM (it reads the vault and does research), but the mechanical publish step
does NOT. Making it a deterministic script means it can be:
  - blocked-on synchronously (never fire-and-forget),
  - retried with backoff on every failure mode,
  - resumed idempotently (safe to re-run; skips work already done),
  - driven by the self-heal monitor with NO LLM when a run is detected missing.

Idempotent + resumable: safe to run repeatedly. If the mp3 already exists it skips
generation; if the feed already has the item it skips insertion; deploy + verify always run.

PRIVACY. This uploads your weekly brief to Google NotebookLM and puts the audio on a website. The
feed has no sign-in of its own: anyone who has the link can listen. It refuses to run until you set
PODCAST_PUBLISH_APPROVED=yes, which says you accept both. Put a sign-in in front of the feed first
if the brief holds anything about customers, deals, staff or money.

Exit codes: 0 = published and verified live. Non-zero = failed after exhausting retries
(and, with --alert-on-fail, a Discord alert was posted so a human knows).

Usage:
  publish_episode.py --slug 2026-08-01-to-08-07 [--title "..."] [--subtitle "..."]
                     [--notebook <id>] [--pubdate "Fri, 07 Aug 2026 20:00:00 -0400"]
                     [--no-post] [--alert-on-fail] [--audio-timeout 2400]
"""
import argparse
import datetime as dt
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from xml.sax.saxutils import escape
import urllib.request
import urllib.error

VAULT = "__HARNESS_HOME__"
SITE = "__HOME__/Websites/owner-pages"
PUBDIR = f"{SITE}/public/private-podcast"
ATTACH = f"{VAULT}/x_System/Attachments"
FEED_FILE = f"{PUBDIR}/feed.xml"
FEED_URL = "https://pages.example/your-page/feed.xml"
BASE = "https://pages.example/your-page"
PODCAST_THREAD = "100000000004518012"
ERRORS_CHANNEL = "100000000007366903"
SEND = f"{VAULT}/x_System/Scripts/notify.py"
GET_SECRET = f"{VAULT}/x_System/Scripts/get-secret.sh"
CF_ACCOUNT_ID = "YOUR_CLOUDFLARE_ACCOUNT_ID"
NLM = "/opt/homebrew/bin/notebooklm"
UA = "owner-podcast-publisher/1.0"

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def log(msg):
    ts = dt.datetime.now().strftime("%H:%M:%S")
    print(f"[{ts}] {msg}", flush=True)


def run(cmd, timeout=None, env=None, check=False, cwd=None):
    """Run a command, return (rc, stdout, stderr)."""
    log("$ " + (cmd if isinstance(cmd, str) else " ".join(cmd)))
    p = subprocess.run(
        cmd, shell=isinstance(cmd, str), capture_output=True, text=True,
        timeout=timeout, env=env, cwd=cwd,
    )
    if check and p.returncode != 0:
        raise RuntimeError(f"cmd failed rc={p.returncode}: {p.stderr[-500:]}")
    return p.returncode, p.stdout, p.stderr


def discord(channel, message):
    try:
        subprocess.run(["python3", SEND, "--channel-id", channel, "--message", message],
                       capture_output=True, text=True, timeout=60)
    except Exception as e:
        log(f"discord send failed: {e}")


def http_status(url, timeout=45):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, b""
    except Exception as e:
        return 0, str(e).encode()


# ---------- derivations -------------------------------------------------------

def human_range(slug):
    """2026-08-01-to-08-07 -> ('Aug 1 to Aug 7, 2026', end-date)."""
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})-to-(\d{2})-(\d{2})", slug)
    if not m:
        return slug, None
    y, m1, d1, m2, d2 = (int(x) for x in m.groups())
    start = dt.date(y, m1, d1)
    end = dt.date(y, m2, d2)
    hr = f"{MONTHS[m1-1]} {d1} to {MONTHS[m2-1]} {d2}, {y}"
    return hr, end


def default_pubdate(end_date):
    if end_date is None:
        end_date = dt.date.today()
    # 8pm local time (-0400 during local time). We keep -0400 as the feed's canonical offset.
    d = dt.datetime(end_date.year, end_date.month, end_date.day, 20, 0, 0)
    wd = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"][d.weekday()]
    return f"{wd}, {d.day:02d} {MONTHS[d.month-1]} {d.year} 20:00:00 -0400"


def ffprobe_duration(path):
    rc, out, _ = run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                      "-of", "default=noprint_wrappers=1:nokey=1", path])
    try:
        secs = int(float(out.strip()))
    except Exception:
        return "0:00"
    h, rem = divmod(secs, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


# ---------- audio -------------------------------------------------------------

def ensure_audio(slug, notebook, audio_timeout, attempts=3):
    """Produce PUBDIR/episode-<slug>.mp3. Idempotent: skips if it already exists."""
    target = f"{PUBDIR}/episode-{slug}.mp3"
    if os.path.exists(target) and os.path.getsize(target) > 500_000:
        log(f"audio already present ({os.path.getsize(target)} bytes); skipping generation")
        return target

    brief = f"{ATTACH}/weekly-podcast-{slug}-curated.md"
    if os.path.islink(brief):
        raise RuntimeError(f"{brief} is a link to another file; only a real brief is uploaded")
    if not os.path.exists(brief):
        raise RuntimeError(
            f"NO CURATED BRIEF at {brief}. This is the creative/LLM step, which this "
            f"deterministic publisher cannot do. Escalate to the weekly-cron LLM path.")

    last_err = None
    for attempt in range(1, attempts + 1):
        work = None
        try:
            nb = notebook
            if not nb:
                rc, out, err = run([NLM, "--quiet", "create",
                                    f"Personal Podcast: {slug}", "--json"], timeout=120)
                m = re.search(r'"id":\s*"([0-9a-f-]{36})"', out)
                if not m:
                    raise RuntimeError(f"notebook create failed: {out} {err}")
                nb = m.group(1)
                log(f"created notebook {nb}")
                rc, out, err = run([NLM, "--quiet", "source", "add", brief,
                                    "--notebook", nb, "--json"], timeout=300)
                sm = re.search(r'"id":\s*"([0-9a-f-]{36})"', out)
                if not sm:
                    raise RuntimeError(f"source add failed: {out} {err}")
                run([NLM, "--quiet", "source", "wait", sm.group(1), "-n", nb, "--json"], timeout=600)

            # Is there already a completed/pending audio artifact on this notebook?
            rc, alist, _ = run([NLM, "--quiet", "artifact", "list", "-n", nb, "--json"], timeout=120)
            has_audio = '"audio"' in alist.lower() or "audio" in alist.lower()
            if not has_audio:
                log("no audio artifact yet; generating")
                run([NLM, "--quiet", "generate", "audio",
                     "A deep dive into the key developments of the week, conversational, "
                     "energetic, weekend-listen tone.",
                     "--format", "deep-dive", "--length", "long", "-n", nb,
                     "--wait", "--timeout", str(audio_timeout), "--retry", "3", "--json"],
                    timeout=audio_timeout + 300)
            else:
                log("audio artifact exists; ensuring it is complete")
                # Best-effort wait on the latest artifact id if we can find one.
                ids = re.findall(r'"(?:artifact_id|id)":\s*"([0-9a-f-]{36})"', alist)
                if ids:
                    run([NLM, "--quiet", "artifact", "wait", ids[0], "-n", nb,
                         "--timeout", str(audio_timeout), "--json"],
                        timeout=audio_timeout + 120)

            # Download latest audio to a temp file, then transcode to mono 32k.
            work = tempfile.mkdtemp(prefix="podcast-")   # private to this user, removed below
            raw = os.path.join(work, "raw.mp3")
            rc, out, err = run([NLM, "--quiet", "download", "audio", raw, "-n", nb, "--latest"],
                               timeout=600)
            if not os.path.exists(raw) or os.path.getsize(raw) < 100_000:
                raise RuntimeError(f"download produced no/empty audio: {out} {err}")
            log(f"raw audio {os.path.getsize(raw)} bytes; transcoding to mono 32k")
            tmp_out = target + ".tmp.mp3"
            run(["ffmpeg", "-y", "-i", raw, "-ac", "1", "-b:a", "32k", tmp_out],
                timeout=600, check=True)
            if not os.path.exists(tmp_out) or os.path.getsize(tmp_out) < 200_000:
                raise RuntimeError("transcode produced empty output")
            os.replace(tmp_out, target)
            log(f"audio ready: {target} ({os.path.getsize(target)} bytes)")
            return target
        except Exception as e:
            last_err = e
            log(f"audio attempt {attempt}/{attempts} failed: {e}")
            time.sleep(min(60 * attempt, 180))
        finally:
            if work:
                shutil.rmtree(work, ignore_errors=True)
    raise RuntimeError(f"audio generation failed after {attempts} attempts: {last_err}")


# ---------- feed --------------------------------------------------------------

def build_item(slug, title, subtitle, pubdate, mp3_bytes, duration):
    desc = subtitle or (
        f"A NotebookLM deep dive over the week's Daily Briefs plus morning-brief run logs, "
        f"curated as a private update on automated systems, "
        f"and external events.")
    return f"""    <item>
      <title>{escape(title)}</title>
      <description>{escape(desc)}</description>
      <itunes:summary>{escape(desc)}</itunes:summary>
      <itunes:author>the owner</itunes:author>
      <enclosure url="{BASE}/episode-{slug}.mp3" length="{mp3_bytes}" type="audio/mpeg"/>
      <itunes:image href="{BASE}/cover-{slug}.png"/>
      <guid isPermaLink="false">owner-pages-private-podcast-{slug}</guid>
      <pubDate>{pubdate}</pubDate>
      <itunes:duration>{duration}</itunes:duration>
      <itunes:explicit>false</itunes:explicit>
    </item>
"""


def update_feed(slug, title, subtitle, pubdate, mp3_path, cover_exists):
    with open(FEED_FILE) as f:
        feed = f.read()
    guid = f"owner-pages-private-podcast-{slug}"
    live_count = feed.count("<item>")

    if guid in feed:
        log("feed already contains this episode; not re-inserting (idempotent)")
    else:
        mp3_bytes = os.path.getsize(mp3_path)
        duration = ffprobe_duration(mp3_path)
        item = build_item(slug, title, subtitle, pubdate, mp3_bytes, duration)
        idx = feed.find("    <item>")
        if idx == -1:      # the first episode goes just inside the end of the channel
            end = feed.find("</channel>")
            if end == -1:
                raise RuntimeError("the feed file has no </channel>, so it is not a podcast feed")
            idx = feed.rfind("\n", 0, end) + 1
        feed = feed[:idx] + item + feed[idx:]

    # Point channel artwork at the new cover (only if the cover file exists).
    if cover_exists:
        head_end = feed.find("<item>") if "<item>" in feed else len(feed)
        head, tail = feed[:head_end], feed[head_end:]
        head = re.sub(r'(<itunes:image href="' + re.escape(BASE) + r'/cover-)[^"]+(\.png"/>)',
                      r'\g<1>' + slug + r'\g<2>', head, count=1)
        head = re.sub(r'(<url>' + re.escape(BASE) + r'/cover-)[^<]+(\.png</url>)',
                      r'\g<1>' + slug + r'\g<2>', head, count=1)
        feed = head + tail

    new_count = feed.count("<item>")
    if new_count < live_count:
        raise RuntimeError(f"APPEND-ONLY VIOLATION: new feed has {new_count} items < {live_count}")
    if new_count < live_count + 1 and guid not in "":
        pass  # guid already present case handled above
    tmp = FEED_FILE + ".tmp"
    with open(tmp, "w") as f:
        f.write(feed)
    os.replace(tmp, FEED_FILE)
    log(f"feed updated: {new_count} items")


# ---------- git sync of the static feed assets ---------------------------------

def commit_feed_assets(slug, cover_exists):
    """Commit and push the cover PNG and feed.xml to the owner-pages repo.

    Track the cover in Git. A cover that exists only in the local checkout
    is missing from other deployment worktrees, so the live
    feed pointed at a 404 cover. Anything the feed references that is not
    gitignored (covers, feed.xml) must be in git so every checkout ships it. The
    mp3 stays gitignored by design. Only these paths are committed, so unrelated
    local edits in the checkout are never swept in. Failure here is logged, not
    fatal: this checkout still deploys correctly, and deploy.sh refuses to ship
    a feed whose covers are missing from any other checkout.
    """
    paths = ["public/private-podcast/feed.xml"]
    if cover_exists:
        paths.append(f"public/private-podcast/cover-{slug}.png")
    try:
        run(["git", "pull", "--ff-only", "origin", "main"], cwd=SITE)
        rc, out, err = run(["git", "add", "--"] + paths, cwd=SITE)
        if rc != 0:
            raise RuntimeError(f"git add failed: {err.strip()}")
        rc, out, _ = run(["git", "diff", "--cached", "--name-only", "--"] + paths, cwd=SITE)
        if not out.strip():
            log("feed assets already committed; nothing to commit")
        else:
            rc, out, err = run(["git", "commit", "-m", f"Podcast: publish {slug} feed and cover",
                                "--"] + paths, cwd=SITE)
            if rc != 0:
                raise RuntimeError(f"git commit failed: {err.strip() or out.strip()}")
        rc, out, err = run(["git", "push", "origin", "HEAD:main"], cwd=SITE)
        if rc != 0:
            raise RuntimeError(f"git push failed: {err.strip()}")
        log("feed assets committed and pushed to owner-pages origin/main")
    except Exception as e:  # noqa: BLE001
        log(f"WARN: could not commit/push feed assets ({e}); deploying from this checkout anyway")


# ---------- deploy + verify ---------------------------------------------------

def deploy(attempts=3):
    env = dict(os.environ)
    env["CLOUDFLARE_ACCOUNT_ID"] = CF_ACCOUNT_ID
    rc, tok, _ = run([GET_SECRET, "cloudflare-api-token"])
    env["CLOUDFLARE_API_TOKEN"] = tok.strip()
    if not env["CLOUDFLARE_API_TOKEN"]:
        raise RuntimeError("could not read cloudflare-api-token from secret store")
    last = None
    for attempt in range(1, attempts + 1):
        # Cloudflare uploads only changed files. Pin Wrangler as a
        # devDependency to prevent `npx wrangler` from spending deployment
        # time downloading a new release through `npm exec`.

        # The hour cap is an upper bound on deployment time.
        try:
            rc, out, err = run(["bash", "./deploy.sh"], timeout=3600, env=env, cwd=SITE)
        except subprocess.TimeoutExpired as exc:
            rc = 124
            out = exc.stdout or ""
            err = exc.stderr or ""
            if isinstance(out, bytes):
                out = out.decode("utf-8", "replace")
            if isinstance(err, bytes):
                err = err.decode("utf-8", "replace")
            err += "\ndeploy timed out after 3600 seconds"
        print(out[-2000:])
        if rc == 0:
            return
        last = err[-800:] or out[-800:]
        log(f"deploy attempt {attempt}/{attempts} failed rc={rc}")
        time.sleep(20 * attempt)
    raise RuntimeError(f"deploy failed after {attempts} attempts: {last}")


def verify_live(slug, cover_exists, attempts=8):
    """Fetch live feed + mp3 (+cover). Return True only when all are 200 and the
    feed actually carries the new episode."""
    mp3_url = f"{BASE}/episode-{slug}.mp3"
    cover_url = f"{BASE}/cover-{slug}.png"
    guid = f"owner-pages-private-podcast-{slug}"
    for attempt in range(1, attempts + 1):
        fcode, body = http_status(FEED_URL)
        text = body.decode("utf-8", "replace")
        in_feed = guid in text or f"episode-{slug}.mp3" in text
        mcode, _ = http_status(mp3_url)
        ccode = 200
        if cover_exists:
            ccode, _ = http_status(cover_url)
        log(f"verify {attempt}/{attempts}: feed={fcode} in_feed={in_feed} mp3={mcode} cover={ccode}")
        if fcode == 200 and in_feed and mcode == 200 and ccode == 200:
            return True
        time.sleep(10 * attempt)
    return False


# ---------- main --------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--slug", required=True)
    ap.add_argument("--title")
    ap.add_argument("--subtitle")
    ap.add_argument("--pubdate")
    ap.add_argument("--notebook")
    ap.add_argument("--audio-timeout", type=int, default=2400)
    ap.add_argument("--no-post", action="store_true")
    ap.add_argument("--alert-on-fail", action="store_true")
    args = ap.parse_args()

    slug = args.slug
    if os.environ.get("PODCAST_PUBLISH_APPROVED") != "yes":
        print("Not published. This uploads your brief to Google NotebookLM and puts the audio where anyone with "
              "the link can hear it. Set PODCAST_PUBLISH_APPROVED=yes if you accept that.", file=sys.stderr)
        return 3
    # The checker, self-heal and healthcheck all expect YYYY-MM-DD-to-MM-DD.
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}-to-\d{4}-\d{2}-\d{2}", slug):
        ap.error(f"slug {slug} has a year in the end date; use {slug[:14]}{slug[19:]}")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}-to-\d{2}-\d{2}", slug):
        ap.error("slug must look like 2026-08-01-to-08-07")
    hr, end_date = human_range(slug)
    title = args.title or f"Weekly Brief: {hr}"
    pubdate = args.pubdate or default_pubdate(end_date)
    cover_path = f"{PUBDIR}/cover-{slug}.png"
    cover_exists = os.path.exists(cover_path)

    log(f"=== publishing episode slug={slug} title='{title}' cover={'yes' if cover_exists else 'MISSING'} ===")
    try:
        mp3_path = ensure_audio(slug, args.notebook, args.audio_timeout)
        update_feed(slug, title, args.subtitle, pubdate, mp3_path, cover_exists)
        commit_feed_assets(slug, cover_exists)
        deploy()
        if not verify_live(slug, cover_exists):
            raise RuntimeError("post-deploy live verification FAILED (feed/mp3/cover not all 200)")
    except Exception as e:
        log(f"PUBLISH FAILED: {e}")
        if args.alert_on_fail:
            discord(ERRORS_CHANNEL,
                    f"PODCAST PUBLISH FAILED for {slug}: {e}\n"
                    f"The self-heal monitor will retry on its next run. If this persists, "
                    f"the curated brief or NotebookLM auth may need a human.")
            discord(PODCAST_THREAD,
                    f"Heads up: the {title} episode did not publish this attempt ({e}). "
                    f"Self-heal will keep retrying automatically; you do not need to do anything yet.")
        return 1

    mp3_url = f"{BASE}/episode-{slug}.mp3"
    log(f"PUBLISHED + VERIFIED LIVE: {mp3_url}")
    if not args.no_post:
        discord(PODCAST_THREAD,
                f"New episode published and verified live: {title}\n{mp3_url}\n"
                f"Feed: {FEED_URL}")
    print(f"OK {mp3_url}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
