"""Local, host-specific Ultra observations. Never authorizes provider calls."""
from contextlib import closing
import argparse
import json
import re
import sqlite3
from pathlib import Path

POOLS = {"notebook-audio":"outputs", "notebook-video":"outputs", "notebook-research":"queries",
         "media":"shared credits", "images":"images", "video":"clips", "colab":"compute units"}
OUTCOMES = ("accepted", "rejected", "blocked", "pending")
WEEK = 7*86400

def report(db, now):
    result = {}
    for pool, unit in POOLS.items():
        latest = db.execute("SELECT at, balance, reset FROM events WHERE pool=? AND balance IS NOT NULL ORDER BY at DESC,rowid DESC LIMIT 1", (pool,)).fetchone()
        counts = dict(db.execute("SELECT outcome,count(*) FROM events WHERE pool=? AND at BETWEEN ? AND ? GROUP BY outcome", (pool, now-WEEK, now)))
        fresh = latest and 0 <= now-latest[0] < 1800 and (latest[2] is None or latest[2] > now)
        result[pool] = dict(unit=unit, observed_epoch=latest[0] if latest else None,
            remaining=latest[1] if fresh else None, reset_epoch=latest[2] if latest else None,
            last_7_days=counts)
    return result

def run(root, args, now):
    path = Path(root) / "ultra.sqlite3"
    if args.event:
        if not args.pool or not args.outcome or not re.fullmatch('[a-f0-9]{16,64}', args.event):
            raise ValueError("supply pool, outcome and opaque hex event ID")
        if args.remaining is not None and not 0 <= args.remaining < 1e9:
            raise ValueError("invalid balance")
        if args.reset is not None and (args.remaining is None or args.reset <= now):
            raise ValueError("reset requires balance and future epoch")
        path.parent.mkdir(exist_ok=True, parents=True)
    elif any(getattr(args, k, None) is not None for k in ("pool","outcome","remaining","reset")):
        raise ValueError("missing event ID")
    target = path if args.event else (path.as_uri()+"?mode=ro" if path.exists() else ":memory:")
    with closing(sqlite3.connect(target, uri=True, timeout=15)) as db, db:
        db.execute("PRAGMA busy_timeout=15000")
        has_events = bool(db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='events'").fetchone())
        if args.event or not path.exists():
            if args.event and str(db.execute("PRAGMA journal_mode").fetchone()[0]).lower() != "wal":
                db.execute("PRAGMA journal_mode=WAL")
            if not has_events:
                db.execute("CREATE TABLE IF NOT EXISTS events(id TEXT PRIMARY KEY, at INTEGER, pool TEXT, outcome TEXT, balance REAL, reset INTEGER)")
        if args.event:
            values = (args.pool,args.outcome,args.remaining,args.reset)
            db.execute("INSERT OR IGNORE INTO events VALUES(?,?,?,?,?,?)", (args.event,now,*values))
            if db.execute("SELECT pool,outcome,balance,reset FROM events WHERE id=?", (args.event,)).fetchone() != values:
                raise ValueError("conflicting event ID")
        return report(db, now)

def parser(sub):
    p = sub.add_parser("ultra", help="Local observations only, never dispatch or spend")
    p.add_argument("--event")
    p.add_argument("--pool", choices=POOLS)
    p.add_argument("--outcome", choices=OUTCOMES)
    p.add_argument("--remaining", type=float)
    p.add_argument("--reset", type=int)


def notebook_capacity():
    """Read the personal profile only. Never infer Flow, overage or Colab access."""
    import os, subprocess, shutil
    from datetime import datetime, timezone
    unknown = {"status":"unverified", "windows":{}, "actions":{}}
    if any(os.getenv(k) for k in ("NOTEBOOKLM_AUTH_JSON","NOTEBOOKLM_HOME","NOTEBOOKLM_STORAGE_PATH")):
        return unknown
    def read(*args):
        cli = shutil.which("notebooklm") or "/opt/homebrew/bin/notebooklm"
        return json.loads(subprocess.run([cli,*args,"--json"], capture_output=True,
                          timeout=12, check=True, text=True).stdout)
    try:
        p, = [p for p in read("profile","list")["profiles"] if p["name"] == "default"]
        if p["authenticated"] is not True or p["account"] != "you@personal.example":
            return unknown
        d = read("-p","default","usage")
        windows = {}
        for row in d["windows"]:
            kind, pct = row["kind"], row["remaining_percent"]
            reset = datetime.fromisoformat(row["resets_at"])
            if (kind in windows or type(pct) not in (int,float) or not 0 <= pct <= 100
                    or reset <= datetime.now(timezone.utc)):
                return unknown
            windows[kind] = {"left":pct, "reset":int(reset.timestamp())}
        if set(windows) != {"five_hour","weekly"}:
            return unknown
        left = min(w["left"] for w in windows.values())
        ready = (d["enabled"] is True and d["available"] is True and d["is_exhausted"] is False
                 and d["status"] == "ready" and left > 0)
        actions = {}
        for row in d["actions"]:
            k = row["kind"]
            if k in ("video_overview","audio_overview","infographic","slides","reports",
                     "fast_research","deep_research","qna","nos_image_generation","breakdowns_video"):
                if k in actions:
                    return unknown
                cost = row.get("estimated_cost_percent")
                actions[k] = ready and row.get("has_sufficient_quota") is True and (
                    cost is None or type(cost) in (float,int) and 0 <= cost <= left)
        return {"status":"ready" if ready else "hold", "windows":windows, "actions":actions}
    except (OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError, subprocess.SubprocessError):
        return unknown


def google_media(router):
    """Inspect native tools with an empty input stream, never sending a prompt."""
    import subprocess, tempfile
    unknown = {"status":"unverified", "image_allowance":None, "video_allowance":None}
    try:
        reg = router.load_registry()
        acct = reg["accounts"]["antigravity"]
        if (router.disabled(reg) or acct.get("enabled") is not True or
                acct.get("email") != "you@personal.example" or acct.get("launcher") != "agy"
                or acct.get("plan") != "Google AI Ultra" or router.cooling("antigravity")
                or not router.signed_in(acct)):
            return unknown
        cmd, env, _ = router.build_cmd(acct, "")
        if (cmd[-2] != "-p" or "--no-server" not in cmd or
                json.loads(cmd[cmd.index("--settings")+1]).get("useG1Credits") is not False):
            return unknown
        args = cmd[:-2] + ["--input-format","stream-json","--output-format","stream-json","-p",""]
        with tempfile.TemporaryDirectory() as tmp:
            p = subprocess.run(args, cwd=tmp, env=env, input="", text=True,
                               capture_output=True, check=True, timeout=20)
        init, = [json.loads(line)["init"] for line in p.stdout.splitlines() if line.strip()]
        if init["model"] != acct["model"] or init["permission_mode"] != "request-review":
            return unknown
        tools = init["tools"]
        if not isinstance(tools, list) or not all(isinstance(k,str) for k in tools):
            return unknown
        return dict(unknown, status="inspected", image_tool="generate_image" in tools,
                    video_tool="generate_video" in tools, extra_credits=False)
    except (OSError, subprocess.SubprocessError, TypeError, KeyError, ValueError, IndexError, AttributeError):
        return unknown
