#!/usr/bin/env python3
"""Push gate: one push is one decision (P0 rule).

Keep push notifications concise and easy to scan.
Avoid repeated notifications and long blocks of
text. Make the requested action clear even when the owner has little time
to act on them.

A push is a message a recurring job posts to Owner asking them to do something.
This gate is the only way a gated job may post one. It checks two things:

1. Shape (lint): one action, one version, one link, readable and actionable in under
   30 seconds. Hard caps below. Fails on lettered options ("version D", "A:"),
   references to earlier messages ("from the noon message"), more than one action,
   more than one copy block, and "Next tick" / "New this tick" sections.
2. Pile-up (state): at most two pushes per Eastern day per job, at least four hours
   apart, and the second one only REPLACES the first's ask. A push whose deadline
   has already passed is refused. When the previous ask is still undone, a new push
   for the same action is refused that day; on a later day the reminder must be a
   single line.

Usage:
  push_gate.py check --file MSG.txt
  push_gate.py post --job launch-ticker --channel CHANNEL_ID --file MSG.txt \
      --action-key "x-quote-post-day2" [--deadline "2026-12-15 10:00 AM"] \
      [--prev-done-evidence URL] [--supersedes]
      [--mention] [--job-output status] [--dry-run]
      (--mention pings Owner; --job-output passes the delivery receipt through;
       --dry-run runs every check, posts nothing and saves nothing)
  push_gate.py room --job daily-nudge
      (is there room for a push right now? run it before building anything)
  push_gate.py quiet --job midday-ping --reason "nothing new needs them"
      (the no-news outcome: posts nothing, and the run still counts as a success)
  push_gate.py mark-done --job launch-ticker --evidence URL
  push_gate.py withdraw --job launch-ticker --action-key KEY --reason "plain words"
      (the ask was wrong: closes it and refuses every later push with that key)
  push_gate.py replay FILE [FILE ...]      (lint only, prints the verdict per file)

Exit codes: 0 ok/posted/quiet, 2 shape failure, 4 pile-up refusal (post nothing), 5 send error.
Exit 4 is a normal end for a run, never a failure: it is recorded as quiet by itself.
A failed run is different: it still alerts #errors, which this gate never touches.
send_message.py refuses any post from a gated job (JOB_NAME in GATED_JOBS) that did not
come through this script (it checks PUSH_GATE_TOKEN == sha256 of the exact message).
"""
from __future__ import annotations
import os as _os
_HARNESS = _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))      # this folder, wherever it is
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(next(p for p in _Path(__file__).resolve().parents if (p / "x_System").is_dir()) / "x_System/Scripts"))
import owner_settings as _owner_settings      # the owner's time zone (owner.yaml), read each time this runs

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

ET = ZoneInfo(_owner_settings.time_zone())
VAULT = next((p for p in Path(__file__).resolve().parents if (p / "x_System").is_dir()), Path(_HARNESS))      # this folder, wherever it is
STATE_DIR = VAULT / "x_System/Assistant/state/push-gate"
SEND = VAULT / "x_System/Scripts/notify.py"

# Jobs that must post through this gate. Add a job here when it adopts the gate.
GATED_JOBS = {"launch-ticker", "midday-ping", "evening-recap", "daily-nudge",
              "personal-admin-followup", "cfo-daily", "personal-cfo", "personal-cfo-connect",
              "product-bible-pulse"}

MENTION = "<@OWNER_USER_ID> "  # pings Owner

# Caps, from the owner's need for short messages ("only a small amount of time ... not enough
# time to read all of it") and the scannable rule ("a few short lines, at most about
# six, under 600 characters"). The copy block is what they paste, so it is capped apart.
MAX_INTRO_CHARS = 300        # everything outside the copy block
MAX_INTRO_LINES = 4          # non-empty lines outside the copy block
MAX_BLOCK_CHARS = 700        # the one text they copy
MAX_TOTAL_CHARS = 1100
MAX_LINKS_OUTSIDE = 2        # the action link, plus at most one Launch Board line
MAX_PUSHES_PER_DAY = 2
MIN_GAP_HOURS = 4

SEPARATOR = re.compile(r"^\s*(```|[\u2501\u2500\u2014=_-]{6,})\s*$")
LINK = re.compile(r"https?://\S+")

LETTERED = [
    re.compile(r"\b(version|option|variant|draft)\s+[A-Z]\b"),
    re.compile(r"^\s*\**\s*[A-Z]\s*(\([^)]*\))?\s*[:.)]\**\s", re.M),
    re.compile(r"\b(two|three|four|2|3|4)\s+(versions|options|variations|drafts)\b", re.I),
    re.compile(r"\bpick one\b", re.I),
    re.compile(r"\b(second|another|other) version\b", re.I),
]
BACKREF = [
    re.compile(r"\bfrom the (morning|noon|afternoon|evening|earlier|last|previous|\d{1,2}(:\d\d)?\s*(AM|PM)) "
               r"(message|push|post|tick|update)\b", re.I),
    re.compile(r"\b(earlier|previous|last) (message|push|tick|update)\b", re.I),
    re.compile(r"\b(see|in|from) (the message )?above\b", re.I),
    re.compile(r"\bas (I|we) (said|posted|mentioned)\b", re.I),
]
SECTIONS = [
    re.compile(r"\bnext tick\b", re.I),
    re.compile(r"\bnew this tick\b", re.I),
    re.compile(r"\byour moves\b", re.I),
]
NUMBERED_ITEM = re.compile(r"^\s*\**\s*\d+[.)]\s", re.M)


def split_blocks(message: str) -> tuple[str, list[str]]:
    """Return (text outside copy blocks, [copy blocks])."""
    outside, blocks, cur, inside = [], [], [], False
    for line in message.splitlines():
        if SEPARATOR.match(line):
            if inside:
                blocks.append("\n".join(cur).strip())
                cur = []
            inside = not inside
            continue
        (cur if inside else outside).append(line)
    if inside and cur:  # unclosed block counts as outside text
        outside.extend(cur)
    return "\n".join(outside), blocks


def lint(message: str) -> list[str]:
    problems: list[str] = []
    outside, blocks = split_blocks(message)
    if "\u2014" in message:
        problems.append("contains an em dash")
    if len(message) > MAX_TOTAL_CHARS:
        problems.append(f"too long: {len(message)} characters, cap {MAX_TOTAL_CHARS}")
    intro_chars = len(LINK.sub("", outside).strip())
    if intro_chars > MAX_INTRO_CHARS:
        problems.append(f"too much to read outside the copy block: {intro_chars} characters, cap {MAX_INTRO_CHARS}")
    lines = [ln for ln in outside.splitlines() if ln.strip()]
    if len(lines) > MAX_INTRO_LINES:
        problems.append(f"too many lines outside the copy block: {len(lines)}, cap {MAX_INTRO_LINES}")
    if len(blocks) > 1:
        problems.append(f"{len(blocks)} copy blocks: one version only")
    for b in blocks:
        if len(b) > MAX_BLOCK_CHARS:
            problems.append(f"copy block {len(b)} characters, cap {MAX_BLOCK_CHARS}")
    links_out = LINK.findall(outside)
    if len(links_out) > MAX_LINKS_OUTSIDE:
        problems.append(f"{len(links_out)} links outside the copy block: one action link (plus one board line) only")
    if len(NUMBERED_ITEM.findall(outside)) >= 2:
        problems.append("more than one numbered action: one action only")
    for rx in LETTERED:
        m = rx.search(outside)
        if m:
            problems.append(f"lettered or multiple options: '{m.group(0).strip()}'")
            break
    for rx in BACKREF:
        m = rx.search(message)
        if m:
            problems.append(f"refers to an earlier message: '{m.group(0).strip()}'")
            break
    for rx in SECTIONS:
        m = rx.search(message)
        if m:
            problems.append(f"report section, not a push: '{m.group(0).strip()}'")
    return problems


def _state_path(job: str) -> Path:
    return STATE_DIR / f"{job}.json"


def load_state(job: str) -> dict:
    p = _state_path(job)
    if p.exists():
        try:
            return json.loads(p.read_text())
        except Exception:  # noqa: BLE001
            return {"pushes": []}
    return {"pushes": []}


def save_state(job: str, state: dict) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    state["pushes"] = state.get("pushes", [])[-50:]
    _state_path(job).write_text(json.dumps(state, indent=2) + "\n")


def parse_deadline(s: str) -> dt.datetime:
    for fmt in ("%Y-%m-%d %I:%M %p", "%Y-%m-%d %H:%M"):
        try:
            return dt.datetime.strptime(s.strip(), fmt).replace(tzinfo=ET)
        except ValueError:
            continue
    raise ValueError(f"deadline not understood: {s!r} (use 'YYYY-MM-DD h:mm AM')")


def room_problems(state: dict, now: dt.datetime) -> list[str]:
    """The daily cap and the gap: is any push allowed right now?"""
    problems: list[str] = []
    todays = [p for p in state.get("pushes", []) if p.get("day") == now.date().isoformat()]
    if len(todays) >= MAX_PUSHES_PER_DAY:
        problems.append(f"already {len(todays)} pushes today: post nothing")
    if todays:
        gap = (now - dt.datetime.fromisoformat(todays[-1]["posted_at"])).total_seconds() / 3600
        if gap < MIN_GAP_HOURS:
            problems.append(f"last push was {gap:.1f} hours ago, minimum {MIN_GAP_HOURS}: post nothing")
    return problems


def record_quiet(job: str, reason: str) -> bool:
    """Tell the job ledger this run ended with nothing to say, so a contract that
    expects a post does not read the silence as a failure. Only the running job's own
    attempt is marked, and only when its contract allows a quiet end."""
    attempt = os.environ.get("JOB_ATTEMPT_ID")
    if not attempt or os.environ.get("JOB_NAME") != job:
        return False
    try:
        sys.path.insert(0, str(VAULT / "x_System/Assistant/scripts"))
        import job_outcome
        return job_outcome.Ledger(require_existing=True).record_quiet(attempt, reason)
    except Exception as exc:  # noqa: BLE001
        print(f"quiet outcome not recorded in the job ledger: {type(exc).__name__}: {exc}", file=sys.stderr)
        return False


def pileup(state: dict, action_key: str, message: str, now: dt.datetime,
           supersedes: bool, prev_done_evidence: str | None, deadline: str | None) -> list[str]:
    problems: list[str] = []
    if deadline:
        if parse_deadline(deadline) <= now:
            problems.append(f"deadline {deadline} ET has passed: never push a passed deadline")
    pushes = state.get("pushes", [])
    last = pushes[-1] if pushes else None
    today = now.date().isoformat()
    if prev_done_evidence and last:
        last["done"] = True
        last["done_evidence"] = prev_done_evidence
    withdrawn = state.get("withdrawn_keys", {})
    if action_key in withdrawn:
        problems.append(f"ask '{action_key}' was withdrawn ({withdrawn[action_key].get('reason')}): never push it again")
    problems += room_problems(state, now)
    if last and not last.get("done") and not last.get("withdrawn"):
        if last.get("day") == today:
            if last.get("action_key") == action_key:
                problems.append("same ask is still undone from earlier today: post nothing")
            elif not supersedes:
                problems.append("earlier ask is still undone: a new push must replace it (--supersedes), never add to it")
        elif last.get("action_key") == action_key:
            outside, blocks = split_blocks(message)
            if blocks or len([ln for ln in outside.splitlines() if ln.strip()]) > 1:
                problems.append("reminder for an undone ask must be one line, no new versions")
    return problems


def cmd_post(a) -> int:
    running = os.environ.get("JOB_NAME", "")
    if running in GATED_JOBS and running != a.job:
        print(f"PUSH REFUSED: this run is {running}, it cannot use {a.job}'s pushes", file=sys.stderr)
        return 2
    message = Path(a.file).read_text().strip()
    problems = lint(message)
    if problems:
        print("PUSH REFUSED (shape):\n- " + "\n- ".join(problems), file=sys.stderr)
        return 2
    now = dt.datetime.now(ET)
    state = load_state(a.job)
    problems = pileup(state, a.action_key, message, now, a.supersedes, a.prev_done_evidence, a.deadline)
    if problems:
        if not a.dry_run:
            save_state(a.job, state)  # keeps a done mark from --prev-done-evidence
            record_quiet(a.job, problems[0])
        print("PUSH REFUSED (pile-up), post nothing:\n- " + "\n- ".join(problems), file=sys.stderr)
        return 4
    if a.mention:
        message = MENTION + message
    if a.dry_run:
        print(f"DRY RUN, nothing posted or saved. Would post to {a.channel}:\n{message}")
        return 0
    env = dict(os.environ)
    env["PUSH_GATE_TOKEN"] = hashlib.sha256(message.encode()).hexdigest()
    cmd = [sys.executable, str(SEND), "--channel-id", a.channel, "--message", message]
    if a.job_output and os.environ.get("JOB_ATTEMPT_ID"):
        cmd += ["--job-output", a.job_output]
    r = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=120)
    sys.stdout.write(r.stdout)
    sys.stderr.write(r.stderr)
    if r.returncode != 0:
        return 5
    if a.supersedes and state.get("pushes"):
        state["pushes"][-1]["superseded"] = True
    state.setdefault("pushes", []).append({
        "day": now.date().isoformat(), "posted_at": now.isoformat(timespec="seconds"),
        "action_key": a.action_key, "deadline": a.deadline, "done": False,
        "sha": env["PUSH_GATE_TOKEN"][:12],
    })
    save_state(a.job, state)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check"); c.add_argument("--file", required=True)
    p = sub.add_parser("post")
    p.add_argument("--job", required=True); p.add_argument("--channel", required=True)
    p.add_argument("--file", required=True); p.add_argument("--action-key", required=True)
    p.add_argument("--deadline"); p.add_argument("--prev-done-evidence"); p.add_argument("--supersedes", action="store_true")
    p.add_argument("--mention", action="store_true"); p.add_argument("--dry-run", action="store_true")
    p.add_argument("--job-output", choices=["status"])
    m = sub.add_parser("room"); m.add_argument("--job", required=True)
    q = sub.add_parser("quiet"); q.add_argument("--job", required=True); q.add_argument("--reason", required=True)
    d = sub.add_parser("mark-done"); d.add_argument("--job", required=True); d.add_argument("--evidence", required=True)
    r = sub.add_parser("replay"); r.add_argument("files", nargs="+")
    w = sub.add_parser("withdraw"); w.add_argument("--job", required=True)
    w.add_argument("--action-key", required=True); w.add_argument("--reason", required=True)
    a = ap.parse_args()
    if a.cmd == "check":
        probs = lint(Path(a.file).read_text())
        print("PASS" if not probs else "FAIL\n- " + "\n- ".join(probs))
        return 0 if not probs else 2
    if a.cmd == "replay":
        worst = 0
        for f in a.files:
            probs = lint(Path(f).read_text())
            print(f"{Path(f).name}: " + ("PASS" if not probs else "FAIL: " + "; ".join(probs)))
            worst = worst or (2 if probs else 0)
        return worst
    if a.cmd == "room":
        probs = room_problems(load_state(a.job), dt.datetime.now(ET))
        print("ROOM" if not probs else "NO ROOM\n- " + "\n- ".join(probs))
        return 0 if not probs else 4
    if a.cmd == "quiet":
        st = load_state(a.job)
        st["quiet"] = (st.get("quiet", []) + [{"at": dt.datetime.now(ET).isoformat(timespec="seconds"),
                                               "reason": a.reason}])[-50:]
        save_state(a.job, st)
        record_quiet(a.job, a.reason)
        print(f"QUIET: {a.job} posted nothing ({a.reason}). The run is complete.")
        return 0
    if a.cmd == "mark-done":
        st = load_state(a.job)
        if st.get("pushes"):
            st["pushes"][-1]["done"] = True
            st["pushes"][-1]["done_evidence"] = a.evidence
            save_state(a.job, st)
        return 0
    if a.cmd == "withdraw":
        st = load_state(a.job)
        when = dt.datetime.now(ET).isoformat(timespec="seconds")
        st.setdefault("withdrawn_keys", {})[a.action_key] = {"reason": a.reason, "at": when}
        for p in st.get("pushes", []):
            if p.get("action_key") == a.action_key:
                p["withdrawn"] = True
        save_state(a.job, st)
        return 0
    return cmd_post(a)


if __name__ == "__main__":
    sys.exit(main())
