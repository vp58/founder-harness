#!/usr/bin/env python3
"""Safety-net Slack announcer for BOFU children.

Catches any BOFU that landed live in WordPress but never got a Slack root
post in #marketing-landing-pages. Designed to run on a 30-minute LaunchAgent
cron alongside the main BOFU runner. Idempotent via a local state file.

Why this exists:
- The main BOFU runner (yourco-bofu-page-runner.sh) posts Slack as part of its
  publish flow. That works for cron-driven publishes.
- Bulk publishes done outside the cron (manual scripts, agent sessions
  iterating over many drafts at once) bypass the wrapper's Slack post.
- This watcher reconciles: list recently-published BOFUs from WP, compare
  to a state file of already-announced ids, and post any missing.

State file: ~/.bofu_slack_announced.json (mirror in vault for visibility).
Lookback: 14 days.

Exit:
    0 = scan complete (whether or not any posts were made)
    2 = WP fetch failed
"""
from __future__ import annotations

import datetime as dt
import json
import os
import subprocess
import sys
from pathlib import Path

import requests

VAULT = next((p for p in Path(__file__).resolve().parents if (p / "x_System").is_dir()), Path("__HARNESS_HOME__"))      # this folder, wherever it is
GET_SECRET = VAULT / "x_System/Scripts/get-secret.sh"
POST_SCRIPT = VAULT / "x_System/Skills/utilities/api/slack-api/scripts/post_to_auto_approved_channel.py"
STATE_FILE = VAULT / "x_System/Skills/marketing/websites/yourcompany/bofu-page/.slack_announced.json"
LOG_FILE = VAULT / "x_System/Assistant/logs/bofu-slack-announce-watcher.log"

SLACK_CHANNEL = "C0EXSVP000"
TOKEN_ACCOUNT = "slack-product-bot-token"
LOOKBACK_DAYS = 14


def get_secret(name: str) -> str:
    env = dict(os.environ)
    env["THE_SYSTEM_SECRET_DISABLE_FILE_FALLBACK"] = "0"
    return subprocess.run(
        [str(GET_SECRET), name], check=True, capture_output=True, text=True, env=env,
    ).stdout.strip()


def log(line: str) -> None:
    ts = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S %Z").strip()
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG_FILE, "a") as f:
        f.write(f"[{ts}] {line}\n")


def load_state() -> dict:
    if not STATE_FILE.exists():
        return {"announced_ids": [], "last_run": None}
    try:
        return json.loads(STATE_FILE.read_text())
    except (json.JSONDecodeError, OSError):
        return {"announced_ids": [], "last_run": None}


def save_state(state: dict) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(state, indent=2))


def title_from_slug(slug: str) -> str:
    return " ".join(w.capitalize() for w in slug.split("-")) if slug else ""


def fetch_hub_title(hub_id: int, auth) -> str | None:
    try:
        r = requests.get(
            f"https://company.example/wp-json/yourco/v1/ai-bofu-hubs/{hub_id}",
            auth=auth, timeout=20,
        )
        if r.status_code == 200:
            return r.json().get("title")
    except requests.RequestException:
        pass
    return None


def list_all_published_bofus(auth) -> list[dict]:
    """Walk all hubs and pull their published children.

    The hub-children endpoint omits `date`/`date_gmt`, so we cannot filter by
    a lookback window inline. Instead we rely on the state file as the
    source of truth for "already announced".

    Returns a flat list of child dicts with id, slug, title, permalink, and
    parent-hub context.
    """
    try:
        r = requests.get(
            "https://company.example/wp-json/yourco/v1/ai-bofu-hubs",
            params={"status": "publish", "per_page": 100},
            auth=auth, timeout=30,
        )
        r.raise_for_status()
        hubs_resp = r.json()
        hubs = hubs_resp.get("results") if isinstance(hubs_resp, dict) else hubs_resp
    except requests.RequestException as exc:
        log(f"hubs list fetch failed: {exc}")
        return []

    out: list[dict] = []
    for hub in hubs or []:
        hub_id = hub.get("id")
        if not hub_id:
            continue
        try:
            r = requests.get(
                f"https://company.example/wp-json/yourco/v1/ai-bofu-hubs/{hub_id}/children",
                params={"status": "publish", "per_page": 100},
                auth=auth, timeout=30,
            )
            if r.status_code != 200:
                continue
            data = r.json()
            children = data.get("results") if isinstance(data, dict) else data
        except requests.RequestException:
            continue
        for c in children or []:
            cid = c.get("id")
            if not cid:
                continue
            out.append({
                "id": int(cid),
                "slug": c.get("slug"),
                "title": c.get("title"),
                "permalink": c.get("permalink"),
                "hub_id": hub_id,
                "hub_slug": hub.get("slug"),
                "hub_title": hub.get("title"),
            })
    return out


def build_message(b: dict) -> str:
    title = b.get("title") or title_from_slug(b.get("slug", ""))
    hub_title = b.get("hub_title") or title_from_slug(b.get("hub_slug", ""))
    hub_url = f"https://company.example/hub/{b['hub_slug']}/" if b.get("hub_slug") else ""
    permalink = b.get("permalink") or ""

    return (
        f"Published BOFU child: <{permalink}|{title}>\n\n"
        f"Parent hub: <{hub_url}|{hub_title}>\n"
        f"Cluster: `{b.get('hub_slug', '')}`\n"
        f"Object ID: `{b.get('id')}`\n"
        f"\n"
        f"Posted by Slack-announce watcher (the page is live; this announcement was added because the main publish path did not post one)."
    )


def post_to_slack(text: str) -> tuple[bool, str]:
    env = dict(os.environ)
    env["CALLING_SKILL"] = "marketing/websites/yourcompany/bofu-page"
    r = subprocess.run(
        [
            "python3", str(POST_SCRIPT),
            "--token-keychain-account", TOKEN_ACCOUNT,
            "--channel", SLACK_CHANNEL,
            "--allow-multi-root",
            "--text", text,
        ],
        env=env, capture_output=True, text=True, timeout=90,
    )
    out = r.stdout + r.stderr
    ok = '"ok": true' in out or '"ok":true' in out
    return ok, out[-500:]


def main() -> int:
    state = load_state()
    announced: set[int] = {int(x) for x in state.get("announced_ids", [])}

    try:
        auth = (get_secret("yourco-wp-username"), get_secret("yourco-wp-app-password"))
    except (subprocess.CalledProcessError, RuntimeError) as exc:
        log(f"secret fetch failed: {exc}")
        return 2

    all_published = list_all_published_bofus(auth)
    if not all_published:
        log("no BOFU children fetched (network failure or empty hubs)")
        state["last_run"] = dt.datetime.now(dt.timezone.utc).isoformat()
        save_state(state)
        return 0

    # Safety: if state file is empty/missing AND many BOFUs exist, abort.
    # This guards against an accidental wipe of the state file flooding the
    # Slack channel with re-announcements of historical posts.
    if not announced and len(all_published) > 5:
        log(
            f"REFUSING to announce: state file has no announced_ids but WP has "
            f"{len(all_published)} published BOFUs. Pre-seed the state file "
            f"before running this watcher live."
        )
        return 0

    needs_announce = [b for b in all_published if b["id"] not in announced]
    log(f"found {len(all_published)} total published; {len(needs_announce)} need Slack announcement")

    posted_ids: list[int] = []
    failed: list[tuple[int, str]] = []
    for b in needs_announce:
        msg = build_message(b)
        ok, snippet = post_to_slack(msg)
        if ok:
            posted_ids.append(int(b["id"]))
            log(f"posted Slack for id={b['id']} slug={b.get('slug')}")
        else:
            failed.append((int(b["id"]), snippet))
            log(f"failed post for id={b['id']} slug={b.get('slug')} - {snippet[-200:]}")

    new_announced = announced | set(posted_ids)
    retries = state.get("retries", {})
    for fid, _ in failed:
        retries[str(fid)] = int(retries.get(str(fid), 0)) + 1
        if retries[str(fid)] >= 3:
            new_announced.add(fid)
            log(f"giving up on id={fid} after 3 retries")

    state["announced_ids"] = sorted(new_announced)
    state["retries"] = retries
    state["last_run"] = dt.datetime.now(dt.timezone.utc).isoformat()
    save_state(state)

    log(f"run complete: posted={len(posted_ids)} failed={len(failed)} announced_total={len(state['announced_ids'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
