#!/usr/bin/env python3
"""Per-tool probe definitions for the YourProduct health check rotation.

The health check rotates through five tools, one per run:
  HubSpot, Linear, Slack, calendar, Gong.
(Email was removed from the rotation at some point.)

For each tool this module defines:
  - the probe QUESTION posted to YourProduct in #product-test (a single clear question),
  - a GROUND-TRUTH puller that fetches the real answer independently using vault
    access, anchored to America/New_York for the day boundary,
  - a human-readable SUMMARY string the judge compares YourProduct's free-text answer
    against,
  - the integer COUNTS we expect YourProduct to land near (for the deterministic
    tolerance safety net), or an empty list when the metric is not a count.

Ground truth is pulled with the same Keychain/get-secret.sh access used elsewhere
in the vault. If a given tool's ground truth is genuinely unreachable, the puller
returns reachable=False with a note; the orchestrator then judges on whether YourProduct
returned a real, non-refusal, plausible answer rather than an exact match, and the
run record/error reply note that ground truth was unavailable. No ground truth is
ever fabricated.

No em dashes anywhere (file-write guard). Secrets only via Keychain/get-secret.sh.
"""
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(next(p for p in _Path(__file__).resolve().parents if (p / "x_System").is_dir()) / "x_System/Scripts"))
import owner_settings as _owner_settings      # the owner's time zone (owner.yaml), read each time this runs

import base64
import datetime
import json
import random
import re
import subprocess
from pathlib import Path
from urllib import request, parse, error

try:
    from zoneinfo import ZoneInfo
    ET = ZoneInfo(_owner_settings.time_zone())
except Exception:  # pragma: no cover
    ET = None


# Fixed rotation order. The rotation index advances by one each run and wraps.
# Email was removed from the rotation by the owner. Its probe definition
# and ground-truth puller remain below as dead code so it stays available via
# --force-tool, but it is no longer probed on the automatic schedule.
# "picture" added later: a qualitative image-generation probe that
# asks YourProduct to draw itself at a random [[location]]. It has no numeric ground
# truth, so it is judged only on whether YourProduct returned a real, non-refusal answer.
ROTATION = ["hubspot", "linear", "slack", "calendar", "gong", "picture"]

# Location pool used to fill the [[location]] placeholder in the picture probe.
# One is chosen at random each run so the prompt varies. Add or edit freely.
PICTURE_LOCATIONS = [
    "Eiffel Tower in Paris",
    "Grand Canyon",
    "Great Wall of China",
    "Times Square in New York",
    "Sydney Opera House",
    "Colosseum in Rome",
    "top of Mount Fuji",
    "beach in Bali",
    "Golden Gate Bridge in San Francisco",
    "Machu Picchu",
    "Northern Lights in Iceland",
    "Santorini at sunset",
]


def render_question(question: str) -> str:
    """Fill dynamic placeholders in a probe question. Currently supports the
    [[location]] token used by the picture probe, replaced with a random
    location from PICTURE_LOCATIONS so the prompt varies each run. Questions
    with no placeholder pass through unchanged.
    """
    if "[[location]]" in question:
        question = question.replace("[[location]]", random.choice(PICTURE_LOCATIONS))
    return question

SCRIPT_DIR = Path(__file__).resolve().parent
GONG_BASE_URL = "https://api.gong.example"


def xsystem_dir() -> Path:
    # scripts/tools.py -> product-healthcheck -> automations -> Skills -> x_System
    return SCRIPT_DIR.parents[3]


def get_secret(account: str) -> str:
    get_secret_sh = xsystem_dir() / "Scripts" / "get-secret.sh"
    result = subprocess.run(
        ["bash", str(get_secret_sh), account],
        capture_output=True, text=True, check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"Could not read Keychain secret {account} (rc={result.returncode}): {result.stderr.strip()}"
        )
    return result.stdout.strip()


def et_today_start() -> datetime.datetime:
    """Midnight today in America/New_York (timezone-aware)."""
    now = datetime.datetime.now(ET)
    return now.replace(hour=0, minute=0, second=0, microsecond=0)


def et_today_label() -> str:
    return datetime.datetime.now(ET).strftime("%Y-%m-%d")


def et_iso_start() -> str:
    """ISO 8601 string for ET-midnight today, with offset (e.g. ...-04:00)."""
    return et_today_start().isoformat()


# ---------------------------------------------------------------------------
# HubSpot: reuse the existing hardened ground-truth puller.
# ---------------------------------------------------------------------------
def gt_hubspot() -> dict:
    proc = subprocess.run(
        ["python3", str(SCRIPT_DIR / "hubspot_ground_truth.py")],
        capture_output=True, text=True, check=False,
    )
    if proc.returncode != 0:
        return {
            "reachable": False,
            "summary": "HubSpot ground truth could not be pulled: " + proc.stderr.strip()[:300],
            "counts": [],
            "note": "HubSpot ground truth unavailable this run.",
        }
    data = json.loads(proc.stdout)
    return {
        "reachable": True,
        "summary": data["summary"],
        "counts": [data["contacts_created_today"], data["companies_created_today"]],
        "detail": {
            "contacts_created_today": data["contacts_created_today"],
            "companies_created_today": data["companies_created_today"],
        },
    }


# ---------------------------------------------------------------------------
# Linear: issues created or updated today (via the linear-api skill).
# ---------------------------------------------------------------------------
def gt_linear() -> dict:
    try:
        key = get_secret("linear-api-key")
    except Exception as e:
        return {"reachable": False, "summary": f"Linear key unavailable: {e}", "counts": [],
                "note": "Linear ground truth unavailable this run."}
    query = (
        "query($since:DateTimeOrDuration!){ issues(filter:{updatedAt:{gte:$since}}, first:250)"
        "{ nodes{ identifier createdAt updatedAt } } }"
    )
    body = json.dumps({"query": query, "variables": {"since": et_iso_start()}}).encode("utf-8")
    req = request.Request(
        "https://api.linear.app/graphql",
        data=body,
        headers={"Content-Type": "application/json", "Authorization": key},
        method="POST",
    )
    try:
        with request.urlopen(req, timeout=30) as resp:
            d = json.loads(resp.read())
    except error.HTTPError as e:
        return {"reachable": False, "summary": f"Linear HTTP {e.code}", "counts": [],
                "note": "Linear ground truth unavailable this run."}
    if d.get("errors"):
        return {"reachable": False, "summary": f"Linear GraphQL error: {str(d['errors'])[:200]}",
                "counts": [], "note": "Linear ground truth unavailable this run."}
    nodes = d.get("data", {}).get("issues", {}).get("nodes", [])
    label = et_today_label()
    updated_today = len(nodes)
    created_today = len([n for n in nodes if (n.get("createdAt") or "")[:10] >= label])
    summary = (
        f"Linear ground truth for {label} (America/New_York):\n"
        f"- Issues updated today: {updated_today}\n"
        f"- Of which created today: {created_today}\n"
        f"Workspace: YourCompany (viewer the owner)."
    )
    return {"reachable": True, "summary": summary,
            "counts": [updated_today, created_today],
            "detail": {"issues_updated_today": updated_today, "issues_created_today": created_today}}


# ---------------------------------------------------------------------------
# Slack: messages posted in #general today (a stable, public, busy channel).
# ---------------------------------------------------------------------------
SLACK_GENERAL_CHANNEL = "C0000000000"  # #general in the workspace


def gt_slack() -> dict:
    try:
        token = get_secret("slack-user-token")
    except Exception as e:
        return {"reachable": False, "summary": f"Slack token unavailable: {e}", "counts": [],
                "note": "Slack ground truth unavailable this run."}
    oldest = et_today_start().timestamp()
    qs = parse.urlencode({"channel": SLACK_GENERAL_CHANNEL, "oldest": f"{oldest:.6f}", "limit": 1000})
    req = request.Request(
        f"https://slack.com/api/conversations.history?{qs}",
        headers={"Authorization": f"Bearer {token}"},
    )
    try:
        with request.urlopen(req, timeout=30) as resp:
            d = json.loads(resp.read())
    except Exception as e:
        return {"reachable": False, "summary": f"Slack API error: {e}", "counts": [],
                "note": "Slack ground truth unavailable this run."}
    if not d.get("ok"):
        return {"reachable": False, "summary": f"Slack API not ok: {d.get('error')}", "counts": [],
                "note": "Slack ground truth unavailable this run."}
    count = len(d.get("messages", []))
    label = et_today_label()
    summary = (
        f"Slack ground truth for {label} (America/New_York):\n"
        f"- Messages posted in the #general channel today: {count}\n"
        f"This counts top-level messages in #general since ET midnight."
    )
    return {"reachable": True, "summary": summary, "counts": [count],
            "detail": {"general_messages_today": count}}


# ---------------------------------------------------------------------------
# Email: messages received today in the primary inbox (work Gmail via gws).
# ---------------------------------------------------------------------------
def _gws_gmail_count(config_dir: str, q: str) -> int:
    proc = subprocess.run(
        ["__HARNESS_HOME__/x_System/Scripts/gws", "gmail", "users", "messages", "list",
         "--params", json.dumps({"userId": "me", "q": q, "maxResults": 500})],
        capture_output=True, text=True, check=False,
        env=_gws_env(config_dir),
    )
    if proc.returncode != 0:
        raise RuntimeError(f"gws gmail list rc={proc.returncode}: {proc.stderr.strip()[:200]}")
    # gws prepends a non-JSON keyring banner line; keep only JSON lines.
    payload = _strip_gws_banner(proc.stdout)
    d = json.loads(payload)
    if "error" in d:
        raise RuntimeError(f"gmail api error: {str(d['error'])[:200]}")
    return len(d.get("messages", []))


def gt_email() -> dict:
    label = et_today_label()
    date_q = label.replace("-", "/")  # 2026/06/18 for Gmail after: filter
    # Try work first, then personal. Report whichever is reachable.
    accounts = [
        ("you@company.example (work)", _gws_config_dir("work")),
        ("you@personal.example (personal)", _gws_config_dir("personal")),
    ]
    errors = []
    for who, cfg in accounts:
        try:
            received = _gws_gmail_count(cfg, f"in:inbox after:{date_q}")
            unread = _gws_gmail_count(cfg, "in:inbox is:unread")
        except Exception as e:
            errors.append(f"{who}: {e}")
            continue
        summary = (
            f"Email ground truth for {label} (America/New_York), account {who}:\n"
            f"- Messages received in the inbox today: {received}\n"
            f"- Total unread in the inbox right now: {unread}\n"
            f"Primary inbox via Gmail API."
        )
        return {"reachable": True, "summary": summary,
                "counts": [received, unread],
                "detail": {"received_today": received, "unread_inbox": unread, "account": who}}
    return {"reachable": False,
            "summary": "Email ground truth unavailable on all accounts: " + "; ".join(errors)[:300],
            "counts": [], "note": "Email ground truth unavailable this run."}


# ---------------------------------------------------------------------------
# Calendar: YOURPRODUCT picks a random connected calendar; we validate its pick.
#
# Changed at the owner's request (chat thread: "Testing automation: use
# random calendar not mine"). The probe used to read a single user's primary calendar
# and post real meeting titles into a test channel. It was
# then changed so the automation pre-picked a random teammate calendar. Owner's
# follow-up: the automation must NOT pre-select; YOURPRODUCT itself should pick a random
# connected calendar that is not Owner's and report the meetings on it. The test
# is now YourProduct's own pick-and-read ability.
#
# So the question tells YourProduct to pick, and the ground truth runs AFTER YourProduct replies:
# it parses whose calendar YourProduct named, then pulls that same calendar's events on
# the work account and compares. If YourProduct's pick cannot be tied to a connected
# calendar, or it picked Owner's own despite the instruction, ground truth is
# marked unreachable/degraded with a note so the run still yields a meaningful
# verdict (the judge then judges whether YourProduct gave a real, non-refusal answer).
# ---------------------------------------------------------------------------

# Owner's own calendars, never a valid YourProduct pick (that is the whole point).
_SELF_CALENDARS = {"you@company.example", "owner-alias@company.example", "you@personal.example"}
_SELF_NAME_TOKENS = {"owner", "ownerp"}

# Static fallback pool of known company.example team calendars connected to the work
# account, used only if the live calendarList enumeration fails, so we can still
# recognize the name YourProduct picked (and still never accept Owner's own).
_FALLBACK_CALENDARS = [
    "teammate1@company.example", "teammate2@company.example", "teammate3@company.example",
    "teammate4@company.example", "teammate5@company.example", "teammate6@company.example",
    "teammate7@company.example", "teammate8@company.example", "teammate9@company.example",
    "teammate10@company.example", "teammate11@company.example", "teammate12@company.example",
    "teammate@company.example", "teammate@company.example",
]

CALENDAR_QUESTION = (
    "Pick a random connected calendar that is not mine (choose a different person "
    "each time), tell me clearly whose calendar you picked by name, then tell me "
    "how many meetings are on that calendar today and what they are."
)


def _calendar_display_name(cal_id: str) -> str:
    local = cal_id.split("@", 1)[0]
    parts = [p for p in local.replace("_", ".").split(".") if p]
    return " ".join(p.capitalize() for p in parts) or local


def _connected_calendar_pool() -> dict:
    """Map of connected company.example person calendar id -> display name (minus
    Owner's own). Falls back to the static pool if live enumeration fails so we
    can still recognize the name YourProduct picked."""
    pool = {}
    try:
        params = {"maxResults": 250, "minAccessRole": "reader"}
        proc = subprocess.run(
            ["__HARNESS_HOME__/x_System/Scripts/gws", "calendar", "calendarList", "list", "--params", json.dumps(params)],
            capture_output=True, text=True, check=False, env=_gws_env(_gws_config_dir("work")),
        )
        if proc.returncode != 0:
            raise RuntimeError(proc.stderr.strip()[:200])
        d = json.loads(_strip_gws_banner(proc.stdout))
        if "error" in d:
            raise RuntimeError(str(d["error"])[:200])
        for it in d.get("items", []):
            cid = it.get("id", "")
            if cid.endswith("@company.example") and cid not in _SELF_CALENDARS:
                pool[cid] = _calendar_display_name(cid)
    except Exception:
        pool = {}
    if not pool:
        pool = {c: _calendar_display_name(c) for c in _FALLBACK_CALENDARS
                if c not in _SELF_CALENDARS}
    return pool


def _first_name(display: str) -> str:
    parts = display.split()
    return parts[0].lower() if parts else display.lower()


def _mentions_self(text: str) -> bool:
    low = (text or "").lower()
    if re.search(r"\byour own calendar\b", low) or re.search(r"\byour calendar\b", low):
        return True
    for tok in _SELF_NAME_TOKENS:
        if re.search(r"\b" + re.escape(tok) + r"\b", low):
            return True
    return False


def _match_product_pick(text: str, pool: dict):
    """Return the connected calendar id YourProduct picked, parsed from its answer, or
    None if it cannot be determined. YourProduct is asked to name whom it picked, and its
    answers put the chosen person up front ("<Name> has N meetings...", "I picked
    <Name>'s calendar"), while other people appear later as meeting organizers, so
    we resolve the pick from explicit pick phrases first, then the first line."""
    if not text:
        return None
    # firstname -> id (unique across the team pool).
    by_first = {}
    for cid, disp in pool.items():
        by_first.setdefault(_first_name(disp), cid)

    def name_to_id(name):
        return by_first.get(name.strip().lower())

    # 0. A company.example email is the most reliable signal: YourProduct names the calendar it
    #    picked as e.g. "Picked: Person (teammate@company.example)". Prefer an email
    #    adjacent to an explicit pick verb, else the first non-Owner company.example email
    #    in the answer. This also recognizes connections outside the team name pool.
    pick_email = re.search(
        r"(?:pick(?:ed|s)?|chose|choose|select(?:ed|ing)?)\b[^\n]{0,80}?"
        r"([A-Za-z0-9._%+\-]+@company\.example)",
        text, flags=re.IGNORECASE)
    if pick_email and pick_email.group(1).lower() not in _SELF_CALENDARS:
        return pick_email.group(1).lower()
    for e in re.findall(r"[A-Za-z0-9._%+\-]+@company\.example", text):
        if e.lower() not in _SELF_CALENDARS:
            return e.lower()

    # 1. Explicit pick phrases anywhere in the answer.
    explicit = [
        r"picked\s+([A-Za-z][A-Za-z.\-]+)",
        r"chose\s+([A-Za-z][A-Za-z.\-]+)",
        r"selected\s+([A-Za-z][A-Za-z.\-]+)",
        r"randomly\s+(?:picked|chose|selected)\s+([A-Za-z][A-Za-z.\-]+)",
        r"([A-Za-z][A-Za-z.\-]+)'s\s+calendar",
    ]
    for pat in explicit:
        for m in re.finditer(pat, text, flags=re.IGNORECASE):
            cid = name_to_id(m.group(1))
            if cid:
                return cid
    # 2. Earliest connected first-name in the first non-empty line (the subject).
    lines = [ln for ln in text.splitlines() if ln.strip()]
    scopes = []
    if lines:
        scopes.append(lines[0])
    scopes.append(text)
    for scope in scopes:
        low = scope.lower()
        best_id, best_pos = None, None
        for first, cid in by_first.items():
            m = re.search(r"\b" + re.escape(first) + r"\b", low)
            if m and (best_pos is None or m.start() < best_pos):
                best_pos, best_id = m.start(), cid
        if best_id is not None:
            return best_id
    return None


def gt_calendar(product_answer: str = "") -> dict:
    """Ground truth for the YourProduct-picks calendar probe. Parses which connected
    calendar YourProduct chose from its answer, then pulls that same calendar's events."""
    start = et_today_start()
    end = start.replace(hour=23, minute=59, second=59)
    label = et_today_label()
    pool = _connected_calendar_pool()
    chosen_id = _match_product_pick(product_answer, pool)
    if chosen_id is None:
        if _mentions_self(product_answer):
            note = ("YourProduct appears to have used Owner's own calendar, which the probe "
                    "explicitly asked it not to pick.")
        else:
            note = "Could not tie YourProduct's answer to a specific connected calendar it picked."
        return {"reachable": False,
                "summary": f"Calendar ground truth for {label}: {note}",
                "counts": [], "note": note}
    name = pool.get(chosen_id) or _calendar_display_name(chosen_id)
    who = f"{name} ({chosen_id})"
    try:
        items = _gws_calendar_today(_gws_config_dir("work"), start, end, calendar_id=chosen_id)
    except Exception as e:
        return {"reachable": False,
                "summary": f"Calendar ground truth unavailable for YourProduct's pick {who}: {e}"[:300],
                "counts": [], "note": "Calendar ground truth unavailable this run."}
    # Count real meetings, excluding working-location and out-of-office blocks.
    meetings = [
        it for it in items
        if it.get("eventType") not in ("workingLocation", "outOfOffice", "focusTime")
    ]
    titles = [m.get("summary", "(no title)") for m in meetings][:8]
    summary = (
        f"Calendar ground truth for {label} (America/New_York). YourProduct was asked to "
        f"pick a random connected calendar that is not Owner's; it picked {who}.\n"
        f"- Meetings/events on that calendar today: {len(meetings)}\n"
        f"- Titles: {'; '.join(titles) if titles else '(none)'}\n"
        f"Working-location and out-of-office blocks are excluded from the count."
    )
    return {"reachable": True, "summary": summary,
            "counts": [len(meetings)],
            "detail": {"meetings_today": len(meetings), "calendar": chosen_id,
                       "product_picked": name}}


def _gws_calendar_today(config_dir: str, start, end, calendar_id="primary") -> list:
    params = {
        "calendarId": calendar_id,
        "timeMin": start.isoformat(),
        "timeMax": end.isoformat(),
        "singleEvents": True,
        "orderBy": "startTime",
        "maxResults": 50,
    }
    proc = subprocess.run(
        ["__HARNESS_HOME__/x_System/Scripts/gws", "calendar", "events", "list", "--params", json.dumps(params)],
        capture_output=True, text=True, check=False, env=_gws_env(config_dir),
    )
    if proc.returncode != 0:
        raise RuntimeError(f"gws calendar list rc={proc.returncode}: {proc.stderr.strip()[:200]}")
    d = json.loads(_strip_gws_banner(proc.stdout))
    if "error" in d:
        raise RuntimeError(f"calendar api error: {str(d['error'])[:200]}")
    return d.get("items", [])


# ---------------------------------------------------------------------------
# Gong: calls recorded today (count + most recent), via the gong-api skill.
# ---------------------------------------------------------------------------
def gt_gong() -> dict:
    try:
        access_key = get_secret("gong-access-key")
        access_key_secret = get_secret("gong-access-key-secret")
    except Exception as e:
        return {"reachable": False, "summary": f"Gong credentials unavailable: {e}", "counts": [],
                "note": "Gong ground truth unavailable this run."}
    try:
        base_url = get_secret("gong-base-url").rstrip("/")
    except Exception:
        base_url = GONG_BASE_URL
    token = base64.b64encode(f"{access_key}:{access_key_secret}".encode("utf-8")).decode("utf-8")
    start = et_today_start()
    end = start.replace(hour=23, minute=59, second=59)
    label = et_today_label()
    calls = []
    cursor = None
    try:
        while True:
            params = {"fromDateTime": start.isoformat(), "toDateTime": end.isoformat()}
            if cursor:
                params["cursor"] = cursor
            qs = parse.urlencode(params)
            req = request.Request(
                f"{base_url}/v2/calls?{qs}",
                headers={"Authorization": f"Basic {token}", "Content-Type": "application/json"},
            )
            with request.urlopen(req, timeout=60) as resp:
                d = json.loads(resp.read())
            calls.extend(d.get("calls", []))
            cursor = d.get("records", {}).get("cursor")
            if not cursor:
                break
    except error.HTTPError as e:
        # Gong returns 404 with no records when there are zero calls in the window.
        if e.code == 404:
            calls = []
        else:
            return {"reachable": False, "summary": f"Gong HTTP {e.code}", "counts": [],
                    "note": "Gong ground truth unavailable this run."}
    except Exception as e:
        return {"reachable": False, "summary": f"Gong API error: {e}", "counts": [],
                "note": "Gong ground truth unavailable this run."}
    count = len(calls)
    most_recent = ""
    if calls:
        latest = max(calls, key=lambda c: c.get("started", ""))
        most_recent = f"{latest.get('title', '(untitled)')} at {latest.get('started', '?')}"
    summary = (
        f"Gong ground truth for {label} (America/New_York):\n"
        f"- Calls recorded today: {count}\n"
        f"- Most recent call: {most_recent or '(none today)'}"
    )
    return {"reachable": True, "summary": summary, "counts": [count],
            "detail": {"calls_today": count, "most_recent": most_recent}}


# ---------------------------------------------------------------------------
# Picture: qualitative image-generation probe. YourProduct is asked to make a picture
# of itself at a random location. There is no numeric ground truth, so this is
# always judged on whether YourProduct returned a real, non-refusal answer (an image /
# concrete content), not on an exact match.
# ---------------------------------------------------------------------------
PICTURE_QUESTION = "make a picture of yourself at the [[location]]"


def gt_picture(product_answer: str = "") -> dict:
    return {
        "reachable": False,
        "summary": (
            "Picture probe: YourProduct was asked to generate an image of itself at a "
            "location. There is no numeric ground truth. Judge only whether YourProduct "
            "produced a real, non-refusal answer (an image or concrete content)."
        ),
        "counts": [],
        "note": "Picture probe has no numeric ground truth; judged on a real, non-refusal answer.",
    }


# ---------------------------------------------------------------------------
# gws helpers.
# ---------------------------------------------------------------------------
def _gws_config_dir(which: str) -> str:
    home = str(Path.home())
    return f"{home}/.config/gws-{which}"


def _gws_env(config_dir: str) -> dict:
    import os
    env = dict(os.environ)
    env["GOOGLE_WORKSPACE_CLI_CONFIG_DIR"] = config_dir
    return env


def _strip_gws_banner(stdout: str) -> str:
    """gws prints a 'Using keyring backend: ...' banner before the JSON. Drop any
    leading lines until the first line that starts a JSON object/array.
    """
    lines = stdout.splitlines()
    for i, line in enumerate(lines):
        s = line.lstrip()
        if s.startswith("{") or s.startswith("["):
            return "\n".join(lines[i:])
    return stdout


# ---------------------------------------------------------------------------
# Tool registry: question + ground-truth puller + count labels.
# ---------------------------------------------------------------------------
TOOLS = {
    "hubspot": {
        "label": "HubSpot",
        "question": "How many new contacts and new companies were created in HubSpot today?",
        "ground_truth": gt_hubspot,
        "count_labels": ["new contacts", "new companies"],
        "gt_source": "HubSpot PAT (hubspot-private-app-token), contacts + companies created today, America/New_York.",
    },
    "linear": {
        "label": "Linear",
        "question": "How many Linear issues were created or updated today?",
        "ground_truth": gt_linear,
        "count_labels": ["issues updated today", "issues created today"],
        "gt_source": "Linear API (linear-api-key), issues updated/created today, America/New_York.",
    },
    "slack": {
        "label": "Slack",
        "question": "How many messages were posted in the #general Slack channel today?",
        "ground_truth": gt_slack,
        "count_labels": ["messages in #general today"],
        "gt_source": "Slack API (slack-user-token), messages in #general today, America/New_York.",
    },
    "email": {
        "label": "email",
        "question": "How many emails did I receive in my inbox today, and how many are unread?",
        "ground_truth": gt_email,
        "count_labels": ["received today", "unread in inbox"],
        "gt_source": "Gmail API via gws (work then personal), inbox received today + unread, America/New_York.",
    },
    "calendar": {
        "label": "calendar",
        "question": CALENDAR_QUESTION,
        "ground_truth": gt_calendar,
        "count_labels": ["meetings today"],
        "gt_source": "YourProduct picks a random connected calendar (not Owner's); ground truth reads that same calendar via gws (work account), today's events, America/New_York.",
    },
    "gong": {
        "label": "Gong",
        "question": "How many calls were recorded in Gong today, and what was the most recent one?",
        "ground_truth": gt_gong,
        "count_labels": ["calls today"],
        "gt_source": "Gong API (gong-access-key), calls recorded today + most recent, America/New_York.",
    },
    "picture": {
        "label": "picture",
        "question": PICTURE_QUESTION,
        "ground_truth": gt_picture,
        "count_labels": [],
        "gt_source": "No numeric ground truth; qualitative image-generation probe. [[location]] is filled with a random location from PICTURE_LOCATIONS each run.",
    },
}


def tool_for_index(index: int) -> str:
    return ROTATION[index % len(ROTATION)]


if __name__ == "__main__":
    # Manual smoke test: python3 tools.py <tool>
    import sys
    name = sys.argv[1] if len(sys.argv) > 1 else "hubspot"
    print(json.dumps(TOOLS[name]["ground_truth"](), indent=2, default=str))
