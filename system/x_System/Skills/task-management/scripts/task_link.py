#!/usr/bin/env python3
"""Task link helper for the Tasks Routing Gates Spec.

Makes `Efforts/Tasks/Active` the system of record for sends and jobs.

The send gates call `ensure_send_task()`,
which never refuses (links or creates). `require_active_task()` resolves a `--task` value (task_id
or note path) to a note in `Efforts/Tasks/Active/` whose `task_status` is
active, running, waiting or blocked, and fails closed otherwise.
`log_send()` appends the post-send line to the note's `## Log`.

Fix 2 (jobs): `job-open` / `job-close` create or update one reusable running
note per recurring job; `check-stale` is the daily check for notes left
`running` more than 12 hours and job-tag commits with no matching log line.

CLI:
  task_link.py check --task <ref>
  task_link.py create --title T --source-link URL [--context C] [--project P]
  task_link.py job-open --job NAME [--owner TAG] [--source-link S] [--next-action A]
  task_link.py job-close --job NAME --code N [--reason R] [--output LINK] [--final completed|idle|active|blocked]
  task_link.py check-stale [--hours 12] [--date YYYY-MM-DD] [--post-errors]

Job notes live in
`Efforts/Tasks/Jobs/`, never in Active. The send gate accepts a real task in
Active, or a job note in Jobs/ only for a send made by that same job (the
running job is $HARNESS_JOB, else $JOB_NAME). The send log line records
`kind task` or `kind job`. A successful run leaves the job note `idle`, a
failure leaves it `blocked`. Until FALLBACK_UNTIL, an old job note still in
Active is accepted (or redirected to Jobs/) and each hit is logged to
x_System/Assistant/logs/task-link-fallback.log; remove the fallback once a
week passes with no hits.

Vault root defaults to this checkout; HARNESS_VAULT overrides (tests).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "x_System/Scripts"))
try:
    import owner_settings as owner
    ZONE, ZONE_LABEL = ZoneInfo(owner.time_zone()), owner.time_label()
except Exception:  # no settings file or no time zone data: this computer's own time
    ZONE, ZONE_LABEL = datetime.now().astimezone().tzinfo, ""
OPEN_STATUSES = ("active", "running", "waiting", "blocked")
JOB_OPEN_STATUSES = ("running", "idle", "active", "blocked")
# One-week fallback for job notes still in Active.
FALLBACK_UNTIL = "2026-11-24"
JOB_PREFIX = "Job - "
EXEMPT_REASONS = ("daily-brief", "task-helper")
# Automation tags documented in CLAUDE.md, plus job-contracts.json job names.
AUTOMATION_TAGS = (
    "call-prep", "nightly-helper", "daily-nudge", "task-helper", "product-crm-audit",
    "product-weekly-summary", "seo-monthly-report", "accountability-coach", "session",
)
# Jobs whose own run would rewrite a note every minute and re-trigger itself.
DEFAULT_NOTE_OFF_JOBS = ("vault-sync",)


class TaskLinkError(Exception):
    pass


def vault_root() -> Path:
    env = os.environ.get("HARNESS_VAULT")
    if env:
        return Path(env).resolve()
    return Path(__file__).resolve().parents[4]


def active_dir() -> Path:
    return vault_root() / "Efforts" / "Tasks" / "Active"


def jobs_dir() -> Path:
    return vault_root() / "Efforts" / "Tasks" / "Jobs"


def running_job() -> str:
    return (os.environ.get("HARNESS_JOB") or os.environ.get("JOB_NAME") or "").strip()


def fallback_active() -> bool:
    return now_et().strftime("%Y-%m-%d") <= FALLBACK_UNTIL


def _log_fallback(what: str) -> None:
    try:
        log = vault_root() / "x_System/Assistant/logs/task-link-fallback.log"
        log.parent.mkdir(parents=True, exist_ok=True)
        with log.open("a", encoding="utf-8") as fh:
            fh.write(f"{et_stamp()} fallback: {what} (job env {running_job() or 'none'})\n")
    except OSError:
        pass


def is_job_note(path: Path) -> bool:
    return path.name.startswith(JOB_PREFIX)


def task_kind(path: Path) -> str:
    return "job" if is_job_note(path) else "task"


def completed_dir() -> Path:
    return vault_root() / "Efforts" / "Tasks" / "Completed"


def now_et() -> datetime:
    return datetime.now(ZONE)


def et_stamp(dt: datetime | None = None) -> str:
    dt = (dt or now_et()).astimezone(ZONE)
    hour = dt.strftime("%I").lstrip("0") or "12"
    return dt.strftime(f"%Y-%m-%d {hour}:%M %p {ZONE_LABEL}").strip()


# ---------- frontmatter ----------

def _split(text: str):
    if not text.startswith("---\n"):
        return None, text
    end = text.find("\n---", 4)
    if end == -1:
        return None, text
    fm = text[4:end]
    rest = text[end + 4:]
    return fm, rest


def read_field(text: str, key: str) -> str:
    fm, _ = _split(text)
    if fm is None:
        return ""
    m = re.search(rf"^{re.escape(key)}:[ \t]*(.*)$", fm, re.M)
    if not m:
        return ""
    return m.group(1).strip().strip("'\"")


def _quote(value: str) -> str:
    if value == "":
        return "''"
    return json.dumps(value, ensure_ascii=False)


def set_fields(text: str, fields: dict) -> str:
    fm, rest = _split(text)
    if fm is None:
        raise TaskLinkError("task note has no frontmatter")
    for key, value in fields.items():
        line = f"{key}: {_quote(str(value))}" if key not in ("task_status",) else f"{key}: {value}"
        pat = re.compile(rf"^{re.escape(key)}:[^\n]*$", re.M)
        if pat.search(fm):
            fm = pat.sub(lambda _m: line, fm, count=1)
        else:
            fm = fm.rstrip("\n") + "\n" + line
    return "---\n" + fm + "\n---" + rest


def append_log_text(text: str, entry: str) -> str:
    entry = entry.rstrip("\n")
    lines = text.split("\n")
    idx = next((i for i, l in enumerate(lines) if l.strip() == "## Log"), None)
    if idx is None:
        body = text.rstrip("\n")
        return body + "\n\n## Log\n\n" + entry + "\n"
    end = len(lines)
    for j in range(idx + 1, len(lines)):
        if lines[j].startswith("## "):
            end = j
            break
    insert_at = end
    while insert_at > idx + 1 and lines[insert_at - 1].strip() == "":
        insert_at -= 1
    new = lines[:insert_at] + [entry] + lines[insert_at:]
    if end < len(lines) and new[insert_at + 1].startswith("## "):
        new.insert(insert_at + 1, "")
    return "\n".join(new)


# ---------- resolution (Fix 1) ----------

def _check_job_owner(p: Path, ref: str) -> Path:
    job = p.stem[len(JOB_PREFIX):]
    if running_job() != job:
        raise TaskLinkError(
            f"job note '{p.name}' satisfies the send gate only for its own job "
            f"(running job: {running_job() or 'none'}); link the real task in "
            f"Efforts/Tasks/Active/ instead: {ref}")
    return p


def _resolve_path(ref: str) -> Path:
    p = Path(ref)
    if not p.is_absolute():
        p = vault_root() / p
    p = p.resolve()
    adir, jdir = active_dir().resolve(), jobs_dir().resolve()
    if p.parent == jdir and is_job_note(p):
        if not p.is_file():
            raise TaskLinkError(f"task note not found: {ref}")
        return _check_job_owner(p, ref)
    if p.parent != adir:
        raise TaskLinkError(f"task note is not in Efforts/Tasks/Active/: {ref}")
    if is_job_note(p):
        moved = jdir / p.name
        if not fallback_active():
            raise TaskLinkError(f"job notes live in Efforts/Tasks/Jobs/ now: {ref}")
        if p.is_file():
            _log_fallback(f"old job note in Active accepted: {p.name}")
            return _check_job_owner(p, ref)
        if moved.is_file():
            _log_fallback(f"Active job path redirected to Jobs/: {p.name}")
            return _check_job_owner(moved, ref)
    if not p.is_file():
        raise TaskLinkError(f"task note not found: {ref}")
    return p


def _match(p: Path, ref: str) -> bool:
    if p.stem == ref:
        return True
    try:
        head = p.read_text(encoding="utf-8", errors="replace")[:4000]
    except OSError:
        return False
    return read_field(head, "task_id") == ref


def resolve_task(ref: str) -> Path:
    ref = (ref or "").strip()
    if not ref:
        raise TaskLinkError("empty task reference")
    if ref.endswith(".md") or "/" in ref:
        return _resolve_path(ref)
    adir, jdir = active_dir(), jobs_dir()
    for p in sorted(adir.glob("*.md")) if adir.is_dir() else []:
        if not is_job_note(p) and _match(p, ref):
            return p
    for p in sorted(jdir.glob(JOB_PREFIX + "*.md")) if jdir.is_dir() else []:
        if _match(p, ref):
            return _check_job_owner(p, ref)
    if fallback_active():
        for p in sorted(adir.glob(JOB_PREFIX + "*.md")) if adir.is_dir() else []:
            if _match(p, ref):
                _log_fallback(f"old job note in Active accepted: {p.name}")
                return _check_job_owner(p, ref)
    raise TaskLinkError(f"no note in Efforts/Tasks/Active/ has task_id or name '{ref}'")


def require_active_task(ref: str) -> Path:
    """Fail closed unless ref is an open task note. Returns its path."""
    hint = ("Pass --task <task_id or Efforts/Tasks/Active/<note>.md> for an open task. "
            "If none exists yet, create it first: "
            "python3 x_System/Skills/task-management/scripts/task_link.py create "
            "--title '<title>' --source-link '<request link>'")
    if not ref:
        raise TaskLinkError("send refused: --task is required (Tasks Routing Gates Spec, Fix 1). " + hint)
    try:
        path = resolve_task(ref)
    except TaskLinkError as exc:
        raise TaskLinkError(f"send refused: {exc}. {hint}") from None
    status = read_field(path.read_text(encoding="utf-8"), "task_status")
    allowed = JOB_OPEN_STATUSES if is_job_note(path) else OPEN_STATUSES
    if status not in allowed:
        raise TaskLinkError(
            f"send refused: task '{ref}' has task_status '{status or 'missing'}', "
            f"needs one of {', '.join(allowed)}. " + hint)
    return path


# ---------- link or create ----------
# When no matching task exists, create a task note
# on the fly instead of blocking the send.
# The task link never refuses a send any
# more. It finds the note the send belongs to (open, snoozed, closed or moved),
# or creates one, and the send proceeds. Every other gate is unchanged.

def _all_task_notes():
    for d in (active_dir(), completed_dir()):
        if d.is_dir():
            for p in d.glob("*.md"):
                if not is_job_note(p):
                    yield p


def _find_anywhere(ref: str):
    """Resolve ref in Active, Completed or Jobs regardless of status."""
    ref = (ref or "").strip()
    if not ref:
        return None
    if ref.endswith(".md") or "/" in ref:
        name = Path(ref).name
        for d in (active_dir(), completed_dir(), jobs_dir()):
            cand = d / name
            if cand.is_file():
                return cand
        stem = Path(name).stem
        ref = stem
    for p in _all_task_notes():
        if _match(p, ref):
            return p
    jd = jobs_dir()
    for p in sorted(jd.glob(JOB_PREFIX + "*.md")) if jd.is_dir() else []:
        if _match(p, ref):
            return p
    return None


def _match_by_context(thread_id: str = "", recipient: str = ""):
    """Best existing note for this conversation: same thread id first, then the
    recipient address. Open notes beat closed ones, newest first."""
    keys = [k for k in (thread_id.strip(),) if len(k) >= 8]
    emails = [e.lower() for e in re.findall(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", recipient or "")]
    hits = []
    for p in _all_task_notes():
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        low = text.lower()
        score = 0
        if any(k.lower() in low for k in keys):
            score = 2
        elif emails and any(e in low for e in emails):
            score = 1
        if not score:
            continue
        is_open = p.parent == active_dir() and read_field(text, "task_status") in OPEN_STATUSES
        hits.append((score, is_open, p.stat().st_mtime, p))
    if not hits:
        return None
    hits.sort(key=lambda h: (h[0], h[1], h[2]), reverse=True)
    return hits[0][3]


def _send_title(channel: str, recipient: str, subject: str) -> str:
    who = (recipient or "").split(",")[0].strip()
    who = re.sub(r"<.*?>", "", who).strip() or who
    what = re.sub(r"^(re|fwd?):\s*", "", (subject or "").strip(), flags=re.I) or "message"
    return f"{channel.capitalize()} to {who} - {_first_line(what, 70)}"


def ensure_send_task(ref: str, *, channel: str = "email", recipient: str = "", subject: str = "",
                     thread_id: str = "", source_link: str = "", project: str = "",
                     create: bool = True) -> dict:
    """Never refuses. Returns {path, how, note}. how is one of: open, relinked
    (named note exists but is snoozed, closed or moved), matched (found by thread
    or recipient), created, or planned (create=False dry run: a note would be
    created at send time). Auto-created notes go straight to Completed with
    auto_created_for_send: true, so they never become a Feed card."""
    if ref:
        try:
            return {"path": require_active_task(ref), "how": "open"}
        except TaskLinkError:
            pass
        found = _find_anywhere(ref)
        if found is not None:
            return {"path": found, "how": "relinked"}
    found = _match_by_context(thread_id, recipient)
    if found is not None:
        return {"path": found, "how": "matched"}
    title = _send_title(channel, recipient, subject)
    if not create:
        return {"path": None, "how": "planned", "title": title}
    src = source_link or (f"https://mail.google.com/mail/#all/{thread_id}" if thread_id
                          else "send gate (no source link given)")
    name = _slug_title(title)
    cdir = completed_dir()
    cdir.mkdir(parents=True, exist_ok=True)
    path = cdir / f"{name}.md"
    n = 2
    while path.exists():
        path = cdir / f"{name} ({n}).md"; n += 1
    today = now_et().strftime("%Y-%m-%d")
    tid = "TH-" + hashlib.sha256(f"{path.name}|{today}".encode()).hexdigest()[:8]
    path.write_text(f"""---
date: {today}
tags:
  - Task
task_status: completed
completed: {today}
priority: P3
owner: '[send-gate]'
next_action: ''
project: {_quote(project)}
source: task-link
source_link: {_quote(src)}
recipient: {_quote(recipient)}
thread_id: {_quote(thread_id)}
auto_created_for_send: true
created_from: task_link.ensure_send_task
task_id: {tid}
---

## What

{title}

## Context

Created automatically when Owner approved this {channel} and no task note
matched it. Sent means handled, so this note is closed and never shows as a
Feed card. Source: {src}

## Log

- {et_stamp()}: task note created automatically for an approved send [send-gate]
""", encoding="utf-8")
    return {"path": path, "how": "created"}


def _first_line(s: str, limit: int = 80) -> str:
    line = next((l.strip() for l in (s or "").splitlines() if l.strip()), "")
    return line if len(line) <= limit else line[: limit - 3] + "..."


def log_send(path: Path, channel: str, recipient: str, summary: str, link: str,
             bot_tag: str, next_action: str = "", waiting_on: str = "") -> str:
    tag = bot_tag.strip("[]") or "unknown"
    entry = (f"- {et_stamp()}: sent {channel} to {recipient}, \"{_first_line(summary)}\", "
             f"{link or 'link unavailable'}, kind {task_kind(path)} [{tag}]")
    text = path.read_text(encoding="utf-8")
    text = append_log_text(text, entry)
    fields = {}
    if next_action:
        fields["next_action"] = next_action
    if waiting_on:
        fields["waiting_on"] = waiting_on
    if fields:
        text = set_fields(text, fields)
    path.write_text(text, encoding="utf-8")
    return entry


def add_gate_args(parser: argparse.ArgumentParser) -> None:
    g = parser.add_mutually_exclusive_group()
    g.add_argument("--task", default="",
                   help="REQUIRED: task_id or Efforts/Tasks/Active/<note>.md for an open task "
                        "(Tasks Routing Gates Spec, Fix 1).")
    g.add_argument("--task-exempt", default="", choices=("",) + EXEMPT_REASONS,
                   help="Spec exemption for task tooling output only (daily brief, task-helper).")
    parser.add_argument("--task-next-action", default="",
                        help="Set next_action on the task note after a successful send.")
    parser.add_argument("--task-waiting-on", default="",
                        help="Set waiting_on on the task note when a reply is expected.")
    parser.add_argument("--task-bot-tag", default=os.environ.get("HARNESS_BOT_TAG", ""),
                        help="Bot or automation tag for the log line (env HARNESS_BOT_TAG).")


# ---------- create (Fix 1 step 3) ----------

def _slug_title(title: str) -> str:
    clean = re.sub(r"[\\/:*?\"<>|#^\[\]]", " ", title)
    return re.sub(r"\s+", " ", clean).strip()[:120]


def create_task(title: str, source_link: str, context: str = "", project: str = "",
                owner: str = "", next_action: str = "", status: str = "active",
                extra_tags=(), task_id: str = "", kind: str = "task") -> Path:
    if not source_link:
        raise TaskLinkError("create needs --source-link (spec Fix 1 step 3)")
    name = _slug_title(title)
    if not name:
        raise TaskLinkError("create needs a title")
    adir = jobs_dir() if kind == "job" else active_dir()
    adir.mkdir(parents=True, exist_ok=True)
    path = adir / f"{name}.md"
    if path.exists():
        raise TaskLinkError(f"task note already exists: {path.relative_to(vault_root())}")
    today = now_et().strftime("%Y-%m-%d")
    tid = task_id or "TH-" + hashlib.sha256(f"{name}|{today}".encode()).hexdigest()[:8]
    tags = "\n".join(f"  - {t}" for t in ("Task",) + tuple(extra_tags))
    body = f"""---
date: {today}
tags:
{tags}
task_status: {status}
priority: P3
due: ''
snooze_until:
owner: {_quote(owner)}
check_in:
next_action: {_quote(next_action)}
waiting_on: ''
blocker: ''
project: {_quote(project)}
source: task-link
source_id:
source_link: {_quote(source_link)}
came_up: {today}
created_from: task_link.py
context: {_quote(context or title)}
researched: false
reply_required: false
task_id: {tid}
---

## What

{title}

## Context

{context or 'Created by task_link.py.'} Source: {source_link}

## Log

- {et_stamp()}: task note created by task_link.py
"""
    path.write_text(body, encoding="utf-8")
    return path


# ---------- jobs (Fix 2) ----------

def job_note_path(job: str) -> Path:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", job or ""):
        raise TaskLinkError(f"invalid job name: {job!r}")
    return jobs_dir() / f"{JOB_PREFIX}{job}.md"


def _migrate_old_job_note(path: Path) -> None:
    """Fallback week: move a job note still in Active into Jobs/ instead of
    creating a twin there."""
    old = active_dir() / path.name
    if path.exists() or not old.is_file() or not old.read_text(encoding="utf-8", errors="replace").startswith("---"):      # a plain page of yours stays where it is
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    old.rename(path)
    _log_fallback(f"migrated {old.name} from Active to Jobs/")


def job_notes_enabled(job: str) -> bool:
    flag = os.environ.get("JOB_TASK_NOTE", "").strip().lower()
    if flag in ("0", "off", "false", "no"):
        return False
    if flag in ("1", "on", "true", "yes"):
        return True
    return job not in DEFAULT_NOTE_OFF_JOBS


def job_open(job: str, owner: str = "", source_link: str = "", next_action: str = "",
             attempt: str = "") -> Path:
    path = job_note_path(job)
    _migrate_old_job_note(path)
    tag = owner.strip("[]") or job
    src = source_link or f"The schedule x_System/Assistant/schedules/{job}.yaml"
    action = next_action or f"Finish the current {job} run and record its result"
    stamp = now_et()
    if not path.exists():
        create_task(f"Job - {job}", src, context=f"Recurring job note for {job} (one note per job).",
                    owner=f"[{tag}]", next_action=action, status="running",
                    extra_tags=("Job",), kind="job",
                    task_id="TH-" + hashlib.sha256(f"job|{job}".encode()).hexdigest()[:8])
    text = path.read_text(encoding="utf-8")
    prior = read_field(text, "task_status")
    if prior == "running":
        text = append_log_text(text, f"- {et_stamp(stamp)}: previous run never closed its note; "
                                     f"treating it as interrupted [{tag}]")
    text = set_fields(text, {"task_status": "running", "owner": f"[{tag}]",
                             "source_link": src, "next_action": action,
                             "running_since": stamp.isoformat(timespec="seconds"),
                             "blocker": ""})
    suffix = f" (attempt {attempt})" if attempt else ""
    text = append_log_text(text, f"- {et_stamp(stamp)}: run started{suffix} [{tag}]")
    path.write_text(text, encoding="utf-8")
    return path


def job_close(job: str, code: int, reason: str = "", output: str = "", final: str = "",
              owner: str = "") -> Path:
    path = job_note_path(job)
    _migrate_old_job_note(path)
    if not path.exists():
        job_open(job, owner=owner)
    text = path.read_text(encoding="utf-8")
    tag = owner.strip("[]") or read_field(text, "owner").strip("[]") or job
    out = output or f"x_System/Assistant/logs/{job}.log"
    if not final:
        # 0 = success, 3 = run-cron "benign warnings" success.
        # Success leaves the job idle, never "active", so no
        # reader can mistake a job note for a live task.
        final = "idle" if code in (0, 3) else "blocked"
    fields = {"task_status": final, "running_since": ""}
    if final == "blocked":
        fields["blocker"] = f"exit {code}" + (f", {reason}" if reason else "") + f", see {out}"
        fields["next_action"] = f"Diagnose the {job} failure before the next run"
        result = f"run failed, exit {code}" + (f" ({reason})" if reason else "")
    else:
        fields["blocker"] = ""
        fields["next_action"] = (f"Next scheduled {job} run" if final in ("idle", "active")
                                 else "None, completed")
        result = f"run finished, exit {code}" + (f" ({reason})" if reason else "")
    text = set_fields(text, fields)
    text = append_log_text(text, f"- {et_stamp()}: {result}, output {out} [{tag}]")
    path.write_text(text, encoding="utf-8")
    if final == "completed":
        cdir = completed_dir()
        cdir.mkdir(parents=True, exist_ok=True)
        dest, n = cdir / path.name, 2
        while dest.exists():      # an older note with that name stays as it is
            dest = cdir / f"{path.stem} ({n}){path.suffix}"
            n += 1
        path.rename(dest)
        return dest
    return path


# ---------- daily check (Fix 2 step 4) ----------

def _job_tags() -> set:
    tags = set(AUTOMATION_TAGS)
    contracts = vault_root() / "x_System/Assistant/scripts/job-contracts.json"
    try:
        tags.update(json.loads(contracts.read_text()).get("jobs", {}).keys())
    except (OSError, ValueError):
        pass
    tags.difference_update(DEFAULT_NOTE_OFF_JOBS)
    return tags


def check_stale(hours: float = 12.0, day: str = "", now: datetime | None = None) -> dict:
    now = now or now_et()
    day = day or now.strftime("%Y-%m-%d")
    stale = []
    adir = active_dir()
    jdir = jobs_dir()
    notes = []
    for d in (jdir, adir):
        notes.extend(sorted(d.glob("*.md")) if d.is_dir() else [])
    for p in notes:
        text = p.read_text(encoding="utf-8", errors="replace")
        if read_field(text, "task_status") != "running":
            continue
        since_raw = read_field(text, "running_since")
        try:
            since = datetime.fromisoformat(since_raw)
            if since.tzinfo is None:
                since = since.replace(tzinfo=ZONE)
        except ValueError:
            since = datetime.fromtimestamp(p.stat().st_mtime, ZONE)
        age_h = (now - since).total_seconds() / 3600
        if age_h > hours:
            stale.append({"note": str(p.relative_to(vault_root())), "running_hours": round(age_h, 1)})

    # Commits from a job tag on `day` with no matching task log line that day.
    unmatched = []
    tags = _job_tags()
    try:
        start = datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=ZONE)
        end = start + timedelta(days=1)
        proc = subprocess.run(
            ["git", "-C", str(vault_root()), "log", f"--since={start.isoformat()}",
             f"--until={end.isoformat()}", "--format=%h%x09%s"],
            capture_output=True, text=True, timeout=60)
        commits = [l.split("\t", 1) for l in proc.stdout.splitlines() if "\t" in l]
    except (OSError, subprocess.SubprocessError):
        commits = []
    logged = set()
    for d in (adir, jdir, completed_dir()):
        for p in d.glob("*.md") if d.is_dir() else []:
            for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
                if line.startswith(f"- {day} "):
                    logged.update(re.findall(r"\[([a-z0-9._-]+)\]\s*$", line))
    for sha, subject in commits:
        m = re.match(r"\s*\[([A-Za-z0-9._-]+)\]", subject)
        if m and m.group(1).lower() in tags and m.group(1).lower() not in logged:
            unmatched.append({"commit": sha, "tag": m.group(1).lower(), "subject": subject})
    return {"date": day, "hours": hours, "stale_running": stale,
            "unmatched_job_commits": unmatched,
            "ok": not stale and not unmatched}


def format_report(r: dict) -> str:
    if r["ok"]:
        return f"Task note check {r['date']}: zero stale running notes, every job commit has a task log line."
    lines = [f"Task note check {r['date']}: {len(r['stale_running'])} stale running, "
             f"{len(r['unmatched_job_commits'])} job commits without a task log line.", ""]
    for s in r["stale_running"]:
        lines.append(f"**Stale:** {s['note']}, running {s['running_hours']}h")
    for c in r["unmatched_job_commits"]:
        lines.append(f"**No task log:** [{c['tag']}] commit {c['commit']}")
    return "\n".join(lines)


def post_errors(message: str) -> int:
    sender = vault_root() / "x_System/Scripts/notify.py"
    proc = subprocess.run([sys.executable, str(sender),
                           "--message", message], capture_output=True, text=True, timeout=60)
    return proc.returncode


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check"); c.add_argument("--task", required=True)
    cr = sub.add_parser("create")
    cr.add_argument("--title", required=True); cr.add_argument("--source-link", required=True)
    cr.add_argument("--context", default=""); cr.add_argument("--project", default="")
    cr.add_argument("--next-action", default="")
    jo = sub.add_parser("job-open")
    jo.add_argument("--job", required=True); jo.add_argument("--owner", default="")
    jo.add_argument("--source-link", default=""); jo.add_argument("--next-action", default="")
    jo.add_argument("--attempt", default="")
    jc = sub.add_parser("job-close")
    jc.add_argument("--job", required=True); jc.add_argument("--code", type=int, required=True)
    jc.add_argument("--reason", default=""); jc.add_argument("--output", default="")
    jc.add_argument("--owner", default="")
    jc.add_argument("--final", default="", choices=("", "completed", "idle", "active", "blocked"))
    cs = sub.add_parser("check-stale")
    cs.add_argument("--hours", type=float, default=12.0); cs.add_argument("--date", default="")
    cs.add_argument("--post-errors", action="store_true",
                    help="Tell the owner through notify.py (only when not ok).")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "check":
            p = require_active_task(a.task)
            print(json.dumps({"ok": True, "note": str(p.relative_to(vault_root())),
                              "kind": task_kind(p)}))
        elif a.cmd == "create":
            p = create_task(a.title, a.source_link, a.context, a.project, next_action=a.next_action)
            print(json.dumps({"created": str(p.relative_to(vault_root())),
                              "task_id": read_field(p.read_text(), "task_id")}))
        elif a.cmd == "job-open":
            if not job_notes_enabled(a.job):
                print(json.dumps({"skipped": True, "job": a.job})); return 0
            p = job_open(a.job, a.owner, a.source_link, a.next_action, a.attempt)
            print(json.dumps({"opened": str(p.relative_to(vault_root()))}))
        elif a.cmd == "job-close":
            if not job_notes_enabled(a.job):
                print(json.dumps({"skipped": True, "job": a.job})); return 0
            p = job_close(a.job, a.code, a.reason, a.output, a.final, a.owner)
            print(json.dumps({"closed": str(p.relative_to(vault_root())), "code": a.code}))
        elif a.cmd == "check-stale":
            r = check_stale(a.hours, a.date)
            r["report"] = format_report(r)
            print(json.dumps(r, indent=2))
            if a.post_errors and not r["ok"]:
                # Reported to #errors: exit 0 so run-cron does not double-alert.
                return 0 if post_errors(r["report"]) == 0 else 1
            return 0 if r["ok"] else 1
    except TaskLinkError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}))
        sys.stderr.write(str(exc) + "\n")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
