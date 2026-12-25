#!/usr/bin/env python3
"""pull_systems.py: hit every API-callable system for one meeting and return a
structured data bundle, degrading gracefully (labels a system "unavailable /
needs creds" rather than crashing). Read-only. No writes anywhere.

This covers the systems reachable from a plain script:
  Gmail (work+personal), Drive (work+personal), Google Meet "Meet Recordings"
  folder, vault grep, GitHub (yourcompany/yourproduct), Zoom (cloud recordings),
  Linear, HubSpot, ChartMogul, Gong.

Systems requiring separate drivers (Attio, Apollo, Slack search, Teams reads) are NOT pulled here.
They are listed under "mcp_followups" so the skill driver (the LLM) calls them
with the MCP tools and merges the results into the brief. This keeps the script
focused and never fabricates data from a system it cannot reach.

Usage:
  pull_systems.py --meeting-json <path-or-->  [--subtype team-sync]
                  [--attendees person@example.com,person@example.com] [--company "Acme"]
  echo '<meeting json>' | pull_systems.py --meeting-json -

Output: JSON to stdout. Every system reports {status, data|error}.
status is one of: hit, no-hit, unavailable.
"""

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

VAULT = next((p for p in Path(__file__).resolve().parents if (p / "x_System").is_dir()), Path("__HARNESS_HOME__"))      # this folder, wherever it is
GET_SECRET = VAULT / "x_System" / "Scripts" / "get-secret.sh"
SKILLS = VAULT / "x_System" / "Skills"

INTERNAL_DOMAINS = {"company.example"}
INTERNAL_PERSONAL = {"you@personal.example", "you@personal.example"}


def secret(name):
    try:
        env = os.environ.copy()
        env["THE_SYSTEM_SECRET_DISABLE_FILE_FALLBACK"] = "1"
        r = subprocess.run([str(GET_SECRET), name], capture_output=True,
                           text=True, env=env, timeout=20)
        v = (r.stdout or "").strip()
        return v or None
    except Exception:
        return None


def _run(cmd, timeout=90, env=None):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True,
                           timeout=timeout, env=env)
        return r.returncode, r.stdout, r.stderr
    except subprocess.TimeoutExpired:
        return 124, "", "timeout"
    except FileNotFoundError as e:
        return 127, "", str(e)


# ---------- Gmail ----------
def pull_gmail(attendees):
    if not attendees:
        return {"status": "no-hit", "data": {"note": "no external attendee emails to query"}}
    domains = sorted({a.split("@", 1)[1] for a in attendees if "@" in a})
    names_q = " OR ".join(f"from:{a} OR to:{a}" for a in attendees[:6])
    results = {}
    any_hit = False
    blocked = []
    for cfg, label in (("~/.config/gws-work", "work"), ("~/.config/gws-personal", "personal")):
        env = os.environ.copy()
        env["GOOGLE_WORKSPACE_CLI_CONFIG_DIR"] = os.path.expanduser(cfg)
        params = {"userId": "me", "q": names_q, "maxResults": 5}
        code, out, err = _run(
            ["__HARNESS_HOME__/x_System/Scripts/gws", "gmail", "users", "messages", "list", "--params", json.dumps(params)],
            env=env)
        if code != 0:
            blocked.append(f"{label}: {(err or 'error').strip()[:120]}")
            continue
        try:
            data = json.loads(out or "{}")
            msgs = data.get("messages", [])
            results[label] = {"count": len(msgs), "ids": [m.get("id") for m in msgs[:5]]}
            if msgs:
                any_hit = True
        except json.JSONDecodeError:
            blocked.append(f"{label}: parse error")
    if blocked and not results:
        return {"status": "unavailable", "error": "; ".join(blocked)}
    return {"status": "hit" if any_hit else "no-hit",
            "data": {"by_account": results, "domains": domains, "blocked": blocked}}


# ---------- Drive ----------
def pull_drive(attendees, company):
    terms = list({*(a.split("@", 1)[1] for a in attendees if "@" in a)})
    if company:
        terms.append(company)
    if not terms:
        return {"status": "no-hit", "data": {"note": "no search terms"}}
    q = " or ".join(f"fullText contains '{t}'" for t in terms[:4])
    results = {}
    any_hit = False
    blocked = []
    for cfg, label in (("~/.config/gws-work", "work"), ("~/.config/gws-personal", "personal")):
        env = os.environ.copy()
        env["GOOGLE_WORKSPACE_CLI_CONFIG_DIR"] = os.path.expanduser(cfg)
        params = {"q": q, "pageSize": 5,
                  "fields": "files(id,name,mimeType,modifiedTime,webViewLink)"}
        code, out, err = _run(
            ["__HARNESS_HOME__/x_System/Scripts/gws", "drive", "files", "list", "--params", json.dumps(params)], env=env)
        if code != 0:
            blocked.append(f"{label}: {(err or 'error').strip()[:120]}")
            continue
        try:
            data = json.loads(out or "{}")
            files = data.get("files", [])
            results[label] = [{"name": f.get("name"), "link": f.get("webViewLink"),
                               "modified": f.get("modifiedTime")} for f in files[:5]]
            if files:
                any_hit = True
        except json.JSONDecodeError:
            blocked.append(f"{label}: parse error")
    if blocked and not results:
        return {"status": "unavailable", "error": "; ".join(blocked)}
    return {"status": "hit" if any_hit else "no-hit",
            "data": {"by_account": results, "blocked": blocked}}


# ---------- Wispr Flow notetaker (local SQLite, read-only, if configured) ----------
def pull_wispr_meetings(meeting_title, company, names):
    """Search local Wispr Flow meeting notes (read-only SQLite via wispr_meetings.py)
    for meetings matching title tokens, company, or attendee names. Source: wispr."""
    script = SKILLS / "utilities/call-recordings/scripts/wispr_meetings.py"
    if not script.exists():
        return {"status": "unavailable", "error": "wispr_meetings.py not found"}
    code, out, err = _run(
        ["python3", str(script), "list", "--all", "--json"], timeout=30)
    if code != 0:
        if "not found" in (err or out).lower():
            return {"status": "no-hit", "data": {"note": "Wispr Flow DB not present on this host"}}
        return {"status": "unavailable", "error": (err or "wispr_meetings error").strip()[:200]}
    try:
        data = json.loads(out or "{}")
    except json.JSONDecodeError:
        return {"status": "no-hit", "data": {"note": "wispr_meetings returned non-json"}}
    meetings = data.get("meetings", []) or []
    terms = set()
    for t in (meeting_title or "").split():
        if len(t) > 3:
            terms.add(t.lower())
    if company:
        terms.add(company.lower())
    for n in names or []:
        for part in (n or "").split():
            if len(part) > 2:
                terms.add(part.lower())
    matched = []
    for m in meetings:
        hay = " ".join([
            m.get("title") or "",
            m.get("summary") or "",
            m.get("notes") or "",
            " ".join(m.get("participants") or []),
        ]).lower()
        if any(term in hay for term in terms):
            matched.append({
                "id": m.get("id"),
                "title": m.get("title"),
                "created_utc": m.get("created_utc"),
                "minutes": m.get("minutes"),
                "has_transcript": m.get("has_transcript"),
                "summary_preview": (m.get("summary") or "")[:400],
            })
    if matched:
        return {"status": "hit", "data": {"source": "wispr", "matched": matched[:10]}}
    return {"status": "no-hit", "data": {"source": "wispr", "total_local": len(meetings)}}


# ---------- Google Meet recordings (Meet Recordings Drive folder) ----------
def pull_meet_recordings(meeting_title, company, names, hours=720):
    """List the Google Meet 'Meet Recordings' shared-drive folder (work account)
    and surface items whose filename matches this meeting by title token,
    company, or attendee name. Read-only. Source: gmeet."""
    script = SKILLS / "utilities/call-recordings/scripts/meet_recordings.py"
    if not script.exists():
        return {"status": "unavailable", "error": "meet_recordings.py not found"}
    code, out, err = _run(
        ["python3", str(script), "list", "--hours", str(hours), "--json"], timeout=90)
    if code != 0:
        return {"status": "unavailable", "error": (err or "meet_recordings error").strip()[:200]}
    try:
        data = json.loads(out or "{}")
    except json.JSONDecodeError:
        return {"status": "no-hit", "data": {"note": "meet_recordings returned non-json"}}
    items = (data.get("recordings", []) or []) + (data.get("notes", []) or [])
    # Build match terms: title tokens, company, attendee names.
    terms = set()
    for t in (meeting_title or "").split():
        if len(t) > 3:
            terms.add(t.lower())
    if company:
        terms.add(company.lower())
    for n in names or []:
        for part in (n or "").split():
            if len(part) > 2:
                terms.add(part.lower())
    matched, all_recent = [], []
    for f in items:
        rec = {"name": f.get("name"), "link": f.get("webViewLink"),
               "modified": f.get("modifiedTime"),
               "kind": "notes" if "Notes by Gemini" in (f.get("name") or "") else "recording"}
        all_recent.append(rec)
        nm = (f.get("name") or "").lower()
        if any(term in nm for term in terms):
            matched.append(rec)
    if matched:
        return {"status": "hit", "data": {"source": "gmeet", "matched": matched,
                                          "folder": data.get("folder"),
                                          "account": data.get("account")}}
    # No title/attendee match; still surface recent items so the driver can eyeball.
    return {"status": "no-hit", "data": {"source": "gmeet", "matched": [],
                                         "recent": all_recent[:8],
                                         "note": "no filename match; recent Meet Recordings listed for manual check"}}


# ---------- Vault grep ----------
def pull_vault(attendees, company, names):
    terms = set()
    for n in names:
        if n:
            terms.add(n)
    if company:
        terms.add(company)
    for a in attendees:
        local = a.split("@", 1)[0]
        if len(local) > 2:
            terms.add(local)
    hits = {}
    search_dirs = [
        "Efforts/YourCompany/Meetings", "Efforts/Work/Meetings & Sessions",
        "Atlas/People", "Atlas/Companies", "Efforts", "Inbox",
    ]
    for term in list(terms)[:8]:
        for d in search_dirs:
            base = VAULT / d
            if not base.exists():
                continue
            code, out, _ = _run(
                ["grep", "-rilm1", "--include=*.md", term, str(base)], timeout=30)
            if code == 0 and out.strip():
                for line in out.strip().splitlines()[:5]:
                    rel = line.replace(str(VAULT) + "/", "")
                    hits.setdefault(term, set()).add(rel)
    hits = {k: sorted(v)[:5] for k, v in hits.items()}
    return {"status": "hit" if hits else "no-hit", "data": {"matches": hits}}


# ---------- GitHub (yourcompany/yourproduct) ----------
def pull_github(subtype, attendees):
    if subtype != "project-review":
        return {"status": "no-hit", "data": {"note": "not a project/eng meeting; GitHub skipped by type gate"}}
    # gh active account check
    code, out, err = _run(["gh", "auth", "status"], timeout=30)
    if code != 0:
        return {"status": "unavailable",
                "error": "gh not authenticated. Needs owner work account on this host."}
    active_work = "account owner" in out and "Active account: true" in out.split("owner", 1)[-1][:200]
    # test repo access regardless; 404 = wrong account
    code, out, err = _run(
        ["gh", "api", "repos/yourcompany/yourproduct", "--jq", ".full_name"], timeout=30)
    if code != 0:
        if "404" in (err or out):
            return {"status": "unavailable",
                    "error": "yourcompany/yourproduct 404 = wrong GitHub account. Switch: gh auth switch --user <account>"}
        return {"status": "unavailable", "error": (err or "gh api error").strip()[:200]}
    # recent PRs
    code, out, _ = _run([
        "gh", "pr", "list", "--repo", "yourcompany/yourproduct", "--state", "all",
        "--limit", "10", "--json", "number,title,state,author,updatedAt,url"], timeout=45)
    prs = []
    if code == 0:
        try:
            prs = json.loads(out or "[]")
        except json.JSONDecodeError:
            prs = []
    return {"status": "hit" if prs else "no-hit",
            "data": {"recent_prs": prs[:10], "active_work_account": bool(active_work)}}


# ---------- Zoom ----------
def pull_zoom(attendees):
    acc = secret("zoom-account-id")
    cid = secret("zoom-client-id")
    csec = secret("zoom-client-secret")
    if not (acc and cid and csec):
        missing = [n for n, v in (("zoom-account-id", acc), ("zoom-client-id", cid),
                                  ("zoom-client-secret", csec)) if not v]
        return {"status": "unavailable",
                "error": f"Zoom S2S OAuth creds missing from Keychain: {', '.join(missing)}. "
                         f"Recordings fall back to Gmail recap (handled in Gmail pull)."}
    script = SKILLS / "utilities/api/zoom/scripts/zoom_api.py"
    since = (datetime.now(timezone.utc) - timedelta(days=120)).strftime("%Y-%m-%d")
    code, out, err = _run(["python3", str(script), "recordings", "--from", since], timeout=60)
    if code != 0:
        return {"status": "unavailable", "error": (err or out or "zoom error").strip()[:200]}
    try:
        data = json.loads(out or "{}")
        meetings = data.get("meetings", [])
        return {"status": "hit" if meetings else "no-hit",
                "data": {"recording_count": len(meetings)}}
    except json.JSONDecodeError:
        return {"status": "unavailable", "error": "zoom returned non-json"}


# ---------- Linear ----------
def pull_linear(subtype):
    if subtype != "project-review":
        return {"status": "no-hit", "data": {"note": "not a project/eng meeting; Linear skipped by type gate"}}
    key = secret("linear-api-key")
    if not key:
        return {"status": "unavailable", "error": "linear-api-key missing from Keychain"}
    script = SKILLS / "utilities/api/linear-api/scripts/linear_gql.sh"
    query = ('{ issues(first: 15, filter: {state: {type: {nin: ["completed","canceled"]}}}, '
             'orderBy: updatedAt) { nodes { identifier title state { name } '
             'assignee { name } updatedAt url } } }')
    code, out, err = _run(["bash", str(script), query], timeout=60)
    if code != 0:
        return {"status": "unavailable", "error": (err or "linear error").strip()[:200]}
    try:
        data = json.loads(out or "{}")
        nodes = (((data.get("data") or {}).get("issues") or {}).get("nodes")) or []
        return {"status": "hit" if nodes else "no-hit", "data": {"open_issues": nodes[:15]}}
    except json.JSONDecodeError:
        return {"status": "unavailable", "error": "linear returned non-json"}


# ---------- HubSpot ----------
def pull_hubspot(attendees, company):
    pat = secret("hubspot-private-app-token")
    if not pat:
        return {"status": "unavailable", "error": "hubspot-private-app-token missing from Keychain"}
    if not attendees and not company:
        return {"status": "no-hit", "data": {"note": "no contact email or company to query"}}
    import urllib.request
    import urllib.error
    found = []
    blocked = []
    for email in attendees[:5]:
        body = json.dumps({
            "filterGroups": [{"filters": [
                {"propertyName": "email", "operator": "EQ", "value": email}]}],
            "properties": ["email", "firstname", "lastname", "lifecyclestage",
                           "notes_last_contacted", "hs_lead_status"],
            "limit": 1,
        }).encode()
        req = urllib.request.Request(
            "https://api.hubapi.com/crm/v3/objects/contacts/search",
            data=body, method="POST",
            headers={"Authorization": f"Bearer {pat}", "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read().decode())
                for r in data.get("results", []):
                    p = r.get("properties", {})
                    found.append({"email": p.get("email"),
                                  "name": f"{p.get('firstname','')} {p.get('lastname','')}".strip(),
                                  "lifecyclestage": p.get("lifecyclestage"),
                                  "last_contacted": p.get("notes_last_contacted")})
        except urllib.error.HTTPError as e:
            blocked.append(f"{email}: HTTP {e.code}")
        except Exception as e:
            blocked.append(f"{email}: {type(e).__name__}")
    if blocked and not found:
        return {"status": "unavailable", "error": "; ".join(blocked)}
    return {"status": "hit" if found else "no-hit",
            "data": {"contacts": found, "blocked": blocked}}


# ---------- ChartMogul ----------
def pull_chartmogul(company, subtype):
    # only relevant for customer-adjacent internal reviews
    if subtype not in ("exec", "board", "project-review", "team-sync") or not company:
        return {"status": "no-hit", "data": {"note": "no company / not customer-adjacent; ChartMogul skipped"}}
    key = secret("chartmogul-api-key") or secret("chartmogul-account-token")
    if not key:
        return {"status": "unavailable",
                "error": "chartmogul-api-key missing from Keychain (skipped, non-blocking)"}
    import urllib.request
    import urllib.error
    import base64
    auth = base64.b64encode(f"{key}:".encode()).decode()
    url = f"https://api.chartmogul.com/v1/customers/search?email={company}"
    req = urllib.request.Request(url, headers={"Authorization": f"Basic {auth}"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode())
            entries = data.get("entries", [])
            return {"status": "hit" if entries else "no-hit",
                    "data": {"customer_count": len(entries)}}
    except urllib.error.HTTPError as e:
        return {"status": "unavailable", "error": f"HTTP {e.code}"}
    except Exception as e:
        return {"status": "unavailable", "error": type(e).__name__}


# ---------- Gong ----------
def pull_gong(attendees, company):
    if not attendees and not company:
        return {"status": "no-hit", "data": {"note": "no attendees/company to query"}}
    script = SKILLS / "utilities/api/gong-api/scripts/gong_calls.py"
    if not script.exists():
        return {"status": "unavailable", "error": "gong_calls.py not found"}
    since = (datetime.now(timezone.utc) - timedelta(days=120)).strftime("%Y-%m-%dT%H:%M:%SZ")
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    code, out, err = _run(["python3", str(script), "extensive", "--from", since, "--to", now],
                          timeout=90)
    if code != 0:
        return {"status": "unavailable", "error": (err or "gong error").strip()[:200]}
    # We do not parse deeply here; the skill driver fetches detail for matched calls.
    try:
        data = json.loads(out or "{}")
        calls = data.get("calls", data if isinstance(data, list) else [])
        return {"status": "hit" if calls else "no-hit",
                "data": {"call_count": len(calls) if isinstance(calls, list) else "see raw"}}
    except json.JSONDecodeError:
        return {"status": "no-hit", "data": {"note": "gong returned non-json or no calls"}}


def pull_dropbox_sign(attendees, company, names):
    """Signed agreements (order forms, SOWs, NDAs) with the attendees, their domains or company."""
    script = SKILLS / "utilities/api/dropbox-sign-api/scripts/dropbox_sign.py"
    if not script.exists():
        return {"status": "unavailable", "error": "dropbox_sign.py not found"}
    domains = sorted({e.split("@", 1)[1] for e in attendees if "@" in e})
    terms = list(attendees) + domains + ([company] if company else []) + [n for n in names if n and " " in n][:4]
    if not terms:
        return {"status": "no-hit", "data": {"note": "no attendees/company to query"}}
    code, out, err = _run(["python3", str(script), "lookup", *terms, "--json"], timeout=240)
    if code != 0:
        return {"status": "unavailable", "error": (err or "dropbox sign error").strip()[:200]}
    try:
        data = json.loads(out or "{}")
    except json.JSONDecodeError:
        return {"status": "unavailable", "error": "dropbox_sign.py returned non-json"}
    rows = data.get("results", [])
    return {"status": "hit" if rows else "no-hit",
            "data": {"agreements": [{k: r[k] for k in ("created", "status", "title", "signed", "id")} for r in rows[:10]],
                     "notes": data.get("notes", [])}}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--meeting-json", required=True, help="path to meeting json, or - for stdin")
    ap.add_argument("--subtype", default=None)
    ap.add_argument("--attendees", default=None, help="comma-separated emails override")
    ap.add_argument("--company", default=None)
    args = ap.parse_args()

    if args.meeting_json == "-":
        meeting = json.loads(sys.stdin.read())
    else:
        meeting = json.loads(Path(args.meeting_json).read_text())

    subtype = args.subtype or meeting.get("subtype", "team-sync")
    # external attendee emails only (we never research Owner/team for dossiers,
    # but we still grep vault for internal names)
    raw_att = meeting.get("attendees", [])
    if args.attendees:
        ext_emails = [e.strip() for e in args.attendees.split(",") if e.strip()]
    else:
        ext_emails = []
        for a in raw_att:
            email = (a.get("email") or "").lower()
            if not email or "@" not in email:
                continue
            if email in INTERNAL_PERSONAL:
                continue
            dom = email.split("@", 1)[1]
            if dom not in INTERNAL_DOMAINS:
                ext_emails.append(email)
    names = [a.get("name") for a in raw_att if a.get("name")]
    company = args.company
    if not company and ext_emails:
        dom = ext_emails[0].split("@", 1)[1]
        company = dom.split(".")[0].capitalize()

    bundle = {
        "meeting_title": meeting.get("title"),
        "subtype": subtype,
        "external": meeting.get("external", bool(ext_emails)),
        "external_attendees": ext_emails,
        "company_guess": company,
        "systems": {},
        "mcp_followups": {
            "attio": "Run mcp__claude_ai_Attio__search-records by attendee email + company; "
                     "search-call-recordings-by-metadata; list-tasks/notes for relationship temp.",
            "apollo": "Run mcp__apollo__apollo_enrich_person per external attendee, "
                      "apollo_enrich_company for the domain; apollo_search_news_articles for company news.",
            "slack": "Search Slack for the company/people/project topic in recent threads.",
            "teams": "Search Microsoft Teams channels and chats through utilities/api/teams-api using the verified YourCompany tenant and the same logical window as Slack. Resolve teams/channels live and include replies.",
            "web_news": "WebSearch the company + attendee names for recent public activity.",
        },
    }

    bundle["systems"]["gmail"] = pull_gmail(ext_emails)
    bundle["systems"]["drive"] = pull_drive(ext_emails, company)
    bundle["systems"]["meet_recordings"] = pull_meet_recordings(
        meeting.get("title"), company, names)
    bundle["systems"]["wispr_meetings"] = pull_wispr_meetings(
        meeting.get("title"), company, names)
    bundle["systems"]["vault"] = pull_vault(ext_emails, company, names)
    bundle["systems"]["github"] = pull_github(subtype, ext_emails)
    bundle["systems"]["zoom"] = pull_zoom(ext_emails)
    bundle["systems"]["linear"] = pull_linear(subtype)
    bundle["systems"]["hubspot"] = pull_hubspot(ext_emails, company)
    bundle["systems"]["chartmogul"] = pull_chartmogul(company, subtype)
    bundle["systems"]["gong"] = pull_gong(ext_emails, company)
    bundle["systems"]["dropbox_sign"] = pull_dropbox_sign(ext_emails, company, names)

    # summary of what needs creds
    needs_creds = [name for name, r in bundle["systems"].items()
                   if r.get("status") == "unavailable"]
    bundle["needs_creds"] = needs_creds

    print(json.dumps(bundle, indent=2))


if __name__ == "__main__":
    main()
