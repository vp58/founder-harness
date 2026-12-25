#!/usr/bin/env python3
"""agent_quota.py: single source of truth for the shared agent rate-limit flag.

Prevent stale quota flags: a
24h rate-limit flag written by run-cron.sh (and duplicated, without reset-time
parsing, in invoke-agent.sh) was only ever cleared by a LATER SUCCESSFUL RUN.
When the provider's quota came back early (a human unlocked capacity, or the
provider's own reset landed before the 24h fallback), nothing re-checked the
flag and nothing let a human clear it, so a restored quota sat unused for up
to a full day.

This module is the one place that reads/writes
~/.local/state/harness/agent-quota.json. Both run-cron.sh and
invoke-agent.sh shell out to it instead of keeping their own inline copies.

Schema (backward compatible: old keys are untouched, new keys are additive):
{
  "codex": {
    "rate_limited": bool,
    "rate_limit_until": "YYYY-MM-DDTHH:MM:SSZ" | null,
    "consecutive_extensions": int,
    "provider": "codex" | "claude",       # new
    "model": str | null,                   # new, best-effort
    "observed_reset": "..." | null,        # new: the provider's own stated reset, if parsed
    "set_by": str | null,                   # new: job name / caller that flagged it
    "set_at": "..." | null,                 # new
    "last_probe_at": "..." | null,          # new
    "last_probe_result": str | null,        # new
    "cleared_reason": str | null,           # new: "expired" | "manual" | "probe" | "success"
    "cleared_at": "..." | null              # new
  },
  ...
}

CLI:
  agent_quota.py eligible <agent>          -> prints "eligible" or "rate_limited", exit 0/1
  agent_quota.py status [agent]            -> prints JSON (self-expiring: an
                                               agent whose window has passed is
                                               reported (and persisted) eligible)
  agent_quota.py flag <agent> [--output-file PATH] [--job NAME] [--model NAME]
                                            -> marks rate-limited, honoring a
                                               provider-stated reset time found
                                               in --output-file, else 24h
  agent_quota.py clear <agent> [--reason TEXT]
                                            -> manual clear verb (no hand-editing json)
  agent_quota.py rate-limited --file PATH [--file PATH]
                                            -> exit 0 iff the output is a quota refusal
  agent_quota.py zero-effect <agent> --file PATH [--file PATH]
                                            -> exit 0 iff the output proves the
                                               worker never acted (wrapper receipt or Codex)
  agent_quota.py probe <agent> [--timeout SECS]
                                            -> cheap bounded liveness call; clears
                                               the flag early if capacity is back,
                                               re-flags if still limited, leaves
                                               alone on an unrelated/transient error
  agent_quota.py probe-due [--timeout SECS]
                                            -> scheduler entry point:
                                               probes every agent that is both
                                               rate_limited and due (its stated
                                               reset has passed, or >=12h since
                                               its last probe/never probed while
                                               limited). No-op if nothing is due
                                               or if host load is extreme. Wired
                                               to a LaunchAgent via run-cron.sh so
                                               a parked flag can never again sit
                                               stale for days.
"""
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(next(p for p in _Path(__file__).resolve().parents if (p / "x_System").is_dir()) / "x_System/Scripts"))
import owner_settings as _owner_settings      # the owner's time zone (owner.yaml), read each time this runs
import argparse
import datetime
import json
import os
import re
import subprocess
import sys

try:
    from zoneinfo import ZoneInfo
except Exception:
    ZoneInfo = None

STATE_DIR = os.path.join(os.path.expanduser("~"), ".local", "state", "harness")
QUOTA_FILE = os.environ.get("AGENT_QUOTA_FILE", os.path.join(STATE_DIR, "agent-quota.json"))
AGENTS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "agents")

DEFAULT_STATE = {
    "rate_limited": False,
    "rate_limit_until": None,
    "consecutive_extensions": 0,
    "provider": None,
    "model": None,
    "observed_reset": None,
    "set_by": None,
    "set_at": None,
    "last_probe_at": None,
    "last_probe_result": None,
    "cleared_reason": None,
    "cleared_at": None,
}

# The one rate-limit signature run-cron.sh and invoke-agent.sh use (via the
# `rate-limited` verb below, never an inline copy).
#
# Codex CLI can print its quota refusal with
# a TYPOGRAPHIC apostrophe ("You\u2019ve hit your usage limit") where every
# earlier version printed a straight one. The old literal "you've" stopped
# matching, so thirteen scheduled jobs recorded a weekly codex quota refusal as
# a hard_error, Codex may remain eligible for repeated selection until the
# quota reset. `you.{0,3}ve` accepts any apostrophe form, including the
# three-byte UTF-8 sequence when grep runs under launchd's C locale.
#
# Claude Code can print "You've hit your weekly limit ·
# resets 12pm (America/New_York)" on STDOUT. A regex allowing only "usage" as
# the qualifier and run-cron.sh only scanned stderr, so eleven claude jobs
# (e.g. daily-digest, weekly-briefing, morning-pulse, task-helper, ...)
# were recorded as hard_error instead of a quota deferral. Any one-word
# qualifier (usage, weekly, session, 5-hour, Opus) now matches, and callers
# pass both the stdout and stderr captures.
RATE_LIMIT_REGEX = (
    r"you.{0,3}ve hit your ([\w-]+ )?limit|claude usage limit reached|"
    r"weekly usage limit reached|not included in your weekly usage|"
    r"approaching usage limit|enhance.your.calm"
)
RATE_LIMIT_PATTERN = re.compile(RATE_LIMIT_REGEX, re.IGNORECASE)

# Every action a `codex exec` worker takes is printed to its transcript under
# one of these headers: a shell command ("exec"), a file edit ("apply patch"),
# an MCP tool ("mcp: <server>/<tool> started"), a web search, or a model turn
# ("codex", "tokens used"). A codex transcript with NONE of them never reached
# the model, so it cannot have acted, and retrying the same prompt on another
# backend cannot duplicate any effect. That is the proof the in-run fallback
# (run-cron.sh, invoke-agent.sh) requires before it replays a prompt.
CODEX_EFFECT_PATTERN = re.compile(
    r"^(exec|codex|apply patch|tokens used|context compacted)\s*$|"
    r"^mcp: \S+ started|^web search:|^tool call",
    re.MULTILINE,
)
CODEX_SESSION_PATTERN = re.compile(r"^OpenAI Codex v\S+\s*$[\s\S]*?^session id: \S+", re.MULTILINE)


def now_utc():
    return datetime.datetime.now(datetime.timezone.utc)


def _fmt(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def load():
    try:
        with open(QUOTA_FILE) as f:
            d = json.load(f)
    except Exception:
        d = {}
    return d


def save(d):
    # Readers (job_outcome.legacy_quota_status) treat a missing backend entry as
    # "unknown" and refuse to admit it, so a first-ever flag of one backend must
    # never leave its peer absent and thereby block BOTH.
    for name in ("codex", "claude", "cursor", "agy"):
        if not isinstance(d.get(name), dict):
            d[name] = dict(DEFAULT_STATE)
    os.makedirs(STATE_DIR, exist_ok=True)
    tmp = QUOTA_FILE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(d, f, indent=2)
    os.replace(tmp, QUOTA_FILE)


def get_agent(d, agent):
    a = dict(DEFAULT_STATE)
    a.update(d.get(agent, {}))
    return a


_MONTHS = {m: i + 1 for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}

# Local wall-clock zone a provider's untagged reset date is interpreted in.
LOCAL_RESET_TZ = os.environ.get("AGENT_QUOTA_RESET_TZ", _owner_settings.time_zone())


def _parse_dated_reset(text, ref_now):
    """Parse a WEEKLY/dated provider reset such as codex's
    'try again at Sep 20th, 2026 3:35 PM' (no timezone given).

    A Codex weekly quota reset can be several days
    out. If only the intraday 'resets 12pm (America/New_York)' shape is understood,
    so the flag fell back to a flat 24h. The agent then became eligible again the
    next day, was selected first, burned that run on a backend that still could
    not answer, and re-flagged for another 24h. That repeats once per day for the
    whole outage, costing one real run each time. Honouring the stated date keeps
    the agent parked until it can genuinely serve.

    The provider states no zone, so it is read as local wall-clock. Precision is
    not critical in either direction: undershooting simply re-flags on the next
    failure, and overshooting only means the surviving backend is used longer.
    """
    m = re.search(
        r"try again at\s+([A-Za-z]{3,9})\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})"
        r"(?:\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm))?",
        text[-20000:],
        re.IGNORECASE,
    )
    if not m:
        return None, None
    try:
        month = _MONTHS.get(m.group(1)[:3].lower())
        if not month:
            return None, None
        hh = int(m.group(4)) % 12 + (12 if (m.group(6) or "am").lower() == "pm" else 0) if m.group(4) else 0
        mm = int(m.group(5) or 0)
        tz = ZoneInfo(LOCAL_RESET_TZ)
        cand = datetime.datetime(int(m.group(3)), month, int(m.group(2)), hh, mm, tzinfo=tz)
        parsed_utc = cand.astimezone(datetime.timezone.utc) + datetime.timedelta(minutes=5)
        # A reset already in the past proves nothing about current availability.
        if parsed_utc <= ref_now:
            return None, None
        # Never park an agent indefinitely on one parsed string.
        if parsed_utc > ref_now + datetime.timedelta(days=14):
            return None, None
        return parsed_utc, "until provider-stated reset at " + cand.strftime("%Y-%m-%d %H:%M %Z")
    except Exception:
        return None, None


def _parse_claude_dated_reset(text, ref_now):
    """Parse Claude Code's weekly reset shape, e.g.
    'resets Oct 10 at 12pm (America/New_York)' or
    'resets Oct 10, 2026 at 3:30pm (America/New_York)'.

    If Claude exhausts its weekly pool and this shape is not
    understood, a flagged Claude falls back to a flat 24h. Same safety
    rules as _parse_dated_reset: a reset in the past or more than 14 days out
    is ignored.
    """
    m = re.search(
        r"resets\s+([A-Za-z]{3,9})\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?(?:\s+(\d{4}))?\s+at\s+"
        r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)\s*\(([A-Za-z_]+/[A-Za-z_]+)\)",
        text[-20000:],
        re.IGNORECASE,
    )
    if not m:
        return None, None
    try:
        month = _MONTHS.get(m.group(1)[:3].lower())
        if not month:
            return None, None
        tz = ZoneInfo(m.group(7))
        year = int(m.group(3)) if m.group(3) else ref_now.astimezone(tz).year
        hh = int(m.group(4)) % 12 + (12 if m.group(6).lower() == "pm" else 0)
        mm = int(m.group(5) or 0)
        cand = datetime.datetime(year, month, int(m.group(2)), hh, mm, tzinfo=tz)
        if not m.group(3) and cand.astimezone(datetime.timezone.utc) < ref_now - datetime.timedelta(days=180):
            cand = cand.replace(year=year + 1)
        parsed_utc = cand.astimezone(datetime.timezone.utc) + datetime.timedelta(minutes=5)
        if parsed_utc <= ref_now or parsed_utc > ref_now + datetime.timedelta(days=14):
            return None, None
        return parsed_utc, "until provider-stated reset at " + cand.strftime("%Y-%m-%d %H:%M %Z")
    except Exception:
        return None, None


def parse_reset_time(text, ref_now=None):
    """Extract a provider-stated reset time like
    'resets 12pm (America/New_York)' from CLI error text. Returns a UTC
    datetime + a human note, or (None, None) if nothing is found/parseable.
    Same regex run-cron.sh's flag_rate_limit already used; kept here so both
    callers share one implementation instead of drifting.
    """
    if not text or not ZoneInfo:
        return None, None
    ref_now = ref_now or now_utc()
    dated = _parse_dated_reset(text, ref_now)
    if dated != (None, None):
        return dated
    dated = _parse_claude_dated_reset(text, ref_now)
    if dated != (None, None):
        return dated
    if re.search(r"resets\s+[A-Za-z]{3,9}\.?\s+\d{1,2}", text[-20000:], re.IGNORECASE):
        # A dated reset that is past or out of range must not be misread as an
        # intraday "resets 12pm" by the parser below.
        return None, None
    m = re.search(
        r"resets\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm)\s*\(([A-Za-z_]+/[A-Za-z_]+)\)",
        text[-20000:],
        re.IGNORECASE,
    )
    if not m:
        return None, None
    try:
        hh = int(m.group(1)) % 12 + (12 if m.group(3).lower() == "pm" else 0)
        mm = int(m.group(2) or 0)
        tz = ZoneInfo(m.group(4))
        local_now = ref_now.astimezone(tz)
        cand = local_now.replace(hour=hh, minute=mm, second=0, microsecond=0)
        if cand <= local_now:
            cand += datetime.timedelta(days=1)
        parsed_utc = cand.astimezone(datetime.timezone.utc) + datetime.timedelta(minutes=5)
        note = "until reset at " + cand.strftime("%Y-%m-%d %H:%M %Z")
        return parsed_utc, note
    except Exception:
        return None, None


def is_eligible_now(a, ref_now=None):
    """True if the agent is usable right now. Self-expiring: a past
    rate_limit_until means eligible, with no write required to know that."""
    if not a.get("rate_limited"):
        return True
    until = a.get("rate_limit_until")
    if not until:
        return True
    ref_now = ref_now or now_utc()
    try:
        u = datetime.datetime.fromisoformat(until.replace("Z", "+00:00"))
        return u < ref_now
    except Exception:
        return True


def _codex_on_credits(job=None):
    """True when the next Codex call could only be paid from credits (policy:
    never auto-use paid credits). Missing guard is not permission."""
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import codex_allowance
        return codex_allowance.is_blocked(job=job, alert=True)
    except Exception:
        return True, None


def cmd_eligible(args):
    d = load()
    a = get_agent(d, args.agent)
    ref_now = now_utc()
    if args.agent == "codex":
        blocked, snap = _codex_on_credits(job=os.environ.get("JOB_NAME"))
        if blocked:
            if not snap:
                print("unverified")
                return 1
            a["rate_limited"] = True
            a["rate_limit_until"] = (snap or {}).get("blocked_until") and _fmt(
                datetime.datetime.fromisoformat(snap["blocked_until"]))
            a["observed_reset"] = "subscription allowance used up; credits blocked by rule"
            a["set_by"] = "codex_allowance"
            a["set_at"] = _fmt(ref_now)
            a["cleared_reason"] = None
            a["cleared_at"] = None
            d[args.agent] = a
            save(d)
            print("rate_limited")
            return 1
    if is_eligible_now(a, ref_now):
        # Self-expiring + self-healing: if the window has passed, persist the
        # clear so the state file reflects reality instead of staying stale
        # until some later successful run happens to touch it.
        if a.get("rate_limited"):
            a["rate_limited"] = False
            a["cleared_reason"] = "expired"
            a["cleared_at"] = _fmt(ref_now)
            d[args.agent] = a
            save(d)
        print("eligible")
        return 0
    print("rate_limited")
    return 1


def cmd_status(args):
    d = load()
    if args.agent:
        print(json.dumps(get_agent(d, args.agent), indent=2))
    else:
        merged = {agent: get_agent(d, agent) for agent in set(list(d.keys()) + ["codex", "claude", "cursor", "agy"])}
        print(json.dumps(merged, indent=2))
    return 0


def cmd_flag(args):
    d = load()
    a = get_agent(d, args.agent)
    ref_now = now_utc()
    if a.get("rate_limited"):
        a["consecutive_extensions"] = a.get("consecutive_extensions", 0) + 1
    else:
        a["consecutive_extensions"] = 0

    output_text = None
    for path in (args.output_file or []):
        if path and os.path.isfile(path):
            try:
                output_text = (output_text or "") + open(path, errors="ignore").read() + "\n"
            except Exception:
                pass

    parsed_utc, note = parse_reset_time(output_text, ref_now)
    if parsed_utc:
        until = parsed_utc
    else:
        until = ref_now + datetime.timedelta(hours=24)
        note = "for 24h (no provider reset time found)"

    a["rate_limited"] = True
    a["rate_limit_until"] = _fmt(until)
    a["provider"] = args.agent
    a["model"] = args.model
    a["observed_reset"] = note
    a["set_by"] = args.job
    a["set_at"] = _fmt(ref_now)
    a["cleared_reason"] = None
    a["cleared_at"] = None
    d[args.agent] = a
    save(d)
    print(f"flagged {args.agent} rate-limited {note}")
    return 0


def cmd_clear(args):
    d = load()
    a = get_agent(d, args.agent)
    ref_now = now_utc()
    a["rate_limited"] = False
    a["rate_limit_until"] = None
    a["consecutive_extensions"] = 0
    a["cleared_reason"] = args.reason or "manual"
    a["cleared_at"] = _fmt(ref_now)
    d[args.agent] = a
    save(d)
    print(f"cleared {args.agent} ({a['cleared_reason']})")
    return 0


def _run_probe(agent, timeout, d=None):
    """Cheap bounded liveness probe, shared by `probe` and `probe-due`. Never a
    purchase or heavy call: a single trivial prompt through the agent's own
    backend script (subscription auth only, same as every other caller of
    agents/<agent>.sh; never an API key), capped at `timeout` seconds, output
    limited so a slow/verbose agent can't run up cost. Clears the flag early
    if capacity is back, re-flags (honoring any reset time in the probe
    output) if still limited, and leaves the existing flag untouched on any
    other error (a probe failure is not proof of anything except that this
    one call failed). Returns (exit_code, message). `d` lets a caller that
    already holds the loaded dict (e.g. probe-due iterating several agents)
    avoid a redundant load/save race; a fresh load() is used when omitted."""
    if agent not in ("codex", "claude", "cursor", "agy"):
        return 2, "probe_error: unknown backend"
    backend = os.path.join(AGENTS_DIR, f"{agent}.sh")
    ref_now = now_utc()
    d = load() if d is None else d
    a = get_agent(d, agent)

    if agent == "codex" and _codex_on_credits(job="probe")[0]:
        # Never probe into paid credits: a successful probe on credits would
        # clear the flag and put every Codex job back on credits.
        return 1, "rate_limited"

    def record_probe(result):
        a["last_probe_at"] = _fmt(ref_now)
        a["last_probe_result"] = result
        d[agent] = a
        save(d)

    if not os.path.isfile(backend) or not os.access(backend, os.X_OK):
        record_probe("backend_missing")
        return 2, "probe_error: backend missing"

    prompt = "Reply with exactly the word: pong"
    try:
        proc = subprocess.run(
            [backend, prompt],
            env=dict(os.environ, ROUTER_BACKGROUND="1"),
            stdin=subprocess.DEVNULL, capture_output=True,
            text=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        record_probe("timeout")
        return 2, "probe_error: timeout"
    except Exception as e:
        record_probe(f"error:{e}")
        return 2, f"probe_error: {e}"

    combined = (proc.stdout or "") + (proc.stderr or "")
    if proc.returncode == 0 and proc.stdout.strip().lower() == "pong" and not RATE_LIMIT_PATTERN.search(combined):
        a["rate_limited"] = False
        a["rate_limit_until"] = None
        a["consecutive_extensions"] = 0
        a["cleared_reason"] = "probe"
        a["cleared_at"] = _fmt(ref_now)
        record_probe("eligible")
        return 0, "eligible"

    if agent != "claude" and RATE_LIMIT_PATTERN.search(combined):
        # Claude cooldowns belong to profiles, never every seat in a family.
        parsed_utc, note = parse_reset_time(combined, ref_now)
        until = parsed_utc or (ref_now + datetime.timedelta(hours=24))
        a["rate_limited"] = True
        a["rate_limit_until"] = _fmt(until)
        a["observed_reset"] = note or "for 24h (no provider reset time found)"
        a["provider"] = agent
        a["set_by"] = "probe"
        a["set_at"] = _fmt(ref_now)
        record_probe("still_rate_limited")
        return 1, "rate_limited"

    # Non-rate-limit error (auth issue, transient network blip, etc). Do not
    # touch the existing flag either way; this probe proved nothing about quota.
    record_probe(f"inconclusive_exit_{proc.returncode}")
    return 3, "inconclusive"


def cmd_probe(args):
    code, msg = _run_probe(args.agent, args.timeout)
    print(msg)
    return code


# Hard ceiling on how long a parked flag may go unchecked, independent of any
# provider-stated reset time. Recheck parked providers regularly so a quota
# flag cannot remain stale indefinitely after its stated reset.
# Every `rate_limited` entry in this
# file, for every provider, is bounded by this ceiling.
MAX_PARK_HOURS = 12


def probe_is_due(a, ref_now):
    """True if a rate_limited agent should be probed now: its own stated
    reset time has passed (is_eligible_now already self-clears that case, but
    a probe-due caller wants to confirm live rather than trust a guessed
    reset), or it has gone MAX_PARK_HOURS since the last probe (or has never
    been probed while limited)."""
    if not a.get("rate_limited"):
        return False
    until = a.get("rate_limit_until")
    if until:
        try:
            u = datetime.datetime.fromisoformat(until.replace("Z", "+00:00"))
            if u <= ref_now:
                return True
        except Exception:
            pass
    last = a.get("last_probe_at")
    if not last:
        return True
    try:
        last_dt = datetime.datetime.fromisoformat(last.replace("Z", "+00:00"))
    except Exception:
        return True
    return (ref_now - last_dt) >= datetime.timedelta(hours=MAX_PARK_HOURS)


def _host_load_extreme():
    """Skip/defer probing under extreme host load rather than add one more
    process to an already struggling machine. Uses `uptime`'s 1-minute load
    average against the core count; a probe is cheap but not free, and this
    job runs unattended and must never be the straw that times out something
    more important. Any error reading load is NOT treated as extreme (fail
    open on the check, not on the probe itself skipping real work silently
    forever); a parked flag will simply be retried on the next scheduled run."""
    try:
        load1 = os.getloadavg()[0]
        cores = os.cpu_count() or 1
        return load1 > (cores * 2.5)
    except Exception:
        return False


def cmd_probe_due(args):
    """Scheduler-facing entry point: probe every tracked agent that is both
    rate_limited and due (see probe_is_due), skipping cleanly if the host is
    under extreme load. Intended to be invoked frequently and cheaply by a
    LaunchAgent via run-cron.sh; it is a no-op (prints a JSON summary, exits 0)
    whenever nothing is due, so running it hourly costs nothing extra."""
    ref_now = now_utc()
    d = load()
    agents = sorted(set(list(d.keys()) + ["codex", "claude", "cursor", "agy"]))
    summary = {"checked": agents, "probed": [], "skipped_load": False, "results": {}}
    if _host_load_extreme():
        summary["skipped_load"] = True
        print(json.dumps(summary, indent=2))
        return 0
    any_error = False
    for agent in agents:
        a = get_agent(d, agent)
        if not probe_is_due(a, ref_now):
            continue
        summary["probed"].append(agent)
        code, msg = _run_probe(agent, args.timeout, d=d)
        summary["results"][agent] = msg
        if code == 2:
            any_error = True
    print(json.dumps(summary, indent=2))
    return 1 if any_error else 0


def _read(paths):
    text = ""
    for path in paths or []:
        try:
            with open(path, encoding="utf-8", errors="replace") as handle:
                text += handle.read() + "\n"
        except OSError:
            pass
    return text


def cmd_rate_limited(args):
    """Exit 0 iff the given worker output carries a provider quota refusal."""
    return 0 if RATE_LIMIT_PATTERN.search(_read(args.file)) else 1


def cmd_provider_limit(args):
    # A diagnostic can park a backend but cannot release a worker start.
    lines = _read(args.file).strip().splitlines()
    return 0 if lines and re.match(r"^ERROR: ", lines[-1], re.I) and RATE_LIMIT_PATTERN.match(lines[-1][7:]) else 1


def cmd_claude_result(args):
    """Restore text stdout; distinguish a first-request refusal from a mid-run error.

    A Claude print-mode text response, even one line of quota prose, cannot
    prove a lack of effects. Require a provider error and a complete zero-token
    result. Never retry on a malformed, missing or partial result.
    """
    with open(args.path, encoding="utf-8", errors="replace") as stream:
        raw = stream.read()
    try:
        data = json.loads(raw)
        if not isinstance(data, dict) or data.get("type") != "result":
            raise ValueError
    except ValueError:
        print(raw, end="")
        return 1
    result = data.get("result")
    if not isinstance(result, str):
        result = "\n".join(str(x) for x in (data.get("errors") or []))
    print(result)
    if data.get("is_error") is not True:
        return 0 if data.get("is_error") is False and isinstance(data.get("result"), str) else 1
    quota = bool(RATE_LIMIT_PATTERN.match(result)) or data.get("api_error_status") == 429
    auth = data.get("api_error_status") == 401 or bool(re.match(
        r"^(?:Not logged in\b|Invalid API key\b|API Error: 401\b)", result, re.I))
    usage = data.get("usage")
    turns = data.get("num_turns")
    if (args.code == 1 and type(turns) is int and turns in (0, 1)
            and isinstance(usage, dict) and data.get("modelUsage") == {}
            and all(type(usage.get(k)) is int and usage[k] == 0 for k in
                    ("input_tokens", "output_tokens", "cache_read_input_tokens",
                     "cache_creation_input_tokens"))
            and not any((usage.get("server_tool_use") or {}).values())):
        if quota:
            return 75
        if auth:
            return 78
    return 76 if quota else 1


def cmd_zero_effect(args):
    """Trust a private launcher receipt, never an exit code or stdout alone."""
    if args.code is not None and (args.code in (0, 3, 124) or args.code >= 128):
        return 1
    if args.receipt:
        with open(args.receipt, "rb") as stream:
            receipt = stream.read()
        if receipt:
            if args.code in (75, 78, 127) and receipt == f"{args.agent}:{args.code}:refused\n".encode():
                print("zero_effect: launcher confirmed refusal")
                return 0
            return 1
    if args.agent != "codex" or args.code not in (None, 1):
        return 1
    # Read every stream strictly. An unreadable file, a truncated banner, a
    # final answer on stdout or an unknown terminal event vetoes a replay.
    streams = []
    for path in args.file:
        with open(path, encoding="utf-8") as handle:
            streams.append(handle.read())
    text = streams[0]
    if (any(streams[1:]) or not CODEX_SESSION_PATTERN.match(text)
            or CODEX_EFFECT_PATTERN.search(text)):
        return 1
    # After the final prompt hook, accept only a terminal first-request
    # diagnostic. Unknown new action headers must not become permission.
    if not re.search(r"^hook: UserPromptSubmit Completed\nERROR: [^\n]+\n?\Z", text, re.M):
        return 1
    print("zero_effect: codex first-request refusal")
    return 0


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)

    pe = sub.add_parser("eligible")
    pe.add_argument("agent")
    pe.set_defaults(func=cmd_eligible)

    ps = sub.add_parser("status")
    ps.add_argument("agent", nargs="?")
    ps.set_defaults(func=cmd_status)

    pf = sub.add_parser("flag")
    pf.add_argument("agent")
    pf.add_argument("--output-file", action="append", default=None)
    pf.add_argument("--job", default=None)
    pf.add_argument("--model", default=None)
    pf.set_defaults(func=cmd_flag)

    pc = sub.add_parser("clear")
    pc.add_argument("agent")
    pc.add_argument("--reason", default=None)
    pc.set_defaults(func=cmd_clear)

    pp = sub.add_parser("probe")
    pp.add_argument("agent")
    pp.add_argument("--timeout", type=int, default=20)
    pp.set_defaults(func=cmd_probe)

    ppd = sub.add_parser("probe-due")
    ppd.add_argument("--timeout", type=int, default=20)
    ppd.set_defaults(func=cmd_probe_due)

    pr = sub.add_parser("rate-limited")
    pr.add_argument("--file", action="append", required=True)
    pr.set_defaults(func=cmd_rate_limited)

    pl = sub.add_parser("provider-limit")
    pl.add_argument("--file", action="append", required=True)
    pl.set_defaults(func=cmd_provider_limit)

    result = sub.add_parser("claude-result")
    result.add_argument("path")
    result.add_argument("code", type=int)
    result.set_defaults(func=cmd_claude_result)

    pz = sub.add_parser("zero-effect")
    pz.add_argument("--receipt")
    pz.add_argument("--code", type=int)
    pz.add_argument("agent")
    pz.add_argument("--file", action="append", required=True)
    pz.set_defaults(func=cmd_zero_effect)

    args = p.parse_args()
    sys.exit(args.func(args))


if __name__ == "__main__":
    main()
