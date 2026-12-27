#!/usr/bin/env python3
"""Watch one submitted EIN Presswire release until the wire distributes or rejects it.

Read-only against EIN (login, read /press-releases, never submit, edit or delete).
Each run:
  1. reads the release row for --release-id on the authenticated dashboard;
  2. writes ein_status (and ein_public_url once distributed) into the task note;
  3. on a terminal status posts ONE line to the Discord thread and stops itself:
     - Distributed: only after the public article URL loads HTTP 200 and shows the
       exact headline. Then the task note is closed (moved to Tasks/Completed) and
       a Press Release Log row is appended.
     - Any status other than Under Review / Distributed / Draft (declined, changes
       requested, on hold): posts the exact status text, which needs Owner. Nothing
       is changed at EIN.
  4. gives up after --max-hours with one line saying it is still under review,
     so the daily ping takes over.

State lives in x_System/Assistant/state/ein-watch-<release_id>.json so a terminal
post is never repeated. Runs from run-cron.sh via a LaunchAgent; on a terminal
state it boots out its own LaunchAgent label (--label).

Usage:
  ein_release_watch.py --release-id 1234567 --title "..." --task-file PATH
      --thread-id 100000000008591931 [--label com.harness.ein-watch-1234567]
      [--max-hours 48] [--dry-run]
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
import pathlib
import re
import subprocess
import sys
import urllib.request
from zoneinfo import ZoneInfo

VAULT = pathlib.Path(__file__).resolve().parents[5]
ET = ZoneInfo(_owner_settings.time_zone())
GET_SECRET = VAULT / "x_System/Scripts/get-secret.sh"
SEND = VAULT / "x_System/Scripts/notify.py"
LOG = VAULT / "Efforts/YourCompany/Marketing/Press Release Log.md"
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36")
PENDING = ("under review", "draft", "scheduled", "pending")


def sec(name: str) -> str:
    return subprocess.run([str(GET_SECRET), name], capture_output=True, text=True,
                          check=True).stdout.strip()


def now_et() -> dt.datetime:
    return dt.datetime.now(ET)


def fmt(t: dt.datetime) -> str:
    return t.strftime("%b %-d, %-I:%M %p ET")


def read_row(release_id: str, title: str) -> dict:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        exe = os.environ.get("EIN_CHROMIUM_PATH")
        if not exe:
            c = sorted(glob.glob(os.path.expanduser(
                "~/Library/Caches/ms-playwright/chromium_headless_shell-*/"
                "chrome-headless-shell-mac-arm64/chrome-headless-shell")))
            exe = c[-1] if c else None
        br = (p.chromium.launch(executable_path=exe, headless=True) if exe
              else p.chromium.launch(channel="chrome", headless=True))
        pg = br.new_context(user_agent=UA, viewport={"width": 1440, "height": 1200}).new_page()
        pg.set_default_timeout(60000)
        pg.goto("https://www.einpresswire.com/login-email", wait_until="domcontentloaded")
        pg.fill("#login", sec("einpresswire-email"))
        pg.fill("#password", sec("einpresswire-password"))
        pg.query_selector("#password").evaluate_handle(
            "e=>e.closest('form')").as_element().evaluate("f=>f.submit()")
        pg.wait_for_timeout(3000)
        pg.goto("https://www.einpresswire.com/press-releases", wait_until="domcontentloaded")
        pg.wait_for_timeout(3000)
        rows = pg.eval_on_selector_all(
            "tr",
            "rs=>rs.map(r=>({text:r.innerText, cells:Array.from(r.cells).map(c=>c.innerText.trim()),"
            " hrefs:Array.from(r.querySelectorAll('a')).map(a=>a.href),"
            " copy:Array.from(r.querySelectorAll('[data-clipboard-text],[data-url],[data-link]'))"
            ".map(e=>e.getAttribute('data-clipboard-text')||e.getAttribute('data-url')||e.getAttribute('data-link'))}))")
        br.close()
    for r in rows:
        if any(release_id in h for h in r["hrefs"]) or (title and title in r["text"]):
            status = r["cells"][1] if len(r["cells"]) > 1 else ""
            links = [h for h in r["hrefs"] + [c for c in r["copy"] if c] if "/article/" in h]
            return {"found": True, "status": re.sub(r"\s+", " ", status).strip(),
                    "public_url": links[0] if links else "", "text": r["text"][:600]}
    return {"found": False, "status": "", "public_url": "", "text": ""}


def page_ok(url: str, title: str) -> bool:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=30) as r:
            body = r.read().decode("utf-8", "ignore")
            return r.status == 200 and title.split(",")[0] in body
    except Exception:  # noqa: BLE001
        return False


def set_fm(path: pathlib.Path, fields: dict[str, str]) -> None:
    text = path.read_text()
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if not m:
        return
    head = m.group(1)
    for k, v in fields.items():
        line = f'{k}: "{v}"'
        if re.search(rf"^{k}:.*$", head, re.M):
            head = re.sub(rf"^{k}:.*$", line, head, flags=re.M)
        else:
            head += "\n" + line
    path.write_text("---\n" + head + "\n---\n" + text[m.end():])


def post(thread: str, msg: str, dry: bool) -> None:
    if dry:
        print("WOULD POST:", msg)
        return
    subprocess.run([sys.executable, str(SEND), "--channel-id", thread, "--message", msg], check=True)


def stop_agent(label: str, dry: bool) -> None:
    if not label or dry:
        return
    uid = subprocess.check_output(["id", "-u"]).decode().strip()
    plist = pathlib.Path.home() / "Library/LaunchAgents" / f"{label}.plist"
    if plist.exists():
        plist.replace(plist.with_suffix(f".plist.disabled-{dt.datetime.now():%Y-%m-%d-%H%M%S}-done"))
    subprocess.run(["launchctl", "bootout", f"gui/{uid}/{label}"], check=False)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--release-id", required=True)
    ap.add_argument("--title", required=True)
    ap.add_argument("--task-file", required=True)
    ap.add_argument("--thread-id", required=True)
    ap.add_argument("--label", default="")
    ap.add_argument("--name", default="press release", help="plain name used in posts")
    ap.add_argument("--submitted-at", default="")
    ap.add_argument("--max-hours", type=float, default=48)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    state_p = VAULT / f"x_System/Assistant/state/ein-watch-{a.release_id}.json"
    state = json.loads(state_p.read_text()) if state_p.exists() else {}
    if state.get("terminal"):
        print("already reported:", state["terminal"])
        stop_agent(a.label, a.dry_run)
        return 0
    state.setdefault("started", now_et().isoformat())
    task = pathlib.Path(a.task_file)
    t = now_et()

    row = read_row(a.release_id, a.title)
    print(json.dumps({k: row[k] for k in ("found", "status", "public_url")}))
    if not row["found"]:
        state["last_error"] = f"{fmt(t)}: release row not found on the EIN dashboard"
        state_p.write_text(json.dumps(state, indent=2))
        return 1
    status = row["status"]
    if task.exists() and not a.dry_run:
        set_fm(task, {"ein_status": f"{status} (read {fmt(t)})"})

    low = status.lower()
    if low.startswith("distributed"):
        url = row["public_url"]
        if not url or not page_ok(url, a.title):
            state["last_note"] = f"{fmt(t)}: Distributed but public page not verified yet ({url or 'no link'})"
            state_p.write_text(json.dumps(state, indent=2))
            return 0
        msg = (f"The {a.name} is live on EIN Presswire as of {fmt(t)}: {url}. "
               "Nothing needed from you.")
        post(a.thread_id, msg, a.dry_run)
        if not a.dry_run:
            if task.exists():
                set_fm(task, {"ein_public_url": url, "task_status": "completed",
                              "completed": t.strftime("%Y-%m-%d"), "waiting_on": "", "ball_with": "",
                              "next_action": "Done. Distributed and verified live."})
                done, n = VAULT / "Efforts/Tasks/Completed" / task.name, 2
                while done.exists():      # an older note with that name stays as it is
                    done = done.with_name(f"{task.stem} ({n}){task.suffix}")
                    n += 1
                task.rename(done)
            with LOG.open("a") as f:
                f.write(f"\n- {t.strftime('%Y-%m-%d')}, EIN release {a.release_id}: {a.title}. "
                        f"Distributed and verified live {fmt(t)} at {url} (HTTP 200, headline present). "
                        "1 prepaid distribution credit used.\n")
        state["terminal"] = f"distributed {url}"
    elif any(low.startswith(s) for s in PENDING):
        started = dt.datetime.fromisoformat(state["started"])
        if (t - started).total_seconds() > a.max_hours * 3600:
            post(a.thread_id, (f"The {a.name} is still \"{status}\" at EIN Presswire "
                               f"as of {fmt(t)}. I stopped the half-hourly check; the 9:05 AM ping keeps "
                               "reading it daily."), a.dry_run)
            state["terminal"] = f"timeout {status}"
    else:
        post(a.thread_id, (f"Needs you: EIN Presswire marked the {a.name} \"{status}\" "
                           f"at {fmt(t)}. I changed nothing. Their note: {row['text'][:300]} "
                           "Dashboard: https://www.einpresswire.com/press-releases"), a.dry_run)
        state["terminal"] = f"status {status}"
    state["last_status"] = f"{status} at {fmt(t)}"
    if not a.dry_run:
        state_p.write_text(json.dumps(state, indent=2))
    if state.get("terminal"):
        stop_agent(a.label, a.dry_run)
    return 0


if __name__ == "__main__":
    sys.exit(main())
