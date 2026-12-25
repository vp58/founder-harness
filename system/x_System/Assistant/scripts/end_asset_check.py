#!/usr/bin/env python3
"""end_asset_check.py: daily check that every job's real output actually landed.

Built to verify real outputs across all jobs, not just logs or exit codes.
Each job names its end asset (what lands where and
how to read it) in end-assets.json. Once a day this script reads each asset at
its destination and marks each job-day verified or failed. It posts to #errors
only when something new is missing. Exit codes, log files and output-file
existence are never proof on their own (CLAUDE.md end-to-end verification).

Three strengths of verdict, never mixed up in the report:
  verified   an asset check read the destination (Slack, Discord, Gmail SENT,
             Blotato, live URL, git remote) and found what the job promised.
  failed     the destination was read and the promised output is missing, or
             the job ran and its own log says it did nothing (silent no-op), or
             it never ran on a day its schedule says it should.
  unverified the destination could not be read (credential, API error), or the
             job declares no asset yet (liveness only). Never counted as pass.

Every job in Efforts/Tasks/Jobs and every com.harness LaunchAgent gets the
liveness tier automatically (ran on schedule, exit codes, silent no-op lines in
its own log). Jobs declared in end-assets.json also get asset checks.

Read-only: it never sends, posts or edits anything except its own ledger,
report note and one #errors alert per new miss. No model
calls at all.

Usage:
  end_asset_check.py run                 # yesterday + today, alert on new misses
  end_asset_check.py replay --days 7     # last 7 days, no alerts, report only
  end_asset_check.py job <name> [--days N]
  end_asset_check.py inventory
"""
from __future__ import annotations
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(next(p for p in _Path(__file__).resolve().parents if (p / "x_System").is_dir()) / "x_System/Scripts"))
import owner_settings as _owner_settings      # the owner's time zone (owner.yaml), read each time this runs

import argparse
import datetime as dt
import glob
import json
import os
import plistlib
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
from us_business_day import is_business_day  # noqa: E402

VAULT = Path(__file__).resolve().parents[3]
ASSIST = VAULT / "x_System" / "Assistant"
SCRIPTS = ASSIST / "scripts"
LOGS = ASSIST / "logs"
DECL = SCRIPTS / "end-assets.json"
RUNS = LOGS / "agent-runs.jsonl"
LEDGER = LOGS / "end-asset-verdicts.jsonl"
STATE_DIR = Path.home() / ".local" / "state" / "harness" / "end-asset-check"
REPORT = VAULT / "Atlas" / "Reference" / "End Asset Check - Latest Report.md"
JOBS_DIR = VAULT / "Efforts" / "Tasks" / "Jobs"
AGENTS_DIR = Path.home() / "Library" / "LaunchAgents"
API = VAULT / "x_System" / "Skills" / "utilities" / "api"
SEND_MSG = API / "discord-api" / "scripts" / "send_message.py"
SLACK_READ = API / "slack-api" / "scripts" / "slack_read.py"
GET_SECRET = VAULT / "x_System" / "Scripts" / "get-secret.sh"
ET = ZoneInfo(_owner_settings.time_zone())
UTC = dt.timezone.utc
HOSTNAME = os.uname().nodename

# Log lines that mean "ran, did nothing". Only a failure for jobs whose class
# promises output (sender, publisher, reporter) and that do not set noop_ok.
GENERIC_NOOP = [
    r"nothing to do", r"no \w+ accounts? connected", r"\bnot connected\b",
    r"0 (posts?|emails?|messages?) (sent|posted|published)", r"posted 0\b", r"sent 0\b",
    r"no eligible", r"nothing (new )?to (post|send|publish)", r"skipping: disabled",
    r"\bdisabled\b.*\bskip", r"no accounts", r"no candidates",
    r"No eligible backend",  # all model backends at capacity: the run was skipped, nothing produced
]
PRODUCER = {"sender_no_tap", "sender", "publisher", "reporter"}
WEEKDAYS = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}


# ---------------------------------------------------------------- helpers
def this_computer(name: str) -> bool:
    """Is this the computer the computer list calls by that name?"""
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "Scripts"))
    try:
        import network
    finally:
        sys.path.pop(0)
    return network.is_this(name)


def now_et() -> dt.datetime:
    return dt.datetime.now(ET)


def day_bounds(d: dt.date) -> tuple[dt.datetime, dt.datetime]:
    s = dt.datetime(d.year, d.month, d.day, tzinfo=ET)
    return s, s + dt.timedelta(days=1)


def parse_days(spec) -> set[int]:
    if not spec or spec == "all":
        return set(range(7))
    if spec in ("weekdays", "us_business_days"):
        return set(range(5))
    out = set()
    for part in str(spec).split(","):
        part = part.strip().lower()[:3]
        if "-" in part:
            a, b = part.split("-")
            for i in range(WEEKDAYS[a], WEEKDAYS[b] + 1):
                out.add(i)
        elif part in WEEKDAYS:
            out.add(WEEKDAYS[part])
    return out or set(range(7))


def secret(name: str) -> str | None:
    try:
        p = subprocess.run([str(GET_SECRET), name], capture_output=True, text=True, timeout=20)
    except Exception:
        return None
    v = p.stdout.strip()
    return v if p.returncode == 0 and v else None


def run_json(cmd: list[str], timeout: int = 90):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return None, "timed out"
    out = p.stdout.strip()
    i = min([x for x in (out.find("{"), out.find("[")) if x >= 0], default=-1)
    if i < 0:
        return None, (p.stderr or out or f"exit {p.returncode}").strip()[-300:]
    try:
        return json.loads(out[i:]), None
    except Exception as exc:
        return None, f"bad json: {exc}"[:200]


# ---------------------------------------------------------------- readers
# Each reader returns (items, error). items: list of {"ts": aware dt, "ref": str, "text": str}.
_cache: dict = {}


def read_discord(c: dict, since: dt.datetime):
    ch = str(c["channel_id"])
    key = ("discord", ch)
    if key not in _cache:
        sys.path.insert(0, str(SEND_MSG.parent))
        try:
            from send_message import load_token  # type: ignore
            token = load_token()
        except Exception as exc:
            return None, f"discord token unavailable: {type(exc).__name__}"
        items, before, err = [], None, None
        for _ in range(15):
            q = {"limit": 100}
            if before:
                q["before"] = before
            req = urllib.request.Request(
                f"https://discord.com/api/v10/channels/{ch}/messages?{urllib.parse.urlencode(q)}",
                headers={"Authorization": f"Bot {token}", "User-Agent": "HarnessEndAssetCheck/1.0"})
            try:
                with urllib.request.urlopen(req, timeout=20) as r:
                    page = json.loads(r.read())
            except urllib.error.HTTPError as exc:
                err = f"discord HTTP {exc.code}"
                break
            except Exception as exc:
                err = f"discord read failed: {type(exc).__name__}"
                break
            if not page:
                break
            for m in page:
                ts = dt.datetime.fromisoformat(m["timestamp"].replace("Z", "+00:00"))
                text = (m.get("content") or "") + " " + " ".join(
                    (e.get("title") or "") + " " + (e.get("description") or "") for e in m.get("embeds") or [])
                items.append({"ts": ts, "ref": f"https://discord.com/channels/@me/{ch}/{m['id']}",
                              "text": text, "bot": bool((m.get("author") or {}).get("bot"))})
            before = page[-1]["id"]
            if items and items[-1]["ts"] < since:
                break
        if err and not items:
            return None, err
        _cache[key] = items
    items = _cache[key]
    if c.get("author_bot", True):
        items = [i for i in items if i.get("bot")]
    return items, None


def read_slack(c: dict, since: dt.datetime):
    ch = c["channel_id"]
    key = ("slack", ch)
    if key not in _cache:
        data, err = run_json([sys.executable, str(SLACK_READ), "history", "--channel", ch,
                              "--oldest", str(since.timestamp()), "--limit", "1000",
                              "--no-replies"], timeout=120)
        if err or not isinstance(data, dict) or not data.get("ok"):
            return None, f"slack read failed: {err or (data or {}).get('error')}"[:200]
        _cache[key] = [{"ts": dt.datetime.fromtimestamp(float(m["ts"]), UTC), "text": m.get("text") or "",
                        "ref": f"slack:{ch}:{m['ts']}"} for m in data.get("messages", [])]
    return _cache[key], None


GWS_DIRS = {"work": "~/.config/gws-work", "personal": "~/.config/gws-personal"}


def read_gmail_sent(c: dict, since: dt.datetime):
    acct = c.get("account", "work")
    sys.path.insert(0, str(API / "gmail-api" / "scripts"))
    try:
        import search_both_accounts as sba  # type: ignore
    except Exception as exc:
        return None, f"gmail helper import failed: {exc}"[:200]
    cfg = os.path.expanduser(GWS_DIRS.get(acct, acct))
    q = f"in:sent after:{since.strftime('%Y/%m/%d')} {c.get('query', '')}".strip()
    data, err = sba.run_gws(cfg, {"userId": "me", "q": q, "maxResults": 100})
    if err:
        return None, f"gmail {acct}: {err}"[:200]
    items = []
    for m in (data or {}).get("messages", [])[:60]:
        meta, merr = sba._read_gws(cfg, "get", {"userId": "me", "id": m["id"], "format": "metadata"})
        if merr or not isinstance(meta, dict):
            continue
        labels = meta.get("labelIds") or []
        if "SENT" not in labels or "DRAFT" in labels:  # sent means the SENT label (P0)
            continue
        ts = dt.datetime.fromtimestamp(int(meta.get("internalDate", "0")) / 1000, UTC)
        hdr = {h["name"].lower(): h["value"] for h in (meta.get("payload") or {}).get("headers", [])}
        items.append({"ts": ts, "ref": f"gmail:{acct}:{m['id']}", "text": hdr.get("subject", "")})
    return items, None


def read_blotato(c: dict, since: dt.datetime):
    slot = c.get("key_slot", "blotato-api-key")
    key = ("blotato", slot)
    if key not in _cache:
        k = secret(slot)
        if not k:
            return None, f"blotato key {slot} unreadable"
        items, cursor = [], None
        for _ in range(10):
            params = {"limit": 250, "status": "published", "since": since.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")}
            if cursor:
                params["cursor"] = cursor
            req = urllib.request.Request("https://backend.blotato.com/v2/posts?" + urllib.parse.urlencode(params),
                                         headers={"blotato-api-key": k, "Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=30) as r:
                    res = json.loads(r.read())
            except urllib.error.HTTPError as exc:
                return None, f"blotato HTTP {exc.code}"
            except Exception as exc:
                return None, f"blotato read failed: {type(exc).__name__}"
            page = res.get("items", [])
            for p in page:
                raw = p.get("publishedAt") or p.get("createdAt") or p.get("scheduledTime") or ""
                try:
                    ts = dt.datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
                except Exception:
                    continue
                items.append({"ts": ts, "ref": p.get("publicUrl") or p.get("postUrl") or str(p.get("id")),
                              "text": json.dumps({k2: p.get(k2) for k2 in ("accountId", "platform", "targetType")}),
                              "account": str(p.get("accountId") or (p.get("account") or {}).get("id") or ""),
                              "platform": str(p.get("platform") or (p.get("target") or {}).get("targetType") or "")})
            cursor = res.get("cursor")
            if not cursor or not page:
                break
        _cache[key] = items
    items = _cache[key]
    ids = {str(x) for x in c.get("account_ids", [])}
    if ids:
        items = [i for i in items if i["account"] in ids]
    return items, None


def read_file(c: dict, since: dt.datetime):
    items = []
    for p in glob.glob(str(VAULT / c["path"])):
        st = os.stat(p)
        if st.st_size < int(c.get("min_bytes", 1)):
            continue
        if c.get("contains"):
            try:
                if not re.search(c["contains"], Path(p).read_text(errors="ignore"), re.I | re.M):
                    continue
            except Exception:
                continue
        items.append({"ts": dt.datetime.fromtimestamp(st.st_mtime, UTC), "ref": os.path.relpath(p, VAULT), "text": ""})
    return items, None


def read_git(c: dict, since: dt.datetime):
    key = ("git", since.date())
    if key not in _cache:
        try:
            subprocess.run(["git", "-C", str(VAULT), "fetch", "-q", "origin"], timeout=60, capture_output=True)
            p = subprocess.run(["git", "-C", str(VAULT), "log", "origin/main", f"--since={since.isoformat()}",
                                "--format=%H%x09%ct%x09%s"], capture_output=True, text=True, timeout=60)
        except Exception as exc:
            return None, f"git read failed: {type(exc).__name__}"
        rows = []
        for line in p.stdout.splitlines():
            parts = line.split("\t", 2)
            if len(parts) == 3:
                rows.append({"ts": dt.datetime.fromtimestamp(int(parts[1]), UTC), "ref": "commit:" + parts[0][:10],
                             "text": parts[2]})
        _cache[key] = rows
    return _cache[key], None


def read_http(c: dict, since: dt.datetime):
    req = urllib.request.Request(c["url"], headers={"User-Agent": "Mozilla/5.0 HarnessEndAssetCheck"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            body = r.read(2_000_000).decode("utf-8", "ignore")
            code = r.status
    except urllib.error.HTTPError as exc:
        return [], None if exc.code < 500 else f"HTTP {exc.code}"
    except Exception as exc:
        return None, f"fetch failed: {type(exc).__name__}"
    if code != 200 or (c.get("contains") and not re.search(c["contains"], body, re.I)):
        return [], None
    # A live page is evidence for "now" only.
    return [{"ts": dt.datetime.now(UTC), "ref": c["url"], "text": ""}], None


READERS = {"discord": read_discord, "slack": read_slack, "gmail_sent": read_gmail_sent,
           "blotato": read_blotato, "file": read_file, "git": read_git, "http": read_http}
ASSET_KINDS = {"discord", "slack", "gmail_sent", "blotato", "git", "http"}  # read at the destination


# ---------------------------------------------------------------- inventory
DECL_DIR = SCRIPTS / "end-assets.d"


def load_decl() -> dict:
    """end-assets.json plus every end-assets.d/*.json fragment (fragment entries win)."""
    try:
        base = json.loads(DECL.read_text())
    except FileNotFoundError:
        base = {"schema_version": 1, "jobs": {}}
    for f in sorted(DECL_DIR.glob("*.json")):
        try:
            base["jobs"].update(json.loads(f.read_text()).get("jobs", {}))
        except Exception as exc:
            print(f"warning: bad fragment {f.name}: {exc}", file=sys.stderr)
    return base


def plist_inventory() -> dict:
    out = {}
    for f in sorted(AGENTS_DIR.glob("com.harness.*.plist")):
        try:
            d = plistlib.load(open(f, "rb"))
        except Exception:
            continue
        args = d.get("ProgramArguments") or []
        job = None
        for i, a in enumerate(args):
            if a.endswith("run-cron.sh") and i + 1 < len(args):
                job = args[i + 1]
        job = job or re.sub(r"^com\.harness\.(?:[0-9a-f]{8}\.)?", "", d.get("Label", f.stem))
        cal = d.get("StartCalendarInterval")
        if isinstance(cal, dict):
            cal = [cal]
        st = f.stat()
        born = dt.datetime.fromtimestamp(getattr(st, "st_birthtime", st.st_mtime), ET).date()
        out[job] = {"label": d.get("Label"), "calendar": cal, "interval": d.get("StartInterval"),
                    "keepalive": bool(d.get("KeepAlive")), "disabled": bool(d.get("Disabled")),
                    "runcron": any(str(a).endswith("run-cron.sh") for a in args), "born": born}
    return out


def loaded_labels() -> dict:
    try:
        p = subprocess.run(["launchctl", "list"], capture_output=True, text=True, timeout=20)
    except Exception:
        return {}
    res = {}
    for line in p.stdout.splitlines()[1:]:
        parts = line.split("\t")
        if len(parts) == 3:
            res[parts[2]] = parts[1]
    return res


def job_notes() -> dict:
    out = {}
    for p in JOBS_DIR.glob("Job - *.md"):
        name = p.stem[len("Job - "):]
        txt = p.read_text(errors="ignore")[:3000]
        status = re.search(r"^task_status:\s*(\S+)", txt, re.M)
        out[name] = {"status": status.group(1) if status else "", "mini": bool(re.search(r"mac.?mini|\bMini\b", txt))}
    return out


def expected_days(plist: dict | None, decl: dict) -> set[int] | None:
    """Weekdays the job should produce on. None means no schedule known."""
    exp = decl.get("expect") or {}
    if exp.get("days"):
        return parse_days(exp["days"])
    if not plist or plist.get("disabled"):
        return None
    if plist.get("interval"):
        return set(range(7)) if plist["interval"] <= 86400 else None
    cal = plist.get("calendar")
    if cal:
        days = set()
        for c in cal:
            wd = c.get("Weekday")
            if c.get("Month") is not None:
                return None  # yearly or one-shot date
            if wd is None:
                if c.get("Day") is not None:
                    return None  # monthly: judged weekly at most
                days |= set(range(7))
            else:
                days.add((int(wd) - 1) % 7)  # launchd: 0 or 7 = Sunday, 1 = Monday
        return days
    return None


# ---------------------------------------------------------------- run records
def runs_since(since: dt.datetime) -> dict:
    """job -> list of (ts_et, exit_code). Reads agent-runs.jsonl from the tail."""
    out: dict = {}
    if not RUNS.exists():
        return out
    size = RUNS.stat().st_size
    chunk = 64 * 1024 * 1024
    start = max(0, size - chunk)
    while True:
        with open(RUNS, "rb") as fh:
            fh.seek(start)
            if start:
                fh.readline()
            first = fh.readline()
        try:
            t0 = parse_run_ts(json.loads(first))
        except Exception:
            t0 = None
        if start == 0 or (t0 and t0 < since):
            break
        start = max(0, start - chunk)
    with open(RUNS, "rb") as fh:
        fh.seek(start)
        if start:
            fh.readline()
        for raw in fh:
            if b'"job"' not in raw:
                continue
            try:
                r = json.loads(raw)
            except Exception:
                continue
            ts = parse_run_ts(r)
            if not ts or ts < since:
                continue
            code = r.get("exit_code")  # final wrapper code (65 = verify_failed, which run-cron alerts)
            if code in (0, "0", None):
                code = r.get("worker_exit_code", code)
            out.setdefault(r.get("job"), []).append((ts, code, r.get("reason") or ""))
    return out


def parse_run_ts(r: dict):
    v = r.get("finished_at") or r.get("started_at")
    if v:
        try:
            return dt.datetime.fromisoformat(v).astimezone(ET)
        except Exception:
            pass
    v = r.get("ts")
    if isinstance(v, str):
        try:
            return dt.datetime.strptime(v[:19], "%Y-%m-%d %H:%M:%S").replace(tzinfo=ET)
        except Exception:
            return None
    return None


LOG_HDR = re.compile(r"^\[(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) [A-Z]{2,4}\] Starting ")


def log_segments(job: str, since: dt.datetime) -> list[tuple[dt.datetime, str]]:
    p = LOGS / f"{job}.log"
    if not p.exists():
        return []
    size = p.stat().st_size
    with open(p, "rb") as fh:
        fh.seek(max(0, size - 6_000_000))
        text = fh.read().decode("utf-8", "ignore")
    segs, cur_ts, buf = [], None, []
    for line in text.splitlines():
        m = LOG_HDR.match(line)
        if m:
            if cur_ts and cur_ts >= since:
                segs.append((cur_ts, "\n".join(buf)))
            cur_ts = dt.datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S").replace(tzinfo=ET)
            buf = []
        else:
            buf.append(line)
    if cur_ts and cur_ts >= since:
        segs.append((cur_ts, "\n".join(buf)))
    return segs


# ---------------------------------------------------------------- judging
def judge(window_days: list[dt.date], alert: bool, only: str | None = None) -> dict:
    decl = load_decl().get("jobs", {})
    plists = plist_inventory()
    loaded = loaded_labels()
    notes = job_notes()
    since = day_bounds(window_days[0])[0]
    runs = runs_since(since)
    names = sorted(set(decl) | set(plists) | set(notes))
    if only:
        names = [n for n in names if n == only]
    results = {}
    today = now_et().date()
    for job in names:
        d = decl.get(job, {})
        pl = plists.get(job)
        on_this_host = not d.get("host") or this_computer(d["host"])  # a job's log lives on the computer that ran it; asset checks still run
        cls = d.get("class", "unclassified")
        retired = notes.get(job, {}).get("status") in ("retired", "completed", "paused", "disabled") and not pl
        if d.get("retired") or retired:
            results[job] = {"job": job, "class": cls, "tier": "retired", "days": {}, "what": d.get("what", "")}
            continue
        if pl and pl.get("label") not in loaded and not d:
            results[job] = {"job": job, "class": cls, "tier": "not_loaded", "days": {}, "what": ""}
            continue
        exp_days = expected_days(pl, d)
        min_per = int((d.get("expect") or {}).get("min", 1))
        per = (d.get("expect") or {}).get("per", "day")
        checks = d.get("checks", [])
        tier = "asset" if any(c["kind"] in ASSET_KINDS for c in checks) else ("liveness" if pl or checks else "unknown")
        jr = {"job": job, "class": cls, "tier": tier, "what": d.get("what", ""), "host": d.get("host") or ("this computer" if pl else "?"),
              "days": {}, "notes": []}
        noop_res = [re.compile(x, re.I) for x in d.get("noop_patterns", []) + ([] if d.get("noop_ok") else GENERIC_NOOP)]
        segs = log_segments(job, since) if on_this_host else []
        job_runs = runs.get(job, [])
        # asset reads
        asset_items, asset_errs = [], []
        # A weekly job is judged on the 7 days ending with the window, even in the one-day daily run.
        since_j = min(since, day_bounds(window_days[-1] - dt.timedelta(days=6))[0])  # same for all: reader caches stay complete
        for c in checks:
            reader = READERS.get(c["kind"])
            if not reader:
                asset_errs.append(f"unknown check kind {c['kind']}")
                continue
            try:
                items, err = reader(c, since_j)
            except Exception as exc:
                items, err = None, f"{c['kind']} reader crashed: {type(exc).__name__}: {exc}"[:200]
            if err:
                asset_errs.append(err)
                continue
            pat = re.compile(c["contains"], re.I | re.S) if c.get("contains") and c["kind"] != "file" else None
            for it in items or []:
                if pat and not pat.search(it.get("text", "")):
                    continue
                asset_items.append((it["ts"].astimezone(ET), it["ref"], c["kind"]))
        for day in window_days:
            s, e = day_bounds(day)
            day_runs = [r for r in job_runs if s <= r[0] < e]
            day_segs = [g for g in segs if s <= g[0] < e]
            scheduled = exp_days is not None and day.weekday() in exp_days
            if (d.get("expect") or {}).get("days") == "us_business_days" and not is_business_day(day):
                scheduled = False  # weekends and US public holidays are off on purpose
            if pl and pl.get("born") and day < pl["born"]:
                scheduled = False  # the job did not exist yet
            if (d.get("expect") or {}).get("start") and day.isoformat() < d["expect"]["start"]:
                scheduled = False  # the declared output began on this date
            v = {"runs": len(day_runs), "bad_exits": sum(1 for r in day_runs if r[1] not in (0, "0", None))}
            reasons = []
            # silent no-op: every run that day logged a nothing-done line
            if day_segs and cls in PRODUCER and not d.get("noop_ok"):
                noop_runs = [g for g in day_segs if any(rx.search(g[1]) for rx in noop_res)]
                if len(noop_runs) == len(day_segs):
                    first = next((ln for ln in noop_runs[0][1].splitlines() if any(rx.search(ln) for rx in noop_res)), "")
                    reasons.append(f"silent no-op on all {len(day_segs)} runs: \"{first.strip()[:120]}\"")
            # Nonzero exits are not judged here: run-cron.sh already alerts on them. This
            # checker exists for the failures nobody hears about (exit 0, nothing landed).
            if checks and per == "day":
                day_assets = [a for a in asset_items if s <= a[0] < e]
                v["assets"] = len(day_assets)
                v["refs"] = [a[1] for a in day_assets[:3]]
                needed = scheduled and (day < today or now_et().hour >= int((d.get("expect") or {}).get("by_hour", 23)))
                if asset_errs and not day_assets:
                    v["verdict"] = "unverified"
                    v["why"] = "; ".join(asset_errs)[:300]
                elif needed and len(day_assets) < min_per:
                    reasons.append(f"expected {min_per}+ {d.get('asset_label', 'outputs')} at the destination, found {len(day_assets)}")
                elif len(day_assets) >= min_per:
                    reasons = []  # the destination shows the output: log chatter cannot overrule it
                    v["verdict"] = "verified"
            elif (not checks and scheduled and on_this_host and pl and pl.get("runcron") and not day_runs
                  and day < today and not pl.get("keepalive") and not d.get("noop_ok")
                  and not d.get("liveness_exempt")):
                reasons.append("did not run on a scheduled day")
            if reasons:
                v["verdict"] = "failed"
                v["why"] = "; ".join(reasons)
                # run-cron.sh already posted "Cron Skipped" or "Cron Failure" for these: report, do not re-alert.
                skipped = any("No eligible backend" in r for r in reasons)
                v["already_alerted"] = skipped or (v["runs"] > 0 and v["bad_exits"] == v["runs"])
                v["silent"] = not v["already_alerted"]
            v.setdefault("verdict", "unverified" if not checks else ("not_due" if not scheduled else "unverified"))
            if not checks and v["verdict"] == "unverified" and (day_runs or day_segs):
                v["verdict"] = "liveness_ok"
            if not scheduled and v["verdict"] == "unverified" and not day_runs:
                v["verdict"] = "not_due"
            jr["days"][day.isoformat()] = v
        if checks and per == "week":
            wk = [a for a in asset_items if a[0] >= since_j]  # last 7 days
            ok = len(wk) >= min_per
            jr["week"] = {"assets": len(wk), "verdict": "verified" if ok else ("unverified" if asset_errs else "failed"),
                          "why": "" if ok else ("; ".join(asset_errs) or f"expected {min_per}+ in the window, found 0")}
        if asset_errs:
            jr["notes"] += asset_errs
        results[job] = jr
    return results


def summarize(results: dict, window_days: list[dt.date]) -> dict:
    s = {"verified": [], "failed": [], "unverified": [], "liveness_ok": [], "liveness_failed": [], "other": []}
    for job, r in results.items():
        verdicts = [v["verdict"] for v in r["days"].values()] + ([r["week"]["verdict"]] if r.get("week") else [])
        if r["tier"] in ("retired", "not_loaded"):
            s["other"].append(job)
        elif "failed" in verdicts:
            (s["failed"] if r["tier"] == "asset" else s["liveness_failed"]).append(job)
        elif r["tier"] == "asset" and "verified" in verdicts:
            s["verified"].append(job)
        elif r["tier"] == "asset":
            s["unverified"].append(job)
        elif "liveness_ok" in verdicts:
            s["liveness_ok"].append(job)
        else:
            s["other"].append(job)
    return s


def fail_lines(results: dict) -> list[str]:
    lines = []
    for job, r in sorted(results.items()):
        bad = [(d, v) for d, v in sorted(r["days"].items()) if v["verdict"] == "failed"]
        if r.get("week", {}).get("verdict") == "failed":
            bad.append(("week", r["week"]))
        if bad:
            days = ", ".join(dt.date.fromisoformat(d).strftime("%a %b %-d") if d != "week" else "this week" for d, _ in bad)
            why = bad[-1][1]["why"]
            if all(v.get("already_alerted") is True for _, v in bad):
                why += " [run-cron already alerted]"
            else:
                why += " [SILENT: nobody was told]"
            if "No eligible backend" in why:
                why += " (all model backends were at capacity, so the run was skipped)"
            lines.append(f"- **{job}** ({r.get('what') or r['class']}): {why} [{days}]")
    return lines


def write_report(results: dict, window_days: list[dt.date], mode: str) -> None:
    s = summarize(results, window_days)
    span = f"{window_days[0].strftime('%b %-d')} to {window_days[-1].strftime('%b %-d, %Y')}"
    out = ["---", "tags: [Reference, automations, end-asset-check]", f"date: {now_et().date().isoformat()}", "---", "",
           "# End Asset Check: Latest Report", "",
           f"Run {now_et().strftime('%b %-d, %Y %-I:%M %p ET')} ({mode}), window {span}. Script: "
           "`x_System/Assistant/scripts/end_asset_check.py`; declarations: `x_System/Assistant/scripts/end-assets.json`. "
           "Verified means the real output was read at its destination. Liveness means only that the job ran and its own "
           "log did not say it did nothing; that is weaker and never counted as verified.", "",
           f"**Verified at the end asset:** {len(s['verified'])} jobs. **Failed at the end asset:** {len(s['failed'])}. "
           f"**Asset unreadable:** {len(s['unverified'])}. **Liveness failed:** {len(s['liveness_failed'])}. "
           f"**Liveness only, passing:** {len(s['liveness_ok'])}. **Not loaded, retired or no schedule:** {len(s['other'])}.", "",
           "## Failures", ""]
    out += fail_lines(results) or ["None."]
    out += ["", "## Verified at the end asset", ""]
    for j in sorted(s["verified"]):
        r = results[j]
        n = sum(v.get("assets", 0) for v in r["days"].values()) + (r.get("week", {}).get("assets", 0))
        out.append(f"- {j}: {r.get('what')} ({n} found in window)")
    out += ["", "## Asset unreadable (not a pass)", ""]
    for j in sorted(s["unverified"]):
        out.append(f"- {j}: {'; '.join(results[j].get('notes') or ['no output in window and none due'])[:200]}")
    out += ["", "## Liveness only (no end asset declared yet)", "", ", ".join(sorted(s["liveness_ok"])) or "None.", ""]
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text("\n".join(out) + "\n")


def append_ledger(results: dict, mode: str) -> None:
    stamp = now_et().isoformat(timespec="seconds")
    with open(LEDGER, "a") as fh:
        for job, r in results.items():
            for d, v in r["days"].items():
                if v["verdict"] in ("not_due",):
                    continue
                fh.write(json.dumps({"checked_at": stamp, "mode": mode, "job": job, "day": d, "tier": r["tier"],
                                     "verdict": v["verdict"], "why": v.get("why", ""), "runs": v.get("runs", 0),
                                     "assets": v.get("assets"), "refs": v.get("refs", [])}) + "\n")


def alert_new(results: dict) -> str:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    os.chmod(STATE_DIR, 0o700)
    sp = STATE_DIR / "alerted.json"
    try:
        seen = json.loads(sp.read_text())
    except Exception:
        seen = {}
    fresh = []
    for job, r in results.items():
        for d, v in r["days"].items():
            if v["verdict"] == "failed" and not v.get("already_alerted"):
                key = f"{job}|{d}"
                if key not in seen:
                    fresh.append((job, d, v, r))
                    seen[key] = now_et().isoformat(timespec="seconds")
        if r.get("week", {}).get("verdict") == "failed":
            key = f"{job}|week-{now_et().date().isocalendar()[1]:02d}|{now_et().date().isoformat()[:4]}"
            if key not in seen:
                fresh.append((job, now_et().date().isoformat(), r["week"], r))
                seen[key] = now_et().isoformat(timespec="seconds")
    cutoff = (now_et().date() - dt.timedelta(days=21)).isoformat()
    seen = {k: v for k, v in seen.items() if k.split("|")[1] >= cutoff or k.split("|")[1].startswith("week-")}
    if not fresh:
        sp.write_text(json.dumps(seen, indent=1))
        return "no new misses"
    lines = [":warning: **End asset check: a job's real output did not land**",
             "These jobs ran (or should have) but the place their output goes does not show it. Exit codes said fine."]
    for job, d, v, r in fresh[:15]:
        lines.append(f"- **{job}** ({r.get('what') or r['class']}), {dt.date.fromisoformat(d).strftime('%a %b %-d')}: {v['why']}")
    if len(fresh) > 15:
        lines.append(f"- and {len(fresh) - 15} more in the report")
    lines.append("Full list: Atlas/Reference/End Asset Check - Latest Report.md")
    try:
        p = subprocess.run([sys.executable, str(SEND_MSG), "--channel-id", "errors", "--message", "\n".join(lines)],
                           capture_output=True, text=True, timeout=120)
        ok = p.returncode == 0
    except Exception:
        ok = False
    if ok:
        sp.write_text(json.dumps(seen, indent=1))
        return f"alerted {len(fresh)} new misses"
    return "alert post FAILED"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--no-alert", action="store_true")
    rp = sub.add_parser("replay")
    rp.add_argument("--days", type=int, default=7)
    j = sub.add_parser("job")
    j.add_argument("name")
    j.add_argument("--days", type=int, default=7)
    sub.add_parser("inventory")
    a = ap.parse_args(argv)
    today = now_et().date()
    if a.cmd == "inventory":
        decl = load_decl()["jobs"]
        names = sorted(set(decl) | set(plist_inventory()) | set(job_notes()))
        for n in names:
            d = decl.get(n, {})
            print(f"{n:50} {d.get('class', '-'):14} {'asset' if any(c['kind'] in ASSET_KINDS for c in d.get('checks', [])) else 'liveness'}")
        print(len(names), "jobs")
        return 0
    if a.cmd == "job":
        days = [today - dt.timedelta(days=i) for i in range(a.days - 1, -1, -1)]
        res = judge(days, alert=False, only=a.name)
        print(json.dumps(res.get(a.name, {"error": "unknown job"}), indent=1, default=str))
        return 0
    if a.cmd == "replay":
        days = [today - dt.timedelta(days=i) for i in range(a.days, 0, -1)]  # completed days only
        res = judge(days, alert=False)
        write_report(res, days, f"replay of {a.days} completed days")
        append_ledger(res, "replay")
        s = summarize(res, days)
        print(json.dumps({k: (sorted(v) if k in ("failed", "liveness_failed", "unverified") else len(v)) for k, v in s.items()}, indent=1))
        return 0
    days = [today - dt.timedelta(days=1)]
    res = judge(days, alert=not a.no_alert)
    write_report(res, days, "daily")
    append_ledger(res, "daily")
    msg = "alerts off" if a.no_alert else alert_new(res)
    s = summarize(res, days)
    print(json.dumps({"alert": msg, **{k: len(v) for k, v in s.items()}}))
    return 1 if msg == "alert post FAILED" else 0


if __name__ == "__main__":
    sys.exit(main())
