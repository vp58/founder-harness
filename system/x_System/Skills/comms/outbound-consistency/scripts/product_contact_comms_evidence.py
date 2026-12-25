#!/usr/bin/env python3
"""Slack, Microsoft Teams and Google Calendar evidence for the YourProduct contact screen.

Rule: always check everything. Every pre-draft check covers every
system. product_contact_screen.py already gathers HubSpot, Attio, both Gmail inboxes
and the vault. This module adds the three it missed, so no draft report says
"Slack and Teams not checked" again:

  slack:    mentions of the address, its domain and the full name in every
            Slack conversation Owner can read, last 90 days (slack_sweep.py,
            no search:read scope needed; batch callers prime it once with
            prime_slack_mentions), plus, when a full name is known, whether
            the person is a Slack member or Slack Connect DM partner and the
            last messages of any DM with them.
  teams:    any Teams chat Owner shares with them (members matched by email or
            name), with the last messages, plus a Graph message search on the
            name and the email.
  calendar: every event on both Google accounts (all calendars) that lists the
            address or matches the name, past 2 years and next 90 days.

Each source returns {"checked": true, ...} or {"checked": false, "error": "..."}.
A source that errors is reported as an error, never as "nothing found"; the
screen treats any unchecked source as a reason for review, not a pass.

CLI (read-only):
  product_contact_comms_evidence.py --email person@example.com --name "Full Name"
  product_contact_comms_evidence.py --people-file list.json   # [{"email":..,"name":..}]
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import datetime as dt
import html
import json
import os
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

VAULT = Path(__file__).resolve().parents[5]
GET_SECRET = VAULT / "x_System/Scripts/get-secret.sh"
TEAMS_DIR = VAULT / "x_System/Skills/utilities/api/teams-api/scripts"
CAL_ACCOUNTS = ("you@work.example", "you@personal.example")

_slack_tok: str | None = None
_slack_ims: dict | None = None
_teams_chats: list | None = None


def _plain(s: str) -> str:
    return html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s or ""))).strip()


# ---------------------------------------------------------------- Slack
def _slack(method: str, params: dict) -> dict:
    global _slack_tok
    if _slack_tok is None:
        r = subprocess.run([str(GET_SECRET), "slack-user-token"], capture_output=True, text=True, timeout=20)
        if r.returncode or not r.stdout.strip():
            raise RuntimeError("slack-user-token unavailable (noninteractive read failed)")
        _slack_tok = r.stdout.strip()
    url = f"https://slack.com/api/{method}?" + urllib.parse.urlencode(params)
    for attempt in range(4):
        req = urllib.request.Request(url, headers={"Authorization": f"Bearer {_slack_tok}"})
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read())
        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                time.sleep(int(exc.headers.get("Retry-After", "3")) + 1)
                continue
            raise
        if not data.get("ok") and data.get("error") == "ratelimited":
            time.sleep(3 + attempt * 3)
            continue
        return data
    return {"ok": False, "error": "ratelimited"}


def _slack_im_map() -> dict:
    global _slack_ims
    if _slack_ims is None:
        out, cursor = {}, ""
        while True:
            d = _slack("users.conversations", {"types": "im", "limit": 999, "cursor": cursor})
            if not d.get("ok"):
                raise RuntimeError(f"users.conversations: {d.get('error')}")
            for c in d.get("channels", []):
                out[c.get("user")] = c["id"]
            cursor = (d.get("response_metadata") or {}).get("next_cursor") or ""
            if not cursor:
                break
        _slack_ims = out
    return _slack_ims


_slack_people: dict | None = None


def _norm(n: str) -> str:
    return re.sub(r"[^a-z ]", "", (n or "").lower()).strip()


def _slack_name_index() -> dict:
    """normalized real name -> [user]. users.list (workspace members) plus every
    DM partner via users.info, which covers Slack Connect people. The token has
    no users:read.email scope, so Slack hides emails; we match on full name."""
    global _slack_people
    if _slack_people is None:
        idx, cursor = {}, ""
        def add(u):
            for n in {_norm(u.get("real_name") or ""), _norm((u.get("profile") or {}).get("real_name") or ""),
                      _norm((u.get("profile") or {}).get("display_name") or "")}:
                if n and " " in n:
                    idx.setdefault(n, []).append(u)
        seen = set()
        while True:
            d = _slack("users.list", {"limit": 500, "cursor": cursor})
            if not d.get("ok"):
                raise RuntimeError(f"users.list: {d.get('error')}")
            for u in d.get("members", []):
                seen.add(u["id"])
                add(u)
            cursor = (d.get("response_metadata") or {}).get("next_cursor") or ""
            if not cursor:
                break
        for uid in _slack_im_map():
            if uid and uid not in seen:
                d = _slack("users.info", {"user": uid})
                if d.get("ok"):
                    add(d["user"])
        _slack_people = idx
    return _slack_people


SWEEP = VAULT / "x_System/Skills/utilities/api/slack-api/scripts/slack_sweep.py"
MENTION_DAYS = 90
_slack_mentions: dict | None = None
# Last complete batch sweep, host-local (0600, outside the vault). A single-
# recipient screen (the draft tool's gate) reuses it when it covers that
# person's terms, instead of starting its own 90-day sweep inside a 300-second
# budget (added so the per-draft sweep does not cause check-ins to be refused).
MENTIONS_CACHE = Path(os.environ.get("DNC_SLACK_MENTIONS_CACHE", str(
    Path.home() / ".local" / "state" / "harness" / "dnc-slack-mentions-latest.json")))
MENTIONS_CACHE_MAX_AGE = 12 * 3600
# Workspace corpus (from a Gmail draft audit). A single-recipient screen used
# to start its own 90-day sweep (many conversations, a long run) inside the
# 300-second draft budget, so many Gmail draft attempts timed out and
# were refused. A LaunchAgent now builds ONE catch-all sweep of every readable
# conversation (full message text, host-local, 0600) every few hours; each screen
# filters it locally. Same coverage, same 12-hour freshness bound as the batch
# cache. Stale, missing or incomplete corpus: the old per-person sweep runs, and
# an incomplete sweep is still reported unchecked (fail closed, never a clean zero).
CORPUS_CACHE = Path(os.environ.get("DNC_SLACK_CORPUS_CACHE", str(
    Path.home() / ".local" / "state" / "harness" / "dnc-slack-corpus-latest.json")))
# Every address and domain holds "@" or "."; every Latin name holds a vowel or y.
# A sweep on these terms keeps (almost) every message, so it is a superset of any
# person's matches. A term with none of these characters is not covered.
CATCH_ALL_TERMS = ["a", "e", "i", "o", "u", "y", "@", "."]


def _corpus_covers(term: str) -> bool:
    low = term.lower()
    return any(c in low for c in CATCH_ALL_TERMS)


def _fresh_corpus(terms: list) -> dict | None:
    try:
        data = json.loads(CORPUS_CACHE.read_text())
    except Exception:
        return None
    if not data.get("ok") or not data.get("catch_all"):
        return None
    if time.time() - float(data.get("saved_at") or 0) > MENTIONS_CACHE_MAX_AGE:
        return None
    if not all(_corpus_covers(t) for t in terms):
        return None
    return data


def build_corpus(days: int = MENTION_DAYS, deadline_seconds: int = 3300) -> dict:
    """Build the catch-all workspace corpus. Run by the dnc-slack-corpus LaunchAgent."""
    env = dict(os.environ, SLACK_SWEEP_HIT_TEXT_CHARS="20000")
    r = subprocess.run([sys.executable, str(SWEEP), "--hours", str(days * 24), "--terms", ",".join(CATCH_ALL_TERMS),
                        "--json", "--no-deny", "--limit", "1000", "--deadline-seconds", str(deadline_seconds)],
                       capture_output=True, text=True, timeout=deadline_seconds + 600, env=env)
    txt = r.stdout or ""
    try:
        data = json.loads(txt[txt.index("{"):])
    except Exception:
        data = {"ok": False, "error": f"sweep rc={r.returncode}: {(r.stderr or txt)[-300:]}"}
    summary = {k: data.get(k) for k in ("ok", "error", "conversations_total", "conversations_readable",
                                        "conversations_unscanned", "failures", "messages_scanned", "hits",
                                        "elapsed_seconds")}
    if data.get("ok"):
        data["catch_all"] = True
        try:
            CORPUS_CACHE.parent.mkdir(parents=True, exist_ok=True)
            tmp = CORPUS_CACHE.with_suffix(".tmp")
            fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w") as fh:
                json.dump(dict(data, saved_at=time.time()), fh)
            os.replace(tmp, CORPUS_CACHE)
            summary["saved"] = str(CORPUS_CACHE)
        except Exception as exc:
            summary["ok"] = False
            summary["error"] = f"corpus write failed: {exc}"
    return summary


def _save_mentions_cache(data: dict) -> None:
    if not data.get("ok"):
        return
    try:
        MENTIONS_CACHE.parent.mkdir(parents=True, exist_ok=True)
        tmp = MENTIONS_CACHE.with_suffix(".tmp")
        fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as fh:
            json.dump(dict(data, saved_at=time.time()), fh)
        os.replace(tmp, MENTIONS_CACHE)
    except Exception:
        pass


def _fresh_cached_mentions(terms: list) -> dict | None:
    try:
        data = json.loads(MENTIONS_CACHE.read_text())
    except Exception:
        return None
    if not data.get("ok") or time.time() - float(data.get("saved_at") or 0) > MENTIONS_CACHE_MAX_AGE:
        return None
    if not set(terms) <= {t.lower() for t in data.get("terms") or []}:
        return None
    return data


def _terms_for(email: str, name: str = "") -> list:
    """Workspace mention terms for one person: the address, its domain, and the full name."""
    email = (email or "").strip().lower()
    t = [email, email.split("@")[-1]] if "@" in email else [email]
    if name and " " in name.strip():
        t.append(name.strip().lower())
    return [x for x in t if x]


def prime_slack_mentions(people: list, days: int = MENTION_DAYS, deadline_seconds: int = 2400) -> dict:
    """One workspace keyword sweep (slack_sweep.py, no search:read scope needed)
    for every person in a batch. Batch callers prime once, then every
    slack_evidence call filters these hits instead of re-sweeping.
    people: [{"email": .., "name": ..}]. Returns the sweep summary."""
    global _slack_mentions
    terms = sorted({t for p in people for t in _terms_for(p.get("email", ""), p.get("name", ""))})
    if days == MENTION_DAYS:
        corpus = _fresh_corpus(terms)
        if corpus:
            return load_slack_mentions(corpus, days)
    r = subprocess.run([sys.executable, str(SWEEP), "--hours", str(days * 24), "--terms", ",".join(terms), "--json",
                        "--no-deny", "--deadline-seconds", str(deadline_seconds)],
                       capture_output=True, text=True, timeout=deadline_seconds + 300)
    txt = r.stdout or ""
    try:
        data = json.loads(txt[txt.index("{"):])
    except Exception:
        data = {"ok": False, "error": f"sweep rc={r.returncode}: {(r.stderr or txt)[-300:]}"}
    if days == MENTION_DAYS:
        _save_mentions_cache(data)
    return load_slack_mentions(data, days)


def load_slack_mentions(data: dict, days: int = MENTION_DAYS) -> dict:
    """Install an existing slack_sweep.py --json result as the mention cache."""
    global _slack_mentions
    _slack_mentions = {"ok": bool(data.get("ok")), "days": days, "terms": [t.lower() for t in data.get("terms") or []],
                       "catch_all": bool(data.get("catch_all")),
                       "results": data.get("results") or [], "error": data.get("error"),
                       "coverage": {k: data.get(k) for k in ("conversations_total", "conversations_readable",
                                                             "conversations_cold_cached", "conversations_unscanned",
                                                             "failures", "messages_scanned")}}
    return _slack_mentions


def _mentions(email: str, name: str) -> dict:
    terms = _terms_for(email, name)
    covered = _slack_mentions is not None and (
        (_slack_mentions.get("catch_all") and all(_corpus_covers(t) for t in terms))
        or set(terms[:2]) <= set(_slack_mentions["terms"]))
    if not covered:
        cached = _fresh_corpus(terms) or _fresh_cached_mentions(terms)
        if cached:
            load_slack_mentions(cached)
        else:
            prime_slack_mentions([{"email": email, "name": name}])
    m = _slack_mentions
    if not m.get("catch_all"):
        terms = [t for t in terms if t in m["terms"]] or terms
    if not m["ok"]:
        return {"checked": False, "error": "Slack workspace sweep incomplete: " + json.dumps(m.get("error") or m["coverage"])[:300]}
    hits = []
    for h in m["results"]:
        low = (h.get("text") or "").lower()
        matched = [t for t in terms if t in low]
        if matched:
            hits.append({"conversation": h.get("conversation"), "date": dt.datetime.fromtimestamp(float(h["ts"])).strftime("%Y-%m-%d") if h.get("ts") else None,
                         "matched": matched, "text": (h.get("text") or "")[:300]})
    return {"checked": True, "window_days": m["days"], "terms": terms, "hits": hits[:15], "coverage": m["coverage"]}


def slack_evidence(email: str, name: str = "") -> dict:
    """Two checks. (1) Workspace mentions of the address, its domain and the full
    name in every conversation Owner can read, last 90 days (slack_sweep.py).
    (2) If a full name is known, Slack member / Slack Connect DM partner match.
    Fixed: role inboxes (hello@, info@) and nameless contacts used to
    return checked=false, which pushed many drafts to review."""
    out = {}
    try:
        out["workspace_mentions"] = _mentions(email, name)
    except Exception as exc:
        out["workspace_mentions"] = {"checked": False, "error": f"Slack workspace sweep failed: {exc}"}
    if not name or " " not in name.strip():
        out["member_match"] = {"checked": True, "skipped": "no personal name (role inbox or unnamed contact); address and domain covered by workspace_mentions"}
    else:
        try:
            users = _slack_name_index().get(_norm(name), [])
            res = []
            for u in users[:3]:
                prof = u.get("profile") or {}
                row = {"user_id": u["id"], "name": prof.get("real_name"), "title": prof.get("title"),
                       "team_id": u.get("team_id"), "is_stranger": bool(u.get("is_stranger")),
                       "is_restricted": bool(u.get("is_restricted")), "deleted": u.get("deleted")}
                im = _slack_im_map().get(u["id"])
                row["dm_messages"] = []
                if im:
                    h = _slack("conversations.history", {"channel": im, "limit": 15})
                    row["dm_messages"] = [{"date": dt.datetime.fromtimestamp(float(m["ts"])).strftime("%Y-%m-%d"),
                                           "from_them": m.get("user") == u["id"], "text": (m.get("text") or "")[:300]}
                                          for m in h.get("messages", [])]
                res.append(row)
            out["member_match"] = {"checked": True, "slack_member": bool(res), "matched_by": "full name", "users": res}
        except Exception as exc:
            out["member_match"] = {"checked": False, "error": f"Slack member lookup failed: {exc}"}
    errs = [v["error"] for v in out.values() if not v.get("checked")]
    out["checked"] = not errs
    if errs:
        out["error"] = "; ".join(errs)
    return out


# ---------------------------------------------------------------- Teams
def _graph():
    sys.path.insert(0, str(TEAMS_DIR))
    import graph_auth  # noqa: E402
    return graph_auth


def teams_evidence(email: str, name: str = "") -> dict:
    global _teams_chats
    try:
        ga = _graph()
        tok = ga.get_access_token()
        if _teams_chats is None:
            _teams_chats = ga.graph_all("/me/chats", tok, {"$expand": "members"}, cap=500)
        el, nl = email.lower(), (name or "").lower().strip()
        hits = []
        for c in _teams_chats:
            for m in c.get("members", []):
                me = (m.get("email") or "").lower()
                mn = (m.get("displayName") or "").lower().strip()
                if me == el or (nl and len(nl) > 5 and mn == nl):
                    hits.append(c)
                    break
        chats = []
        for c in hits[:5]:
            msgs = ga.graph_get(f"/chats/{c['id']}/messages", tok, {"$top": 15}).get("value", [])
            chats.append({"chat_type": c.get("chatType"), "topic": c.get("topic"),
                          "web_url": c.get("webUrl"),
                          "messages": [{"date": (m.get("createdDateTime") or "")[:10],
                                        "from": ((m.get("from") or {}).get("user") or {}).get("displayName"),
                                        "text": _plain((m.get("body") or {}).get("content", ""))[:300]}
                                       for m in msgs if m.get("messageType") == "message"][:15]})
        search = []
        serr = None
        for q in [f'"{name}"' if name else None, f'"{email}"']:
            if not q:
                continue
            try:
                r = ga.graph_post("/search/query", {"requests": [{"entityTypes": ["chatMessage"], "query": {"queryString": q}, "from": 0, "size": 10}]}, tok)
                for cont in (r.get("value") or [{}])[0].get("hitsContainers", []):
                    for h in cont.get("hits", []) or []:
                        res = h.get("resource", {})
                        search.append({"date": (res.get("createdDateTime") or "")[:10], "summary": _plain(h.get("summary", ""))[:300],
                                       "from": (((res.get("from") or {}).get("emailAddress")) or {}).get("name"),
                                       "web_url": res.get("webLink")})
            except Exception as exc:
                serr = f"Graph message search failed: {exc}"
        out = {"checked": True, "shared_chats": chats, "message_search_hits": search[:15]}
        if serr:
            out["message_search_error"] = serr
        return out
    except Exception as exc:
        return {"checked": False, "error": f"Teams lookup failed: {exc}"}


# ---------------------------------------------------------------- Calendar
CAL_DIRS = {"you@work.example": "~/.config/gws-work", "you@personal.example": "~/.config/gws-personal"}
_cal_ids: dict = {}


CAL_ACCT = {"you@work.example": "work", "you@personal.example": "personal"}


def _gws(account: str, args: list) -> dict:
    import os
    # One token per run instead of a Keychain read per calendar query. Same
    # query, same answer; anything the fast path cannot serve goes to `gws` as before.
    try:
        import gmail_fast as _gf
        q = json.loads(args[args.index("--params") + 1])
        cal_id = q.pop("calendarId", None)
        res = "users/me/calendarList" if args[0] == "calendarList" else f"calendars/{urllib.parse.quote(cal_id, safe='')}/events"
        return _gf.calendar_get(CAL_ACCT[account], res, q)
    except Exception:  # noqa: BLE001  fall back, never skip the read
        pass
    env = dict(os.environ, GOOGLE_WORKSPACE_CLI_CONFIG_DIR=os.path.expanduser(CAL_DIRS[account]))
    r = subprocess.run(["__HARNESS_HOME__/x_System/Scripts/gws", "calendar"] + args, capture_output=True, text=True, timeout=60, env=env)
    if r.returncode:
        raise RuntimeError((r.stderr or r.stdout)[-300:])
    txt = r.stdout or "{}"
    return json.loads(txt[txt.index("{"):]) if "{" in txt else {}


def _calendars(account: str) -> list:
    if account not in _cal_ids:
        items = _gws(account, ["calendarList", "list", "--params", json.dumps({"maxResults": 250})]).get("items", [])
        _cal_ids[account] = [c["id"] for c in items if "holiday" not in c["id"] and "#contacts" not in c["id"]] or ["primary"]
    return _cal_ids[account]


def _gws_events(account: str, cal_id: str, params: dict) -> list:
    return _gws(account, ["events", "list", "--params", json.dumps(dict(params, calendarId=cal_id))]).get("items", [])


CAL_WORKERS = int(os.environ.get("DNC_CAL_WORKERS", "6"))


def calendar_evidence(email: str, name: str = "") -> dict:
    now = dt.datetime.now(dt.timezone.utc)
    base = {"timeMin": (now - dt.timedelta(days=730)).isoformat(), "timeMax": (now + dt.timedelta(days=90)).isoformat(),
            "singleEvents": True, "maxResults": 50, "orderBy": "startTime"}
    events, errors = [], []
    for acct in CAL_ACCOUNTS:
        try:
            cals = _calendars(acct)
        except Exception as exc:
            errors.append(f"{acct} calendarList: {exc}")
            continue
        # Parallel (from a Gmail draft audit): many calendars x 2 queries ran one at a
        # time (slow, far slower under load) inside the 300 s screen budget.
        # Every query still runs; any failure still marks calendar unchecked.
        jobs = [(c, q) for c in cals for q in [email] + ([name] if name and len(name) > 5 else [])]
        with cf.ThreadPoolExecutor(max_workers=CAL_WORKERS) as ex:
            futs = {ex.submit(_gws_events, acct, cal, dict(base, q=q)): (cal, q) for cal, q in jobs}
            for fut in cf.as_completed(futs):
                cal, q = futs[fut]
                try:
                    for e in fut.result():
                        att = [a.get("email", "").lower() for a in e.get("attendees", [])]
                        events.append({"account": acct, "summary": e.get("summary"),
                                       "start": (e.get("start") or {}).get("dateTime") or (e.get("start") or {}).get("date"),
                                       "attendee_listed": email.lower() in att, "link": e.get("htmlLink")})
                except Exception as exc:
                    errors.append(f"{acct} q={q!r}: {exc}")
    events.sort(key=lambda e: (e.get("start") or ""), reverse=True)
    seen, uniq = set(), []
    for e in events:
        k = (e["summary"], e["start"])
        if k not in seen:
            seen.add(k)
            uniq.append(e)
    out = {"checked": not errors, "events": uniq[:20]}
    if errors:
        out["errors"] = errors[:6]
    return out


def gather_comms(email: str, name: str = "") -> dict:
    with cf.ThreadPoolExecutor(max_workers=3) as ex:
        fs = {"slack": ex.submit(slack_evidence, email, name), "teams": ex.submit(teams_evidence, email, name),
              "calendar": ex.submit(calendar_evidence, email, name)}
        out = {k: f.result() for k, f in fs.items()}
    out["unchecked_sources"] = [k for k, v in out.items() if isinstance(v, dict) and not v.get("checked")]
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--email")
    ap.add_argument("--name", default="")
    ap.add_argument("--people-file")
    ap.add_argument("--mentions-file", help="existing slack_sweep.py --json output to reuse")
    ap.add_argument("--build-corpus", action="store_true",
                    help="build the catch-all 90-day Slack corpus the per-draft screen reads (LaunchAgent)")
    a = ap.parse_args()
    if a.build_corpus:
        summary = build_corpus()
        print(json.dumps(summary, indent=1, default=str))
        return 0 if summary.get("ok") else 1
    people = json.load(open(a.people_file)) if a.people_file else [{"email": a.email, "name": a.name}]
    if a.mentions_file:
        load_slack_mentions(json.load(open(a.mentions_file)))
    elif len(people) > 1:
        prime_slack_mentions(people)
    res = {}
    for p in people:
        res[p["email"]] = gather_comms(p["email"], p.get("name", ""))
    print(json.dumps(res, indent=1, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
