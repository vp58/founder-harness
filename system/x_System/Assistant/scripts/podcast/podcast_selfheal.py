#!/usr/bin/env python3
"""
podcast_selfheal.py - self-healing monitor for Owner's Personal Podcast.

Runs on a schedule. Fetches the LIVE feed, computes staleness, and if a weekly
episode is missing it AUTOMATICALLY recovers it instead of just alerting:

  - If the curated brief for the missing week already exists (the usual case: the
    Friday LLM cron produced the brief + cover, then died before publishing), it runs
    publish_episode.py DETERMINISTICALLY, with NO LLM in the loop, blocking + retrying
    until the episode is live.


  - If the curated brief is MISSING (the creative/LLM step itself never ran), it
    kickstarts the weekly-podcast LLM launchd job so the brief+cover+audio regenerate,
    and records the attempt. It only escalates to Discord after repeated failure, never
    on the first self-heal attempt.

"Continuously run loops until it is live" is achieved safely by: this monitor on a
frequent schedule + publish_episode.py's own internal retry loops + append-only feed
safety. Each scheduled run is one bounded attempt, so there is no runaway process.

Exit 0 = feed healthy or successfully self-healed this run. Exit 1 = still not healthy
after this run's attempt (a later scheduled run will retry).
"""
import datetime as dt
import json
import os
import re
import subprocess
import sys
import urllib.request
import urllib.error
from email.utils import parsedate_to_datetime

VAULT = "__HARNESS_HOME__"
ATTACH = f"{VAULT}/x_System/Attachments"
FEED_URL = "https://pages.example/your-page/feed.xml"
PUBLISH = f"{VAULT}/x_System/Assistant/scripts/podcast/publish_episode.py"
SEND = f"{VAULT}/x_System/Scripts/notify.py"
STATE = f"{VAULT}/x_System/Assistant/scripts/podcast/podcast_selfheal.state.json"
PODCAST_THREAD = "100000000004518012"
ERRORS_CHANNEL = "100000000007366903"
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../Scripts"))
import owner_settings as _owner  # noqa: E402
WEEKLY_JOB = _owner.service("weekly-podcast")
STALE_DAYS = 8.0
KICKSTART_MIN_GAP_HOURS = 24.0
UA = "owner-podcast-selfheal/1.0"
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def log(m):
    print(f"[{dt.datetime.now():%H:%M:%S}] {m}", flush=True)


def discord(chan, msg):
    try:
        subprocess.run(["python3", SEND, "--channel-id", chan, "--message", msg],
                       capture_output=True, text=True, timeout=60)
    except Exception as e:
        log(f"discord failed: {e}")


def load_state():
    try:
        with open(STATE) as f:
            return json.load(f)
    except Exception:
        return {}


def save_state(s):
    try:
        with open(STATE, "w") as f:
            json.dump(s, f, indent=2)
    except Exception:
        pass


def fetch_feed():
    req = urllib.request.Request(FEED_URL, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=45) as r:
        return r.read().decode("utf-8", "replace")


def newest_live(feed_text):
    """Return (newest_datetime, newest_end_date) from the live feed pubDates."""
    newest = None
    for pd in re.findall(r"<pubDate>([^<]+)</pubDate>", feed_text):
        try:
            d = parsedate_to_datetime(pd)
        except Exception:
            continue
        if newest is None or d > newest:
            newest = d
    return newest


def most_recent_friday(today):
    # Python weekday: Mon=0 .. Fri=4 .. Sun=6
    return today - dt.timedelta(days=(today.weekday() - 4) % 7)


def slug_for_friday(friday):
    start = friday - dt.timedelta(days=6)
    return f"{start:%Y-%m-%d}-to-{friday:%m-%d}", start, friday


def main():
    state = load_state()
    now = dt.datetime.now(dt.timezone.utc)
    try:
        feed = fetch_feed()
    except Exception as e:
        log(f"could not fetch feed: {e}")
        discord(ERRORS_CHANNEL, f"PODCAST SELF-HEAL could not reach the feed ({e}). Investigate.")
        return 1

    newest = newest_live(feed)
    if newest is None:
        log("no pubDates in feed; escalating")
        discord(ERRORS_CHANNEL, "PODCAST SELF-HEAL: feed has no episodes. Investigate.")
        return 1

    age_days = (now - newest).total_seconds() / 86400.0
    log(f"newest live episode {newest.date()} is {age_days:.1f} days old")

    # Trigger off CADENCE, not raw age: the podcast is expected to gain one episode
    # every Friday. As soon as the most recent DUE Friday's episode is missing, recover,
    # instead of waiting 8 days. This is what makes a failed Friday run self-heal within
    # hours (the next 3-hourly run), not a week later.
    today = dt.date.today()
    friday = most_recent_friday(today)
    # A Friday is "due" only after its 8pm local time publish window + ~3h grace. Before that,
    # this week's episode is not expected yet, so evaluate against the PREVIOUS Friday.
    due = dt.datetime(friday.year, friday.month, friday.day, 23, 0, 0)  # 8pm ET + ~3h grace
    if dt.datetime.now() < due:
        friday = friday - dt.timedelta(days=7)
    slug, start, end = slug_for_friday(friday)
    hr = f"{MONTHS[start.month-1]} {start.day} to {MONTHS[end.month-1]} {end.day}, {end.year}"
    title = f"Weekly Brief: {hr}"

    # Healthy if the due week is covered by ANY live episode, not only the exact
    # Friday-anchored slug. A kickstarted or late run legitimately publishes a
    # Sat-to-Fri or Sun-to-Sat window.


    # Coverage = an episode published on or after the due Friday.
    friday_dt = dt.datetime(friday.year, friday.month, friday.day, tzinfo=dt.timezone.utc)
    covered = (f"episode-{slug}.mp3" in feed or f"private-podcast-{slug}" in feed
               or newest >= friday_dt)
    if covered:
        log(f"most recent due week ({slug}) is covered by a live episode "
            f"(newest {newest.date()}); feed healthy")
        state["last_ok"] = now.isoformat()
        state.pop("consecutive_missing_brief", None)
        save_state(state)
        return 0

    log(f"most recent due week ({slug}) is MISSING from the feed; recovering")
    brief = f"{ATTACH}/weekly-podcast-{slug}-curated.md"
    log(f"missing episode target: slug={slug} brief_exists={os.path.exists(brief)}")

    if os.path.exists(brief):
        # Deterministic recovery, NO LLM. publish_episode.py blocks + retries internally.
        log("curated brief exists; running deterministic publish (self-heal)")
        rc = subprocess.run(
            ["python3", PUBLISH, "--slug", slug, "--title", title, "--alert-on-fail"],
            timeout=6000).returncode
        if rc == 0:
            log("self-heal published successfully")
            state["last_heal"] = {"slug": slug, "at": now.isoformat(), "result": "published"}
            state.pop("consecutive_missing_brief", None)
            save_state(state)
            return 0
        log(f"self-heal publish returned rc={rc}; will retry next scheduled run")
        state["last_heal"] = {"slug": slug, "at": now.isoformat(), "result": f"failed rc={rc}"}
        save_state(state)
        return 1

    # No curated brief: the creative/LLM step never ran. Kickstart the weekly LLM cron
    # to regenerate brief+cover+audio, and only escalate after repeated failure.
    # Cap kickstarts at one per KICKSTART_MIN_GAP_HOURS. The weekly LLM job takes
    # up to two hours and this monitor fires every three, so anything more
    # frequent just relaunches a job that may still be running.
    if not WEEKLY_JOB:
        log(f"no curated brief for {slug}, and weekly-podcast is not scheduled on this computer; leaving it")
        return 0
    last_kick = state.get("last_kickstart_at")
    if last_kick:
        try:
            gap_h = (now - dt.datetime.fromisoformat(last_kick)).total_seconds() / 3600.0
        except Exception:
            gap_h = None
        if gap_h is not None and gap_h < KICKSTART_MIN_GAP_HOURS:
            log(f"no curated brief for {slug}; last kickstart {gap_h:.1f}h ago, "
                f"under the {KICKSTART_MIN_GAP_HOURS}h cap; not kickstarting again yet")
            return 1
    n = state.get("consecutive_missing_brief", 0) + 1
    state["consecutive_missing_brief"] = n
    state["last_kickstart_at"] = now.isoformat()
    save_state(state)
    log(f"no curated brief for {slug}; kickstarting {WEEKLY_JOB} (attempt {n})")
    try:
        uid = os.getuid()
        subprocess.run(["launchctl", "kickstart", "-k", f"gui/{uid}/{WEEKLY_JOB}"],
                       capture_output=True, text=True, timeout=60)
    except Exception as e:
        log(f"kickstart failed: {e}")
    if n >= 3:
        discord(ERRORS_CHANNEL,
                f"PODCAST SELF-HEAL: episode for {slug} is missing and there is NO curated brief, "
                f"so the LLM curation step never ran. Kickstarted {WEEKLY_JOB} {n} times without a "
                f"brief appearing. NotebookLM auth, codex/claude quota, or the cron may need a human.")
        discord(PODCAST_THREAD,
                f"Your {title} episode is late and the system could not auto-generate it after "
                f"several tries. Looking into it; you do not need to do anything yet.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
