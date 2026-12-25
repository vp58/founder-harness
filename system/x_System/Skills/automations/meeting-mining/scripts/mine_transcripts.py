#!/usr/bin/env python3
"""
mine_transcripts.py: Nightly meeting-transcript mining cron for Harness.

WHAT IT DOES
  Sweeps yesterday's meeting transcripts across EVERY source Owner's meetings
  land in, then uses a bounded codex Spark call per transcript to extract:
    - action items (owner, task, due)
    - decisions made
    - facts that invalidate a vault or CRM record (stale records)
    - suggested file / system / CRM updates
  and lands the result in TWO read-only surfaces:
    1. a "## Meeting Mining" section merged in place into the day's daily brief
    2. a proposed-updates APPROVAL QUEUE note (record + evidence + source),
       which a human approves before anything is ever written.

HARD BOUNDARY (the whole point):
  This job NEVER writes to a vault record, Attio, HubSpot, Gong, a task, or any
  outbound surface. It only PROPOSES. Every suggested edit lands in the queue
  note for Owner to approve. The two files it does write (the daily-brief section
  and the queue note) are its own reporting surfaces, merged in place.

SOURCES (declarative registry, see build_sources())
  Adding a future source = register ONE Source(...) entry with a sweep function.
  Nothing else in the script changes. Current registry:
    person_aem      Local call-recordings archive (Atlas/Sources/Call Recordings)
    meet       Google Meet "Notes by Gemini" docs across gws accounts (Drive)
    recap_mail Zoom / Otter / recap emails (Gmail)
    hubspot    HubSpot call objects (hs_call_summary / hs_call_body)
    attio      Attio notes / meeting-linked records (REST API)
    gong       Gong call transcripts (REST API)

COVERAGE FOOTER + DETECTION PASS (never miss a source)
  Every run renders a coverage footer into BOTH outputs: per-source swept /
  empty / blocked / error status with counts, so a silent source failure is
  VISIBLE in the daily brief instead of quietly missed. A detection pass then
  scans for transcript-LIKE artifacts that NO registered source claims (new
  Drive doc/folder patterns, unknown recurring recap email senders, new n8n
  workflows touching transcripts) and lists them as "unregistered candidate
  sources" so a new tool entering the stack gets FLAGGED, not dropped.

  Operating rule: when a new meeting/recording tool enters the company stack it
  must be REGISTERED here (add a Source). The detection pass is the safety net,
  not the primary mechanism.

IDEMPOTENCY
  Every processed transcript id is recorded in _state.json. A re-run does not
  re-mine or double-write. Use --force to re-mine everything in the window.

DRY RUN
  --dry-run prints what it would extract and writes NOTHING. Sources are still
  swept (read-only) and the detection pass still runs, so it is a full rehearsal.

Uses the vault subscription router. Subprocesses into: gws (Google Workspace CLI, per-account auth via
CLI_CONFIG_DIR), codex (Spark extraction, subscription auth, never an API key).
Secrets (HubSpot / Attio / Gong / n8n) are read via get-secret.sh and placed ONLY
in request headers, never on a shell command line. No em dashes anywhere.
"""

import argparse
import base64
import datetime as dt
import html
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from urllib import request, error
from urllib.parse import quote

VAULT = next((p for p in Path(__file__).resolve().parents if (p / "x_System").is_dir()), Path("__HARNESS_HOME__"))      # this folder, wherever it is
sys.path.insert(0, str(VAULT / "x_System/Assistant/router"))
CALL_RECORDINGS = VAULT / "Atlas" / "Sources" / "Call Recordings"
BRIEFS_DIR = VAULT / "Inbox" / "Daily Briefs"
QUEUE_DIR = VAULT / "x_System" / "Assistant" / "proposed-updates"
STATE_DIR = VAULT / "x_System" / "Assistant" / "meeting-mining"
STATE_FILE = STATE_DIR / "_state.json"
GET_SECRET = VAULT / "x_System" / "Scripts" / "get-secret.sh"
LOG_PREFIX = "[meeting-mining]"

ATTIO_BASE = "https://api.attio.com/v2"
HUBSPOT_BASE = "https://api.hubapi.com"
GONG_BASE = "https://us-00000.api.gong.io"
N8N_BASE = "https://your-instance.app.n8n.cloud/api/v1"  # your n8n instance

# gws account config dirs to sweep for Meet Gemini docs + Zoom/Otter recap mail.
# Each is a CLI_CONFIG_DIR passed to gws. Add or remove accounts here.
GWS_ACCOUNTS = [
    ("work", os.path.expanduser("~/.config/gws-work")),
    ("personal", os.path.expanduser("~/.config/gws-personal")),
]

# A Meet Gemini notes doc is titled by the meeting. We only mine docs whose title
# looks like a meeting (avoids mining specs, drafts, blog docs). Case-insensitive.
MEETING_TITLE_HINTS = [
    "1:1", "1-1", "sync", "meeting", "standup", "stand-up", "stand up",
    "weekly", "daily", "notes by gemini", "notes", "call", "catchup",
    "catch-up", "check-in", "check in", " x ", " <> ", " & ", "kickoff",
    "kick-off", "review", "retro", "planning", "demo", "interview", "agenda",
]

# Also treat Docs living in these Meet/recording folders as meeting transcripts
# even if the title is unusual (robustness beyond the title heuristic).
MEET_FOLDER_HINTS = ["meet recordings", "recordings", "transcripts",
                     "meeting notes", "gemini notes"]

# Gmail query for Zoom / Otter / recap style transcript emails.
GMAIL_RECAP_Q = ("(from:otter.ai OR from:zoom.us OR from:read.ai OR "
                 "from:fireflies.ai OR subject:(meeting recap) OR "
                 "subject:(transcript is ready) OR subject:(meeting notes)) ")

# Detection-pass knowledge. Transcript tool signatures we look for in Drive names
# and Gmail senders. Domains we already know / already sweep (so we do not flag
# them). n8n workflows we have already registered as sources.
TRANSCRIPT_TOOL_HINTS = [
    "otter", "fireflies", "fathom", "tl;dv", "tldv", "grain", "read.ai",
    "avoma", "sembly", "rewatch", "supernormal", "fellow", "circleback",
    "transcript", "recording", "gong",
]
KNOWN_RECAP_DOMAINS = {
    "otter.ai", "zoom.us", "read.ai", "fireflies.ai", "google.com",
    "gemini.google.com", "gong.io",
}
REGISTERED_N8N = {
    "call recording webhook to github",
    "product meeting transcripts to shared drive",
}
N8N_TRANSCRIPT_PAT = re.compile(
    r"transcript|recording|meeting|gemini|otter|fireflies|fathom|grain|"
    r"zoom|call notes", re.I)


def log(msg):
    ts = dt.datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %Z")
    print(f"{LOG_PREFIX} {ts} {msg}", flush=True)


# ---------------------------------------------------------------------------
# Secrets + REST helpers (token only ever in the header, never on a command line)
# ---------------------------------------------------------------------------

_SECRET_CACHE = {}


def secret(name):
    if name in _SECRET_CACHE:
        return _SECRET_CACHE[name]
    val = None
    try:
        r = subprocess.run(["bash", str(GET_SECRET), name],
                           capture_output=True, text=True, timeout=20)
        if r.returncode == 0 and r.stdout.strip():
            val = r.stdout.strip()
    except Exception as e:
        log(f"secret read failed for {name}: {e}")
    _SECRET_CACHE[name] = val
    return val


def rest_json(method, url, headers, body=None, timeout=45):
    """Return (status, parsed_json_or_None, raw_text). Never raises."""
    data = json.dumps(body).encode() if body is not None else None
    req = request.Request(url, data=data, method=method, headers=headers)
    try:
        with request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", "replace")
            try:
                return resp.status, json.loads(raw), raw
            except Exception:
                return resp.status, None, raw
    except error.HTTPError as e:
        return e.code, None, e.read().decode("utf-8", "replace")
    except Exception as e:
        return None, None, str(e)


def strip_html(s):
    if not s:
        return ""
    s = re.sub(r"<\s*(br|/p|/h\d|/li|/tr)\s*/?>", "\n", s, flags=re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s)
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r"\n\s*\n+", "\n", s)
    return s.strip()


def src_status(key, label, state, found=0, detail=""):
    """state: swept | empty | blocked | error | disabled."""
    return {"key": key, "label": label, "state": state,
            "found": found, "detail": detail}


# ---------------------------------------------------------------------------
# codex Spark resolution + extraction
# ---------------------------------------------------------------------------

def resolve_codex():
    """Absolute path to codex so a scheduled launchd run with a minimal PATH still
    finds it. Mirrors product-work-summary's resolver."""
    found = shutil.which("codex")
    if found:
        return found
    for cand in ("/opt/homebrew/bin/codex", "/usr/local/bin/codex",
                 str(Path.home() / ".local/bin/codex")):
        if os.path.exists(cand):
            return cand
    return "codex"


EXTRACT_INSTR = (
    "You mine ONE meeting transcript for a nightly review queue. Read the "
    "transcript and extract only what is really there, never invented. Return "
    "STRICT JSON, an object with these keys:\n"
    "  action_items: array of {owner, task, due}. owner is the person on the "
    "hook (or empty). due is a date/word if stated else empty.\n"
    "  decisions: array of short strings, each a concrete decision made.\n"
    "  stale_records: array of {record, old, new, evidence}. Use ONLY when a "
    "line clearly invalidates something a CRM/vault note would hold: a status "
    "change, an owner/contact rename, a churned or expanded account, a tool "
    "switch, a date change. evidence is the transcript line that proves it.\n"
    "  suggested_updates: array of {target, change, evidence}. target is the "
    "file/system/record to update (best guess), change is the one-line edit, "
    "evidence is the source line.\n"
    "Rules: be precise and conservative; empty arrays are correct when nothing "
    "qualifies. No em dashes. Output ONLY the JSON object, nothing else.\n\n"
)


def extract_one(title, date_str, text, timeout=180):
    """Run one bounded codex Spark extraction. Returns (mined, ok).

    ok is True ONLY when the model returned parseable JSON (even if every array is
    genuinely empty, which is a valid "nothing to mine" result). ok is False on any
    codex error, timeout, missing JSON, or bad JSON. The caller uses ok to decide
    whether to cache and mark the transcript processed: a transient failure must
    NEVER be cached as an empty result or it would permanently downgrade the data.
    Retries happen on the next nightly run because a failed transcript is left
    unprocessed."""
    shell = {"action_items": [], "decisions": [], "stale_records": [],
             "suggested_updates": []}
    # Bound the transcript so the model call stays cheap and fast.
    body = text.strip()
    if len(body) > 24000:
        body = body[:24000] + "\n...[truncated]..."
    payload = {"meeting": title, "date": date_str, "transcript": body}
    prompt = EXTRACT_INSTR + "INPUT:\n" + json.dumps(payload, ensure_ascii=False)
    try:
        from scheduled_worker import codex_env

        # A transcript may mix personal and work data. Check the live personal
        # allowance again before the general-model retry, not just before Spark.
        for model in (["--model", "gpt-5.3-codex-spark"], []):
            env = codex_env("meeting-mining", "personal")
            if not env:
                log("extract: no eligible subscription worker; left for retry")
                return shell, False
            proc = subprocess.run(
                [resolve_codex(), "exec", *model, "--sandbox", "read-only", "-"],
                input=prompt, capture_output=True, text=True, timeout=timeout, env=env)
            if proc.returncode == 0 and (proc.stdout or "").strip():
                break
        raw = proc.stdout or ""
        if proc.returncode != 0:
            log(f"extract: codex rc={proc.returncode} for '{title}'; "
                f"stderr={(proc.stderr or '').strip()[:200]}")
            return shell, False
    except Exception as e:
        log(f"extract: codex failed ({type(e).__name__})")
        return shell, False
    m = re.search(r"\{.*\}", raw, re.DOTALL)
    if not m:
        log(f"extract: no JSON for '{title}' (codex returned no parseable object)")
        return shell, False
    try:
        parsed = json.loads(m.group(0))
    except Exception as e:
        log(f"extract: bad JSON for '{title}' ({e})")
        return shell, False
    for k in shell:
        v = parsed.get(k)
        if isinstance(v, list):
            shell[k] = v
    return shell, True


# ---------------------------------------------------------------------------
# gws helpers
# ---------------------------------------------------------------------------

def gws_json(config_dir, args, timeout=90):
    """Run gws with a specific account config dir. Strips the keyring banner line
    gws prints before its JSON. Returns parsed JSON or None."""
    env = dict(os.environ)
    env["CLI_CONFIG_DIR"] = config_dir
    try:
        r = subprocess.run(["__HARNESS_HOME__/x_System/Scripts/gws"] + args, capture_output=True, text=True,
                           env=env, timeout=timeout)
    except Exception as e:
        log(f"gws error ({config_dir}): {e}")
        return None
    if r.returncode != 0:
        log(f"gws rc={r.returncode} ({config_dir}): {(r.stderr or '')[:200]}")
        return None
    out = r.stdout or ""
    brace = out.find("{")
    bracket = out.find("[")
    starts = [i for i in (brace, bracket) if i >= 0]
    if not starts:
        return None
    try:
        return json.loads(out[min(starts):])
    except Exception as e:
        log(f"gws JSON parse error ({config_dir}): {e}")
        return None


# ---------------------------------------------------------------------------
# Source A: local call-recordings archive
# ---------------------------------------------------------------------------

DATE_PREFIX = re.compile(r"^(\d{4})-(\d{2})-(\d{2})")


def sweep_local(ctx):
    """Local call-recordings archive whose filename date prefix falls in the
    window. id = local:<name>."""
    found = []
    if not CALL_RECORDINGS.exists():
        return found, src_status("person_aem", "PersonA call-recordings archive",
                                 "error", 0, "archive dir missing")
    for p in sorted(CALL_RECORDINGS.glob("*.md")):
        m = DATE_PREFIX.match(p.name)
        if not m:
            continue
        try:
            d = dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            continue
        if ctx.since.date() <= d <= ctx.until.date():
            try:
                text = p.read_text(encoding="utf-8", errors="replace")
            except Exception:
                continue
            if len(text.strip()) < 200:
                continue  # stub / empty recording
            found.append({
                "id": f"local:{p.name}",
                "title": p.stem,
                "date": d.isoformat(),
                "source": "PersonA archive",
                "text": text,
            })
    state = "swept" if found else "empty"
    return found[:ctx.max_per_source], src_status(
        "person_aem", "PersonA call-recordings archive", state, len(found))


# ---------------------------------------------------------------------------
# Source B: Google Meet "Notes by Gemini" docs (title heuristic + folder check)
# ---------------------------------------------------------------------------

def title_looks_like_meeting(name):
    low = name.lower()
    return any(h in low for h in MEETING_TITLE_HINTS)


def _folder_names_for(cfg, parent_ids):
    """Resolve a set of parent folder ids to lowercased names (best effort)."""
    names = {}
    for fid in parent_ids:
        if not fid or fid in names:
            continue
        data = gws_json(cfg, ["drive", "files", "get", "--params",
                              json.dumps({"fileId": fid, "fields": "id,name"})])
        if isinstance(data, dict) and data.get("name"):
            names[fid] = data["name"].lower()
    return names


def sweep_meet_docs(ctx):
    """Meeting-shaped Google Docs modified in the window, exported to text. Beyond
    the title heuristic, a Doc sitting in a Meet/recording folder also qualifies.
    id = gdoc:<fileId>:<modifiedTime>."""
    found = []
    since_iso = ctx.since.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
    for label, cfg in ctx.gws_accounts:
        if not os.path.isdir(cfg):
            continue
        q = ("mimeType='application/vnd.google-apps.document' and "
             f"modifiedTime > '{since_iso}' and trashed = false")
        params = {"q": q, "pageSize": 40, "orderBy": "modifiedTime desc",
                  "fields": "files(id,name,modifiedTime,parents)"}
        data = gws_json(cfg, ["drive", "files", "list", "--params",
                              json.dumps(params), "--format", "json"])
        files = (data or {}).get("files", []) if isinstance(data, dict) else []
        # Resolve parent folder names once for the non-title-matching candidates,
        # so a meeting Doc with an odd title but in a Meet folder still qualifies.
        odd = [f for f in files if f.get("id")
               and not title_looks_like_meeting(f.get("name", ""))]
        parent_ids = [pid for f in odd for pid in (f.get("parents") or [])]
        folder_names = _folder_names_for(cfg, set(parent_ids)) if parent_ids else {}
        for f in files:
            name = f.get("name", "")
            fid = f.get("id")
            mtime = f.get("modifiedTime", "")
            if not fid:
                continue
            in_meet_folder = any(
                any(h in folder_names.get(pid, "") for h in MEET_FOLDER_HINTS)
                for pid in (f.get("parents") or []))
            if not (title_looks_like_meeting(name) or in_meet_folder):
                continue
            exp = gws_json(cfg, ["drive", "files", "export", "--params",
                                 json.dumps({"fileId": fid,
                                             "mimeType": "text/plain"})])
            text = ""
            if isinstance(exp, dict) and exp.get("saved_file"):
                sf = exp["saved_file"]
                cand = sf if os.path.isabs(sf) else str(VAULT / sf)
                try:
                    text = Path(cand).read_text(encoding="utf-8", errors="replace")
                    os.remove(cand)
                except Exception:
                    text = ""
            if len(text.strip()) < 200:
                continue
            d = (mtime[:10] if len(mtime) >= 10 else ctx.until.date().isoformat())
            found.append({
                "id": f"gdoc:{fid}:{mtime}",
                "title": f"{name} ({label})",
                "date": d,
                "source": f"Meet Gemini doc / {label}",
                "text": text,
            })
    state = "swept" if found else "empty"
    return found[:ctx.max_per_source], src_status(
        "meet", "Google Meet Gemini docs (Drive)", state, len(found))


# ---------------------------------------------------------------------------
# Source C: Zoom / Otter email recaps
# ---------------------------------------------------------------------------

def sweep_recap_mail(ctx):
    """Transcript/recap emails from the configured accounts. id = gmail:<messageId>."""
    found, errs = [], []
    q = GMAIL_RECAP_Q + f"newer_than:{max(1, ctx.window_days)}d"
    queried = False
    for label, cfg in ctx.gws_accounts:
        if not os.path.isdir(cfg):
            continue
        listing = gws_json(cfg, ["gmail", "users", "messages", "list", "--params",
                                 json.dumps({"userId": "me", "q": q,
                                             "maxResults": 10}),
                                 "--format", "json"])
        if listing is None:
            errs.append(f"{label} query failed")
            continue
        queried = True
        msgs = listing.get("messages", []) if isinstance(listing, dict) else []
        for mref in msgs:
            mid = mref.get("id")
            if not mid:
                continue
            full = gws_json(cfg, ["gmail", "users", "messages", "get", "--params",
                                  json.dumps({"userId": "me", "id": mid,
                                              "format": "full"})])
            if not isinstance(full, dict):
                continue
            snippet = full.get("snippet", "")
            headers = {h.get("name", "").lower(): h.get("value", "")
                       for h in full.get("payload", {}).get("headers", [])}
            subject = headers.get("subject", "(recap email)")
            body = extract_email_text(full.get("payload", {})) or snippet
            if len(body.strip()) < 120:
                continue
            found.append({
                "id": f"gmail:{mid}",
                "title": f"{subject} ({label})",
                "date": until_date_from_internal(full.get("internalDate")),
                "source": f"Email recap / {label}",
                "text": body,
            })
    if errs and not queried:
        return found, src_status("recap_mail", "Zoom/Otter/recap emails (Gmail)",
                                 "error", len(found), "; ".join(errs))
    detail = ("no recap emails in window (company default is Meet; Meet notes "
              "covered via Drive)" if not found else "")
    state = "swept" if found else "empty"
    return found[:ctx.max_per_source], src_status(
        "recap_mail", "Zoom/Otter/recap emails (Gmail)", state, len(found), detail)


def until_date_from_internal(internal):
    try:
        ms = int(internal)
        return dt.datetime.fromtimestamp(ms / 1000).date().isoformat()
    except Exception:
        return dt.date.today().isoformat()


def extract_email_text(payload):
    """Best-effort plain-text body from a Gmail message payload."""
    if not payload:
        return ""
    mt = payload.get("mimeType", "")
    body = payload.get("body", {})
    data = body.get("data")
    if mt == "text/plain" and data:
        try:
            return base64.urlsafe_b64decode(data + "===").decode("utf-8", "replace")
        except Exception:
            return ""
    for part in payload.get("parts", []) or []:
        t = extract_email_text(part)
        if t:
            return t
    return ""


# ---------------------------------------------------------------------------
# Source D: HubSpot call objects
# ---------------------------------------------------------------------------

def sweep_hubspot(ctx):
    """HubSpot call objects in the window. The mineable text is the AI-generated
    hs_call_summary (HTML) plus any typed hs_call_body. id = hubspot:<callId>."""
    token = secret("hubspot-private-app-token")
    if not token:
        return [], src_status("hubspot", "HubSpot call objects", "blocked", 0,
                              "hubspot-private-app-token missing from Keychain")
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    since_ms = int(ctx.since.timestamp() * 1000)
    body = {
        "filterGroups": [{"filters": [
            {"propertyName": "hs_timestamp", "operator": "GTE", "value": str(since_ms)}]}],
        "properties": ["hs_call_title", "hs_call_summary", "hs_call_body",
                       "hs_timestamp", "hs_call_has_transcript"],
        "sorts": [{"propertyName": "hs_timestamp", "direction": "DESCENDING"}],
        "limit": min(ctx.max_per_source, 100),
    }
    st, d, raw = rest_json("POST", f"{HUBSPOT_BASE}/crm/v3/objects/calls/search",
                           headers, body)
    if st != 200 or not isinstance(d, dict):
        return [], src_status("hubspot", "HubSpot call objects", "error", 0,
                              f"HTTP {st}: {str(raw)[:120]}")
    found = []
    empties = 0
    for r in d.get("results", []):
        p = r.get("properties", {})
        summary = strip_html(p.get("hs_call_summary") or "")
        note = strip_html(p.get("hs_call_body") or "")
        text = (summary + ("\n\n" + note if note else "")).strip()
        if len(text) < 120:
            empties += 1
            continue
        cid = r.get("id")
        title = p.get("hs_call_title") or "HubSpot call"
        ts = p.get("hs_timestamp") or ""
        date = ts[:10] if len(ts) >= 10 else ctx.until.date().isoformat()
        found.append({
            "id": f"hubspot:{cid}",
            "title": title,
            "date": date,
            "source": "HubSpot call",
            "text": text,
        })
    detail = ""
    if not found:
        detail = (f"{empties} call(s) in window but no minable summary yet "
                  "(AI summary not generated / discovery calls)")
    state = "swept" if found else "empty"
    return found, src_status("hubspot", "HubSpot call objects", state, len(found),
                             detail)


# ---------------------------------------------------------------------------
# Source E: Attio notes / meeting-linked records
# ---------------------------------------------------------------------------

def _attio_note_id(n):
    nid = n.get("id")
    if isinstance(nid, dict):
        return nid.get("note_id") or nid.get("record_id") or json.dumps(nid)
    return nid


def sweep_attio(ctx):
    """Attio notes created in the window. The Attio notes list has no server-side
    date sort (returns oldest-first), so we page ascending to the tail and keep
    only notes whose created_at is in the window. Volume is small (low thousands),
    a handful of 500-row pages. id = attio:<noteId>."""
    token = secret("attio-api-key")
    if not token:
        return [], src_status("attio", "Attio notes / meeting records", "blocked",
                              0, "attio-api-key missing from Keychain")
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    found = []
    # Attio notes list caps limit at 50; page ascending to the tail.
    offset, page, pages, capped = 0, 50, 0, False
    while True:
        st, d, raw = rest_json(
            "GET", f"{ATTIO_BASE}/notes?limit={page}&offset={offset}", headers)
        if st != 200 or not isinstance(d, dict):
            if offset == 0:
                return [], src_status("attio", "Attio notes / meeting records",
                                      "error", 0, f"HTTP {st}: {str(raw)[:120]}")
            break
        recs = d.get("data", [])
        for n in recs:
            ca = (n.get("created_at") or "")[:10]
            try:
                d0 = dt.date.fromisoformat(ca)
            except Exception:
                continue
            if ctx.since.date() <= d0 <= ctx.until.date():
                text = (n.get("content_plaintext")
                        or n.get("content_markdown") or "")
                if len(text.strip()) < 120:
                    continue
                title = n.get("title") or f"{n.get('parent_object', 'record')} note"
                found.append({
                    "id": f"attio:{_attio_note_id(n)}",
                    "title": f"Attio note: {title}",
                    "date": d0.isoformat(),
                    "source": "Attio note",
                    "text": text,
                })
        pages += 1
        if len(recs) < page:
            break
        offset += page
        if pages >= 120:  # hard ceiling (6k notes); recent window is at the tail
            capped = True
            break
    detail = ("" if not capped else
              "page ceiling hit; oldest notes not scanned (recent window covered)")
    state = "swept" if found else "empty"
    return found[:ctx.max_per_source], src_status(
        "attio", "Attio notes / meeting records", state, len(found), detail)


# ---------------------------------------------------------------------------
# Source F: Gong call transcripts
# ---------------------------------------------------------------------------

def sweep_gong(ctx):
    """Gong calls in the window plus their verbatim transcripts. Basic auth with
    access-key:secret against gong-base-url. id = gong:<callId>.
    If Gong credentials are removed, this returns blocked."""
    gk = secret("gong-access-key")
    gs = secret("gong-access-key-secret")
    gb = secret("gong-base-url") or GONG_BASE
    if not (gk and gs):
        return [], src_status("gong", "Gong call transcripts", "blocked", 0,
                              "Gong access-key credentials incomplete")
    tok = base64.b64encode(f"{gk}:{gs}".encode()).decode()
    base = gb.rstrip("/")
    auth = {"Authorization": f"Basic {tok}"}
    frm = ctx.since.astimezone().replace(microsecond=0).isoformat()
    to = ctx.until.astimezone().replace(microsecond=0).isoformat()
    st, d, raw = rest_json(
        "GET", f"{base}/v2/calls?fromDateTime={quote(frm)}&toDateTime={quote(to)}",
        auth)
    if st != 200 or not isinstance(d, dict):
        return [], src_status("gong", "Gong call transcripts", "error", 0,
                              f"HTTP {st}: {str(raw)[:120]}")
    calls = d.get("calls", [])[:ctx.max_per_source]
    meta = {c.get("id"): c for c in calls if c.get("id")}
    ids = list(meta.keys())
    if not ids:
        return [], src_status("gong", "Gong call transcripts", "empty", 0,
                              "live but no calls in window")
    st2, d2, raw2 = rest_json(
        "POST", f"{base}/v2/calls/transcript",
        {**auth, "Content-Type": "application/json"}, {"filter": {"callIds": ids}})
    if st2 != 200 or not isinstance(d2, dict):
        return [], src_status("gong", "Gong call transcripts", "error", 0,
                              f"transcript HTTP {st2}")
    found = []
    for tr in d2.get("callTranscripts", []):
        cid = tr.get("callId")
        lines = []
        for seg in tr.get("transcript", []):
            for sen in seg.get("sentences", []):
                t = sen.get("text")
                if t:
                    lines.append(t)
        text = "\n".join(lines)
        if len(text.strip()) < 120:
            continue
        c = meta.get(cid, {})
        title = c.get("title") or "Gong call"
        started = (c.get("started") or "")[:10] or ctx.until.date().isoformat()
        found.append({
            "id": f"gong:{cid}",
            "title": title,
            "date": started,
            "source": "Gong transcript",
            "text": text,
        })
    state = "swept" if found else "empty"
    return found, src_status("gong", "Gong call transcripts", state, len(found),
                             "currently live")


# ---------------------------------------------------------------------------
# Source G: Wispr Flow notetaker (local read-only SQLite + NDJSON transcripts)
# ---------------------------------------------------------------------------

WISPR_SCRIPT = VAULT / "x_System" / "Skills" / "utilities" / "call-recordings" / "scripts" / "wispr_meetings.py"


def sweep_wispr(ctx):
    """Wispr Flow meetings recorded on this computer, if available. Reads SQLite in mode=ro
    via wispr_meetings.py (zero auth, zero prompts). id = wispr:<meeting_id>."""
    if not WISPR_SCRIPT.exists():
        return [], src_status("wispr", "Wispr Flow notetaker (this computer)", "blocked", 0,
                              "wispr_meetings.py not found")
    wispr_db = Path.home() / "Library" / "Application Support" / "Wispr Flow" / "flow.sqlite"
    if not wispr_db.exists():
        return [], src_status("wispr", "Wispr Flow notetaker (this computer)", "empty", 0,
                              "Wispr Flow desktop DB not present on this host")
    since_iso = ctx.since.astimezone(dt.timezone.utc).replace(microsecond=0).isoformat()
    until_iso = ctx.until.astimezone(dt.timezone.utc).replace(microsecond=0).isoformat()
    try:
        r = subprocess.run(
            [sys.executable, str(WISPR_SCRIPT), "list",
             "--since", since_iso, "--until", until_iso, "--json"],
            capture_output=True, text=True, timeout=30,
        )
        if r.returncode != 0:
            return [], src_status("wispr", "Wispr Flow notetaker (this computer)", "error", 0,
                                  (r.stderr or r.stdout).strip()[:120])
        payload = json.loads(r.stdout or "{}")
    except Exception as e:
        return [], src_status("wispr", "Wispr Flow notetaker (this computer)", "error", 0, str(e)[:120])

    found = []
    for m in (payload.get("meetings") or [])[:ctx.max_per_source]:
        mid = m.get("id")
        if not mid:
            continue
        parts = []
        if m.get("notes"):
            parts.append("Typed notes:\n" + m["notes"].strip())
        if m.get("summary"):
            parts.append("Wispr summary:\n" + m["summary"].strip())
        if m.get("has_transcript"):
            try:
                sr = subprocess.run(
                    [sys.executable, str(WISPR_SCRIPT), "show", mid, "--json"],
                    capture_output=True, text=True, timeout=30,
                )
                if sr.returncode == 0:
                    detail = json.loads(sr.stdout or "{}")
                    tlines = [
                        f"{t.get('timestamp', '')} {t.get('speaker', 'Speaker')}: {t.get('text', '')}".strip()
                        for t in (detail.get("transcript") or [])
                        if t.get("text")
                    ]
                    if tlines:
                        parts.append("Transcript:\n" + "\n".join(tlines))
            except Exception as e:
                log(f"wispr show failed for {mid}: {e}")
        text = "\n\n".join(parts).strip()
        if len(text) < 120:
            continue
        date_str = (m.get("created_utc") or "")[:10] or ctx.until.date().isoformat()
        found.append({
            "id": f"wispr:{mid}",
            "title": m.get("title") or "Wispr Flow meeting",
            "date": date_str,
            "source": "Wispr Flow",
            "text": text,
        })
    state = "swept" if found else "empty"
    return found, src_status("wispr", "Wispr Flow notetaker (this computer)", state, len(found))


# ---------------------------------------------------------------------------
# Source registry (declarative). Add a future source = one Source(...) entry.
# ---------------------------------------------------------------------------

class Source:
    def __init__(self, key, label, sweep, enabled=True):
        self.key = key
        self.label = label
        self.sweep = sweep      # fn(ctx) -> (list[transcript], status_dict)
        self.enabled = enabled


def build_sources():
    return [
        Source("person_aem", "PersonA call-recordings archive", sweep_local),
        Source("meet", "Google Meet Gemini docs (Drive)", sweep_meet_docs),
        Source("recap_mail", "Zoom/Otter/recap emails (Gmail)", sweep_recap_mail),
        Source("hubspot", "HubSpot call objects", sweep_hubspot),
        Source("attio", "Attio notes / meeting records", sweep_attio),
        Source("gong", "Gong call transcripts", sweep_gong),
        Source("wispr", "Wispr Flow notetaker (this computer)", sweep_wispr),
    ]


# ---------------------------------------------------------------------------
# Detection pass: flag transcript-LIKE artifacts no registered source claims.
# ---------------------------------------------------------------------------

def detect_drive_candidates(ctx):
    """Drive docs/folders modified recently whose name signals a transcript tool
    but that the registered Meet source would NOT claim (non-Doc types, or Docs
    whose title is not meeting-shaped)."""
    cands, failed = [], []
    since_iso = (ctx.until - dt.timedelta(days=7)).astimezone(
        dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
    q = ("(name contains 'Transcript' or name contains 'Recording' or "
         "name contains 'Otter' or name contains 'Fireflies' or "
         "name contains 'Fathom' or name contains 'Grain' or "
         "name contains 'Avoma' or name contains 'tldv') and "
         f"modifiedTime > '{since_iso}' and trashed = false")
    for label, cfg in ctx.gws_accounts:
        if not os.path.isdir(cfg):
            continue
        params = {"q": q, "pageSize": 15,
                  "fields": "files(id,name,mimeType,modifiedTime)"}
        data = gws_json(cfg, ["drive", "files", "list", "--params",
                              json.dumps(params), "--format", "json"])
        if data is None:
            failed.append(label)
            continue
        for f in (data.get("files", []) if isinstance(data, dict) else []):
            nm = f.get("name", "")
            low = nm.lower()
            mt = f.get("mimeType", "")
            # A meeting-shaped Google Doc is already claimed by the meet source.
            if mt == "application/vnd.google-apps.document" and title_looks_like_meeting(nm):
                continue
            if any(h in low for h in TRANSCRIPT_TOOL_HINTS):
                kind = mt.split(".")[-1] if mt else "file"
                cands.append(f"Drive/{label}: '{nm}' ({kind}) not claimed by any "
                             "registered source")
    status = "scanned" if not failed else f"partial (query failed: {','.join(failed)})"
    return cands, status


def detect_gmail_candidates(ctx):
    """Recurring senders emailing transcript/recap/notes-shaped subjects whose
    domain is not one we already sweep or know."""
    cands, seen, queried = [], set(), False
    q = ("(subject:(transcript) OR subject:(\"meeting recap\") OR "
         "subject:(\"meeting notes\") OR subject:(\"recording is ready\") OR "
         "subject:(\"notes from\") OR subject:(\"call recap\")) newer_than:14d")
    for label, cfg in ctx.gws_accounts:
        if not os.path.isdir(cfg):
            continue
        listing = gws_json(cfg, ["gmail", "users", "messages", "list", "--params",
                                 json.dumps({"userId": "me", "q": q,
                                             "maxResults": 15}),
                                 "--format", "json"])
        if listing is None:
            continue
        queried = True
        for mref in (listing.get("messages", []) if isinstance(listing, dict) else []):
            mid = mref.get("id")
            if not mid:
                continue
            full = gws_json(cfg, ["gmail", "users", "messages", "get", "--params",
                                  json.dumps({"userId": "me", "id": mid,
                                              "format": "metadata",
                                              "metadataHeaders": ["From", "Subject"]})])
            if not isinstance(full, dict):
                continue
            headers = {h.get("name", "").lower(): h.get("value", "")
                       for h in full.get("payload", {}).get("headers", [])}
            m = re.search(r"@([A-Za-z0-9.-]+)", headers.get("from", ""))
            dom = (m.group(1).lower() if m else "")
            base_dom = ".".join(dom.split(".")[-2:]) if dom else ""
            if (base_dom and base_dom not in KNOWN_RECAP_DOMAINS
                    and base_dom not in ctx.self_domains and base_dom not in seen):
                seen.add(base_dom)
                cands.append(f"Gmail/{label}: transcript-shaped sender @{base_dom} "
                             f"(subject: {headers.get('subject', '')[:50]})")
    return cands, ("scanned" if queried else "skipped (no gmail account queryable)")


def detect_n8n_candidates(ctx):
    """n8n workflows on the personal instance touching transcripts that are not in
    the registered baseline (a new automation piping transcripts somewhere)."""
    key = secret("n8n-api-key")
    if not key:
        return [], "skipped (no n8n-api-key)"
    st, d, raw = rest_json("GET", f"{N8N_BASE}/workflows?limit=200",
                           {"X-N8N-API-KEY": key, "Accept": "application/json"})
    if st != 200 or not isinstance(d, dict):
        return [], f"error (HTTP {st})"
    cands = []
    for w in d.get("data", []):
        nm = w.get("name", "")
        if N8N_TRANSCRIPT_PAT.search(nm) and nm.strip().lower() not in REGISTERED_N8N:
            cands.append(f"n8n/your-instance: workflow '{nm}' (active={w.get('active')}) "
                         "touches transcripts but is not a registered source")
    return cands, "scanned"


def run_detection(ctx):
    candidates, det = [], []
    c, s = detect_drive_candidates(ctx)
    candidates += c
    det.append(f"Drive {s}")
    c, s = detect_gmail_candidates(ctx)
    candidates += c
    det.append(f"Gmail {s}")
    c, s = detect_n8n_candidates(ctx)
    candidates += c
    det.append(f"n8n {s}")
    return candidates, det


# ---------------------------------------------------------------------------
# State
# ---------------------------------------------------------------------------

def load_state():
    if STATE_FILE.exists():
        try:
            return json.loads(STATE_FILE.read_text())
        except Exception:
            pass
    return {"processed": {}}


def save_state(state):
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(state, indent=2))


# ---------------------------------------------------------------------------
# Output rendering + merge-in-place
# ---------------------------------------------------------------------------

def sanitize(s):
    """Strip em/en dashes from anything we write. Transcript evidence lines can
    carry them and the vault hard rule forbids em dashes in written files."""
    return (s.replace("\u2014", " - ").replace("–", "-")
             .replace("―", "-").replace("‒", "-"))


def has_content(mined):
    return any(mined[k] for k in ("action_items", "decisions", "stale_records",
                                  "suggested_updates"))


def render_coverage(statuses, candidates, det_status):
    """The coverage footer, shared by both outputs. Makes a silent source failure
    visible and lists unregistered candidate sources from the detection pass."""
    lines = ["### Coverage", "", "Per-source sweep status this run:"]
    for s in statuses:
        extra = f" - {s['detail']}" if s["detail"] else ""
        lines.append(f"- {s['label']}: {s['state']} ({s['found']} found){extra}")
    lines.append("")
    blocked = [s for s in statuses if s["state"] in ("blocked", "error")]
    if blocked:
        lines.append("Blocked / needs attention:")
        for s in blocked:
            lines.append(f"- {s['label']}: {s['state']} "
                         f"({s['detail'] or 'see meeting-mining.log'})")
        lines.append("")
    lines.append("Unregistered candidate sources (detection pass):")
    if candidates:
        for c in candidates:
            lines.append(f"- {c}")
        lines.append("Register any real one as a Source in mine_transcripts.py so "
                     "it is swept, not just flagged.")
    else:
        lines.append("- none new; every transcript-like artifact is claimed by a "
                     "registered source")
    lines.append(f"Detection pass ran: {', '.join(det_status)}.")
    return lines


def render_brief_section(results, coverage_lines, run_date):
    lines = ["## Meeting Mining", ""]
    mined = [r for r in results if has_content(r["mined"])]
    if not mined:
        lines.append(f"No mineable meeting transcripts found for {run_date}. "
                     f"{len(results)} transcript(s) swept.")
    else:
        lines.append(f"Swept {len(results)} transcript(s); "
                     f"{len(mined)} produced signal. "
                     f"Proposed edits are queued for approval, none applied.")
        lines.append("")
        for r in mined:
            m = r["mined"]
            lines.append(f"### {r['title']}  ({r['source']}, {r['date']})")
            if m["action_items"]:
                lines.append("Action items:")
                for a in m["action_items"]:
                    owner = a.get("owner") or "unassigned"
                    due = f" (due {a['due']})" if a.get("due") else ""
                    lines.append(f"- {owner}: {a.get('task','').strip()}{due}")
            if m["decisions"]:
                lines.append("Decisions:")
                for d in m["decisions"]:
                    lines.append(f"- {str(d).strip()}")
            if m["stale_records"]:
                lines.append("Possibly stale records (queued):")
                for s in m["stale_records"]:
                    lines.append(f"- {s.get('record','?')}: "
                                 f"{s.get('old','?')} -> {s.get('new','?')}")
            lines.append("")
    lines.append("")
    lines += coverage_lines
    return "\n".join(lines).rstrip() + "\n"


def merge_brief_section(brief_path, section_md):
    """Merge the '## Meeting Mining' section into the brief IN PLACE. Replaces an
    existing block, else inserts after '## Call Recordings', else appends."""
    header = "## Meeting Mining"
    if not brief_path.exists():
        brief_path.write_text(f"# Daily Brief: {brief_path.stem.split('Daily Brief ')[-1]}\n\n"
                              + section_md)
        return "created"
    text = brief_path.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines(keepends=False)
    start = None
    for i, ln in enumerate(lines):
        if ln.strip() == header:
            start = i
            break
    if start is not None:
        end = len(lines)
        for j in range(start + 1, len(lines)):
            if lines[j].startswith("## ") and lines[j].strip() != header:
                end = j
                break
        new_lines = lines[:start] + section_md.rstrip("\n").splitlines() + [""] + lines[end:]
        brief_path.write_text("\n".join(new_lines).rstrip() + "\n")
        return "replaced"
    anchor = None
    for i, ln in enumerate(lines):
        if ln.strip() == "## Call Recordings":
            anchor = i
            break
    if anchor is not None:
        ins = len(lines)
        for j in range(anchor + 1, len(lines)):
            if lines[j].startswith("## "):
                ins = j
                break
        block = section_md.rstrip("\n").splitlines() + [""]
        new_lines = lines[:ins] + block + lines[ins:]
        brief_path.write_text("\n".join(new_lines).rstrip() + "\n")
        return "inserted"
    brief_path.write_text(text.rstrip() + "\n\n" + section_md)
    return "appended"


def render_queue_note(results, coverage_lines, run_date):
    lines = [f"# Meeting Mining Proposed Updates: {run_date}", "",
             "Read-only approval queue produced by the meeting-mining cron. "
             "Nothing here was written to any record, CRM, task, or file. "
             "Check a box only after you apply the change yourself or ask the "
             "assistant to.", ""]
    any_props = False
    for r in results:
        m = r["mined"]
        props = m["stale_records"] + m["suggested_updates"]
        if not props and not m["action_items"]:
            continue
        lines.append(f"## {r['title']}")
        lines.append(f"Source: {r['source']} | Date: {r['date']}")
        lines.append("")
        if m["stale_records"]:
            any_props = True
            lines.append("Records that may be stale:")
            for s in m["stale_records"]:
                lines.append(f"- [ ] {s.get('record','?')}: "
                             f"`{s.get('old','?')}` -> `{s.get('new','?')}`")
                if s.get("evidence"):
                    lines.append(f"      evidence: {s['evidence'].strip()}")
            lines.append("")
        if m["suggested_updates"]:
            any_props = True
            lines.append("Suggested file / system / CRM updates:")
            for s in m["suggested_updates"]:
                lines.append(f"- [ ] {s.get('target','?')}: {s.get('change','').strip()}")
                if s.get("evidence"):
                    lines.append(f"      evidence: {s['evidence'].strip()}")
            lines.append("")
        if m["action_items"]:
            lines.append("Action items owed:")
            for a in m["action_items"]:
                owner = a.get("owner") or "unassigned"
                due = f" (due {a['due']})" if a.get("due") else ""
                lines.append(f"- [ ] {owner}: {a.get('task','').strip()}{due}")
            lines.append("")
    if not any_props:
        lines.append("No proposed record/system updates this run.")
        lines.append("")
    lines += coverage_lines
    return "\n".join(lines).rstrip() + "\n"


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description="Nightly meeting-transcript mining")
    ap.add_argument("--dry-run", action="store_true",
                    help="print what would be mined, write nothing, touch no state")
    ap.add_argument("--force", action="store_true",
                    help="re-mine transcripts already in state")
    ap.add_argument("--since", help="ISO date lower bound (default: run_date - 1 day)")
    ap.add_argument("--brief-date", help="daily-brief date to merge into (default: today)")
    ap.add_argument("--window-days", type=int, default=2,
                    help="Gmail recap lookback window in days (default 2)")
    ap.add_argument("--max", type=int, default=25,
                    help="max transcripts to mine this run and per-source cap")
    ap.add_argument("--no-detection", action="store_true",
                    help="skip the unregistered-source detection pass")
    args = ap.parse_args()

    now = dt.datetime.now()
    if args.since:
        since = dt.datetime.fromisoformat(args.since)
    else:
        since = (now - dt.timedelta(days=1)).replace(hour=0, minute=0, second=0,
                                                     microsecond=0)
    until = now
    run_date = (args.brief_date or now.date().isoformat())

    ctx = SimpleNamespace(
        since=since, until=until, window_days=args.window_days,
        gws_accounts=GWS_ACCOUNTS, max_per_source=args.max,
        self_domains={"company.example", "gmail.com", "googlemail.com"})

    log(f"start dry_run={args.dry_run} force={args.force} "
        f"since={since.date()} until={until.date()} brief_date={run_date}")

    # Sweep every registered source. Each returns transcripts + a status line for
    # the coverage footer. A source raising is caught and rendered as error, never
    # silently dropped.
    transcripts, statuses = [], []
    for src in build_sources():
        if not src.enabled:
            statuses.append(src_status(src.key, src.label, "disabled"))
            continue
        try:
            found, status = src.sweep(ctx)
        except Exception as e:
            log(f"source {src.key} raised: {e}")
            found, status = [], src_status(src.key, src.label, "error", 0,
                                           str(e)[:120])
        transcripts += found
        statuses.append(status)
        log(f"source {src.key}: {status['state']} found={status['found']} "
            f"{status['detail']}")

    # Dedupe within the run by id (the same Meet doc is often shared across gws
    # accounts, so it surfaces once per account). Keep the first occurrence.
    seen_ids = set()
    deduped = []
    for t in transcripts:
        base = t["id"].rsplit(":", 1)[0] if t["id"].startswith("gdoc:") else t["id"]
        if base in seen_ids:
            continue
        seen_ids.add(base)
        deduped.append(t)
    if len(deduped) != len(transcripts):
        log(f"deduped {len(transcripts)} -> {len(deduped)} transcripts (shared docs)")
    transcripts = deduped

    # Detection pass: flag transcript-like artifacts no registered source claims.
    if args.no_detection:
        candidates, det_status = [], ["detection pass skipped (--no-detection)"]
    else:
        candidates, det_status = run_detection(ctx)
    log(f"detection: {len(candidates)} unregistered candidate(s); {det_status}")
    coverage_lines = render_coverage(statuses, candidates, det_status)

    # Filter by state (idempotency).
    state = load_state()
    processed = state.get("processed", {})
    todo = [t for t in transcripts if args.force or t["id"] not in processed]
    skipped = len(transcripts) - len(todo)
    if len(todo) > args.max:
        log(f"capping {len(todo)} -> {args.max} transcripts this run")
        todo = todo[:args.max]
    log(f"to mine: {len(todo)} (skipped {skipped} already-processed)")

    # Extract only what is new; cache the extraction so re-runs render the SAME
    # outputs instead of clobbering the queue/brief with an empty result set.
    stamp = dt.datetime.now().astimezone().isoformat()
    fresh = {}
    failed = 0
    for t in todo:
        log(f"mining: {t['title']} [{t['source']}]")
        mined, ok = extract_one(t["title"], t["date"], t["text"])
        if ok:
            fresh[t["id"]] = mined
        else:
            failed += 1
            log(f"extract failed for '{t['title']}'; left unprocessed for retry "
                f"next run (cache untouched)")

    # Build render results from ALL swept in-window transcripts. Use the freshly
    # mined payload if available, else the one cached in state from a prior run.
    results = []
    for t in transcripts:
        mined = fresh.get(t["id"])
        if mined is None:
            stored = processed.get(t["id"], {})
            cached = stored.get("mined")
            mined = cached if isinstance(cached, dict) else None
        if mined is None:
            mined = {"action_items": [], "decisions": [], "stale_records": [],
                     "suggested_updates": []}
        results.append({**{k: t[k] for k in ("id", "title", "date", "source")},
                        "mined": mined})

    signal = [r for r in results if has_content(r["mined"])]
    log(f"rendering {len(results)} transcripts ({len(fresh)} newly mined, "
        f"{len(signal)} with signal)")

    brief_section = sanitize(render_brief_section(results, coverage_lines, run_date))
    queue_note = sanitize(render_queue_note(results, coverage_lines, run_date))

    if args.dry_run:
        print("\n===== DRY RUN: DAILY-BRIEF SECTION =====\n")
        print(brief_section)
        print("\n===== DRY RUN: PROPOSED-UPDATES QUEUE =====\n")
        print(queue_note)
        print("\n===== DRY RUN: state NOT written =====")
        log("dry-run complete; nothing written")
        return 0

    # Persist fresh extractions into state first (so they survive even if a write
    # below is skipped). Cache the mined payload keyed by transcript id.
    meta = {t["id"]: t for t in transcripts}
    for tid, mined in fresh.items():
        m = meta.get(tid, {})
        processed[tid] = {"mined_at": stamp, "title": m.get("title", ""),
                          "date": m.get("date", ""), "mined": mined}
    state["processed"] = processed
    state["last_run"] = {"at": stamp, "run_date": run_date,
                         "swept": len(transcripts), "newly_mined": len(fresh),
                         "extract_failures": failed, "signal": len(signal),
                         "sources": {s["key"]: {"state": s["state"],
                                                "found": s["found"]}
                                     for s in statuses},
                         "unregistered_candidates": candidates}
    save_state(state)

    # Write outputs (own reporting surfaces only; never a record/CRM edit). Always
    # write so the coverage footer is visible even on an all-blocked night; the
    # cached-payload rendering above makes re-writes deterministic (no clobber).
    QUEUE_DIR.mkdir(parents=True, exist_ok=True)
    queue_path = QUEUE_DIR / f"{run_date}.md"
    queue_path.write_text(queue_note)
    log(f"wrote queue note: {queue_path}")

    brief_path = BRIEFS_DIR / f"Daily Brief {run_date}.md"
    action = merge_brief_section(brief_path, brief_section)
    log(f"daily brief section: {action} -> {brief_path}")

    log(f"state updated; {len(processed)} total processed ids")
    log("done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
