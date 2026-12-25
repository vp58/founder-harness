#!/usr/bin/env python3
"""Per-person deep review of the YourProduct Launch - Contacts list.

Goal: run a deep, one-at-a-time review of every contact on the YourProduct
outreach list. Research each person individually, summarize the upside and
risk stakes, determine whether outreach is appropriate, and update their
list status when rules allow. Each person is evaluated in an isolated run
so judgment is never batched across contacts, and no outbound messages are
sent by this workflow.

Design
  * One person per worker. Each worker is a headless `claude --print` run
    that researches ONE person end to end and returns a
    JSON verdict. No batching of the judgment.
  * This orchestrator, not the model, writes to Attio: one dated note per
    person and, when the status rules allow, one list status change. Writes are
    deterministic and auditable.
  * Never sends anything. HubSpot is not written (HubSpot updates sit behind
    the hard send gate); the Attio note carries the evidence.
  * Resumable: the queue and results live in STATE_DIR. A LaunchAgent re-runs
    `run` every 15 minutes; a lock stops overlap.

Commands
  snapshot             fetch the live list into the queue (keeps results)
  run [--lanes N] [--budget-min M] [--only RECORD_ID] [--no-apply]
  status               counts so far
  summary              write the vault summary note and print it
  contacts-apply       write queued Google Contacts rows (needs the gws people route)
"""
from __future__ import annotations
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(next(p for p in _Path(__file__).resolve().parents if (p / "x_System").is_dir()) / "x_System/Scripts"))
import owner_settings as _owner_settings      # the owner's time zone (owner.yaml), read each time this runs

import argparse
import concurrent.futures as cf
import datetime as dt
import fcntl
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from zoneinfo import ZoneInfo

VAULT = next((p for p in Path(__file__).resolve().parents if (p / "x_System").is_dir()), Path("__HARNESS_HOME__"))      # this folder, wherever it is
LIST_ID = "00000000-0000-4000-8000-278545749006"
STATUS_SLUG = "booked_call"  # the funnel status attribute on this list
ATTIO = VAULT / "x_System/Skills/utilities/attio/scripts"
STATE_DIR = Path.home() / ".local/state/harness/product-contact-review"
QUEUE = STATE_DIR / "queue.json"
RESULTS = STATE_DIR / "results.jsonl"
LOCK = STATE_DIR / "run.lock"
WORK = STATE_DIR / "work"
DISCORD_THREAD = "100000000004388836"
SEND = VAULT / "x_System/Scripts/notify.py"
PENDING = VAULT / "x_System/Assistant/discord-gateway/pending"
SUMMARY_NOTE = VAULT / "Efforts/YourProduct/Marketing/YourProduct Contact Review - 2026-12.md"
ET = ZoneInfo(_owner_settings.time_zone())
WORKER_TIMEOUT = 1200
PROGRESS_EVERY = 250

# Statuses this job may change. Funnel facts (Met, Booked Call, ...) are never touched.
CHANGEABLE = {"", "Selected", "LinkedIn Draft Ready"}
TERMINAL_OR_FUNNEL = {"Booked Call", "Rescheduling", "Met", "Proposal Received", "Not Interested"}


def now_et() -> dt.datetime:
    return dt.datetime.now(ET)


def run(cmd, timeout=120, inp=None):
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, input=inp)
    return r.returncode, r.stdout, r.stderr


def jparse(s: str):
    s = s or ""
    i = s.find("{")
    return json.loads(s[i:]) if i >= 0 else None


# ---------------------------------------------------------------- snapshot

def fetch_entries() -> list[dict]:
    out, off = [], 0
    while True:
        rc, so, se = run(["python3", str(ATTIO / "attio_read.py"), "list-entries", "--list", LIST_ID,
                          "--limit", "500", "--offset", str(off)], timeout=180)
        d = jparse(so)
        if rc != 0 or not d or not d.get("ok"):
            raise SystemExit(f"list read failed: {se[-300:] or so[-300:]}")
        ents = d.get("entries", [])
        out.extend(ents)
        if len(ents) < 500:
            return out
        off += 500


def status_title(ev: dict) -> str:
    v = ev.get(STATUS_SLUG) or []
    for x in v:
        if x.get("active_until") is None:
            return ((x.get("status") or {}).get("title")) or ""
    return ""


def cmd_snapshot(_a) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    ents = fetch_entries()
    q = [{"entry_id": e["id"]["entry_id"], "record_id": e["parent_record_id"],
          "status": status_title(e.get("entry_values") or {})} for e in ents]
    # Blank statuses first (most decisions there), then everything else.
    q.sort(key=lambda x: (x["status"] != "", x["status"], x["record_id"]))
    QUEUE.write_text(json.dumps({"taken_at": now_et().isoformat(), "items": q}))
    from collections import Counter
    print(json.dumps({"ok": True, "entries": len(q), "by_status": Counter(x["status"] or "(blank)" for x in q)}))


# ---------------------------------------------------------------- worker

PROMPT = """You are reviewing ONE person on the owner's Attio list "YourProduct Launch - Contacts" to decide whether the owner should send them YourProduct outreach. Use verified information about the owner's role, YourCompany, YourProduct and its current launch status. Today is {today}.

Person: Attio people record {record_id}
List entry: {entry_id} on list {list_id}
Current list status: "{status}"

Work from __HARNESS_HOME__. Read-only research only. Do NOT send, draft, stage, or write to Attio, HubSpot, Gmail, Slack or any CRM. Do NOT run any script with --apply. The only write you may make is the employment ledger row in step 5.

Steps (do every one, for this one person):
1. Identity and CRM: `python3 x_System/Skills/utilities/attio/scripts/attio_update_record.py show --object people --record-id {record_id}` and `python3 x_System/Skills/utilities/attio/scripts/attio_read.py notes --help` then read this person's notes. Note name, all emails, title, company, tags (private-community, restricted-partner, investor, do-not-contact tags matter), connection strength, last interaction.
2. Cross-system screen: `timeout 600 python3 x_System/Skills/comms/outbound-consistency/scripts/product_contact_screen.py --emails <best email> --name-hint "<full name>"` (no --apply). It reads HubSpot, Attio, both Gmail accounts, the vault, Slack, Teams and calendar and returns a do-not-contact verdict with evidence. Teams being unreadable is a warning only, never a reason to hold.
3. Gmail history in BOTH accounts with `__HARNESS_HOME__/x_System/Scripts/gws-acct work|personal gmail users messages list --params '{{"userId":"me","q":"...","maxResults":20}}'`: messages to them, from them, and sent to them mentioning YourProduct. Read the most recent thread(s) that matter with `gws-acct <acct> gmail users threads get --params '{{"userId":"me","id":"<id>","format":"metadata"}}'` or full when needed. Establish: has Owner ever emailed them about YourProduct (dates)? did they reply? is the relationship two-way?
4. Current employment: web search their name plus company, and Apollo (mcp apollo tools if available) to confirm current role, company and whether the email domain is still their employer.
5. Record the employment result: `python3 x_System/Skills/comms/outbound-consistency/scripts/employment_check.py record --email <email> --name "<name>" --company "<current company>" --title "<title>" --verdict current|left|stale|unknown --source <url> --method "web+apollo (product contact review)"`.
6. Company: what the current company does, size, industry, and whether it is regulated or security heavy.
7. Contact details (keep contact details current in Attio and, where appropriate, in Google Contacts). From what you found in steps 1 to 5 plus their LinkedIn, X and Instagram profiles and company site, give the CURRENT best value for: email (the address they actually use now), phone, job title, company, LinkedIn URL, X handle, Instagram handle. Only give a value you confirmed from a named source; leave it empty when unsure. Never guess a phone or email. Mark "replaces_stale": the existing Attio value you believe is out of date (it is kept, never deleted). Also say whether they belong in Owner's own Google Contacts: yes only for a real two-way relationship (relationship score 2 or 3, a friend, colleague, partner, investor they talk to), never for cold prospects, junk signups or people they have never corresponded with. Say which Google account fits: work (you@company.example, business ties) or personal (you@personal.example, friends and family). Flag investor and public figure or celebrity.

Rubric (score each 0 to 3):
- fit: decision maker at an organization matching the configured ideal customer profile, subject to applicable exclusions. Score roles and sectors outside the configured target profile lower.
- relationship: 0 none or one-way cold, 1 met once or event contact, 2 real two-way history, 3 close friend or frequent contact.
- upside: chance they use YourProduct, pay, refer others or amplify the launch.
- risk: harm from a bad touch. High for investors, strategic counterparties, YourCompany competitors, YourProduct competitors, YourCompany enterprise customers or partners mid-deal, lawyers, members of private founder communities with no-solicitation rules (matching the community tag or domain, excluding unrelated similarly named events), contacts covered by contractual outreach restrictions, anyone on the YourProduct do-not-contact list, people who left the company on record, people who declined, and anyone emailed about YourProduct in the last 14 days.

Hard rules: restricted private-community members, contractually excluded organizations, YourCompany competitor employer, YourProduct do-not-contact list, explicit decline, operators covered by regulatory outreach exclusions => not reach_out. Investors and strategic counterparties => hold (Owner rules on those). Never infer a decline from silence.

Verdict (one of):
- reach_out: worth a YourProduct note now and not yet sent one.
- in_motion: Owner already emailed them about YourProduct (give the date of the first YourProduct email and whether a follow-up went out and whether they replied).
- skip: not worth a YourProduct note (poor fit, wrong audience, regulated, left with no new fit, junk, exclusion).
- hold: a real judgment only Owner can make (investor, strategic counterparty, conflicting evidence, wrong address). Say exactly what they must decide.

"stakes" is one or two plain sentences: what is at stake with this person, the upside if it goes well and the risk if it goes badly.

End your reply with exactly one JSON object between the lines BEGIN_VERDICT and END_VERDICT, no em dashes anywhere, keys:
{{"name": "", "email": "", "title": "", "company": "", "company_summary": "", "employment": "current|left|stale|unknown", "scores": {{"fit": 0, "relationship": 0, "upside": 0, "risk": 0}}, "verdict": "reach_out|in_motion|skip|hold", "product_emails": {{"first_sent": "YYYY-MM-DD or null", "followup_sent": true, "replied": false}}, "exclusions": [], "stakes": "", "reason": "", "hold_question": "", "angle": "one line on what a note to them leads with, or empty", "evidence": ["fact with source link"], "sources_checked": {{"attio": "ok|error", "screen": "ok|error", "gmail_work": "ok|error", "gmail_personal": "ok|error", "web": "ok|error", "apollo": "ok|error|unavailable"}}, "contact": {{"fields": {{"email": {{"value": "", "source": ""}}, "phone": {{"value": "+15551234567 E.164 or empty", "source": ""}}, "job_title": {{"value": "", "source": ""}}, "company": {{"value": "", "source": ""}}, "linkedin": {{"value": "full https URL or empty", "source": ""}}, "twitter": {{"value": "handle without @ or empty", "source": ""}}, "instagram": {{"value": "handle without @ or empty", "source": ""}}}}, "replaces_stale": [{{"field": "", "old": "", "why": ""}}], "investor": false, "public_figure": false, "google_contact": {{"add": false, "account": "work|personal", "why": ""}}}}}}
"""


def worker(item: dict) -> dict:
    WORK.mkdir(parents=True, exist_ok=True)
    rid = item["record_id"]
    prompt = PROMPT.format(today=now_et().strftime("%A, %B %-d, %Y"), record_id=rid,
                           entry_id=item["entry_id"], list_id=LIST_ID, status=item["status"] or "(blank)")
    t0 = time.time()
    claude_sh = str(VAULT / "x_System/Assistant/scripts/agents/claude.sh")
    worker_env = {**os.environ, "JOB_NAME": "product-contact-review", "JOB_SCOPE": "company", "ROUTER_BACKGROUND": "1"}
    try:
        r = subprocess.run([claude_sh, prompt],
                           capture_output=True, text=True, timeout=WORKER_TIMEOUT, cwd=str(VAULT), env=worker_env)
        out = r.stdout
    except subprocess.TimeoutExpired as e:
        out = (e.stdout or b"").decode() if isinstance(e.stdout, bytes) else (e.stdout or "")
        r = None
    (WORK / f"{rid}.txt").write_text(out or "")
    m = re.search(r"BEGIN_VERDICT\s*(\{.*\})\s*END_VERDICT", out or "", re.S)
    res = {"record_id": rid, "entry_id": item["entry_id"], "old_status": item["status"],
           "secs": int(time.time() - t0), "at": now_et().isoformat()}
    if not m:
        low = (out or "").lower()
        res["error"] = "rate_limited" if ("usage limit" in low or "rate limit" in low) else \
            ("timeout" if r is None else f"no verdict (rc={r.returncode})")
        return res
    try:
        v = json.loads(m.group(1))
    except Exception as e:
        res["error"] = f"bad json: {e}"
        return res
    res["v"] = v
    return res


# ---------------------------------------------------------------- apply

def new_status(old: str, v: dict) -> str | None:
    verdict = v.get("verdict")
    if old in TERMINAL_OR_FUNNEL:
        return None
    de = v.get("product_emails") or {}
    contacted = bool(de.get("first_sent"))
    if verdict == "reach_out" and not contacted and old in CHANGEABLE:
        return None if old == "Selected" else "Selected"
    if verdict == "in_motion" and old in CHANGEABLE:
        return "Post 7 days Follow up" if de.get("followup_sent") else "1st Outreach"
    if verdict == "skip":
        if not contacted and old in CHANGEABLE:
            return "Skipped"
        if contacted and old in {"1st Outreach", "Post 7 days Follow up", "", "Selected", "LinkedIn Draft Ready"}:
            return "Paused"
    return None


def note_text(res: dict, new: str | None) -> str:
    v = res["v"]
    s = v.get("scores") or {}
    lines = [
        f"YourProduct contact review | {now_et().strftime('%Y-%m-%d %-I:%M %p ET')}",
        "Source: one-person deep review requested by Owner, Discord thread "
        f"https://discord.com/channels/@me/{DISCORD_THREAD} (Dec 3, 2026)",
        f"Verdict: {v.get('verdict')}",
        f"Stakes: {v.get('stakes','')}",
        f"Scores: fit {s.get('fit')}/3, relationship {s.get('relationship')}/3, upside {s.get('upside')}/3, risk {s.get('risk')}/3",
        f"Current role: {v.get('title','')} at {v.get('company','')} (employment {v.get('employment','unknown')})",
        f"Company: {v.get('company_summary','')}",
        f"Reason: {v.get('reason','')}",
    ]
    if v.get("hold_question"):
        lines.append(f"Question for Owner: {v['hold_question']}")
    if v.get("angle"):
        lines.append(f"Angle: {v['angle']}")
    de = v.get("product_emails") or {}
    lines.append(f"YourProduct emails: first sent {de.get('first_sent') or 'never'}, follow-up {'yes' if de.get('followup_sent') else 'no'}, replied {'yes' if de.get('replied') else 'no'}")
    if v.get("exclusions"):
        lines.append("Exclusions: " + ", ".join(map(str, v["exclusions"])))
    lines.append("Evidence:")
    lines += [f"- {e}" for e in (v.get("evidence") or [])[:12]]
    lines.append("Sources checked: " + ", ".join(f"{k} {val}" for k, val in (v.get("sources_checked") or {}).items()))
    lines.append(f"Status: {res['old_status'] or '(blank)'} -> {new or 'unchanged'}")
    lines.append("Next action: none from this review; nothing was sent.")
    return "\n".join(lines).replace("\u2014", ",").replace("\u2013", "-")


def pending_card_emails() -> set[str]:
    out = set()
    for p in PENDING.glob("*.json"):
        try:
            d = json.loads(p.read_text())
        except Exception:
            continue
        blob = json.dumps(d).lower()
        out.update(re.findall(r"[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}", blob))
    return out


def post(msg: str) -> None:
    run(["python3", str(SEND), "--channel-id", DISCORD_THREAD, "--message", msg], timeout=120)


# ---------------------------------------------------------------- contact upkeep
# With the owner's approval, keep each person's details current in
# Attio and, if the owner uses Google Contacts, there for real relationships.
# Never deletes: emails and phones are appended; a replaced single value is kept
# in the dated Attio note. Investors and public figures stay out of HubSpot
# (this job never writes HubSpot anyway). Google Contacts writes go through a
# queue because the gws people route is not yet reviewed (see contacts-apply).

GC_QUEUE = STATE_DIR / "google_contacts_queue.jsonl"
SINGLE = ("job_title", "linkedin", "twitter", "instagram")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[a-z]{2,}$", re.I)
PHONE_RE = re.compile(r"^\+[1-9][0-9]{7,14}$")


def _clean(field: str, val: str) -> str:
    val = (val or "").strip()
    if field in ("twitter", "instagram"):
        val = val.lstrip("@").split("/")[-1].split("?")[0]
    if field == "linkedin" and val and not val.startswith("http"):
        return ""
    return val


def attio_contact_update(res: dict, do_apply: bool) -> list[str]:
    """Return human lines describing what changed (for the note)."""
    v = res["v"]
    c = (v.get("contact") or {}).get("fields") or {}
    rid = res["record_id"]
    rc, so, se = run(["python3", str(ATTIO / "attio_update_record.py"), "show", "--object", "people",
                      "--record-id", rid], timeout=90)
    cur = (jparse(so) or {}).get("values") or {}
    if rc != 0 or not cur and so.strip() == "":
        res["contact_err"] = f"attio read failed: {(se or so)[-200:]}"
        return [f"Contact upkeep: Attio read failed, nothing changed ({res['contact_err']})"]
    values, lines = {}, []
    have_em = [e.get("email_address") for e in (cur.get("email_addresses") or []) if isinstance(e, dict)]
    em = _clean("email", (c.get("email") or {}).get("value", "")).lower()
    if em and EMAIL_RE.match(em) and em not in [x.lower() for x in have_em if x]:
        values["email_addresses"] = [x for x in have_em if x] + [em]
        lines.append(f"Email added: {em} (source: {(c.get('email') or {}).get('source','')}); existing kept: {', '.join(have_em) or 'none'}")
    have_ph = [p.get("original_phone_number") or p.get("phone_number") for p in (cur.get("phone_numbers") or []) if isinstance(p, dict)]
    ph = re.sub(r"[^0-9+]", "", (c.get("phone") or {}).get("value", "") or "")
    if ph and PHONE_RE.match(ph) and ph not in [re.sub(r"[^0-9+]", "", x or "") for x in have_ph]:
        values["phone_numbers"] = [{"original_phone_number": x} for x in have_ph if x] + [{"original_phone_number": ph}]
        lines.append(f"Phone added: {ph} (source: {(c.get('phone') or {}).get('source','')}); existing kept: {', '.join(x for x in have_ph if x) or 'none'}")
    for f in SINGLE:
        new = _clean(f, (c.get(f) or {}).get("value", ""))
        src = (c.get(f) or {}).get("source", "")
        old = cur.get(f)
        if not new or not src or (isinstance(old, str) and old.strip().lower().rstrip("/") == new.lower().rstrip("/")):
            continue
        values[f] = new
        lines.append(f"{f.replace('_',' ').title()}: {old or 'empty'} -> {new} (source: {src}; old value kept here)")
    comp = (c.get("company") or {}).get("value", "")
    if comp:
        lines.append(f"Current company per review: {comp} (source: {(c.get('company') or {}).get('source','')}). Company link in Attio left as is.")
    for st in (v.get("contact") or {}).get("replaces_stale") or []:
        if st.get("field"):
            lines.append(f"Stale value noted, not deleted: {st.get('field')} = {st.get('old')} ({st.get('why','')})")
    if not values:
        res["contact_changed"] = []
        return lines or ["Contact upkeep: Attio details already current."]
    res["contact_changed"] = sorted(values)
    if not do_apply:
        return lines
    vf = WORK / f"{rid}.contact.json"
    vf.write_text(json.dumps(values))
    rc, so, se = run(["python3", str(ATTIO / "attio_update_record.py"), "update", "--object", "people",
                      "--record-id", rid, "--values-file", str(vf)], timeout=90)
    res["contact_ok"] = rc == 0
    if rc != 0:
        res["contact_err"] = (se or so)[-300:]
        lines.append(f"Contact upkeep write FAILED: {res['contact_err']}")
    return lines


def queue_google_contact(res: dict) -> str:
    v = res["v"]
    con = v.get("contact") or {}
    gc = con.get("google_contact") or {}
    rel = (v.get("scores") or {}).get("relationship") or 0
    if not gc.get("add") or rel < 2:
        return "Google Contacts: not added (no real two-way relationship)."
    acct = gc.get("account") if gc.get("account") in ("work", "personal") else "work"
    f = con.get("fields") or {}
    row = {"record_id": res["record_id"], "name": v.get("name"), "account": acct,
           "email": _clean("email", (f.get("email") or {}).get("value", "")),
           "phone": (f.get("phone") or {}).get("value", ""),
           "job_title": (f.get("job_title") or {}).get("value", "") or v.get("title", ""),
           "company": (f.get("company") or {}).get("value", "") or v.get("company", ""),
           "linkedin": _clean("linkedin", (f.get("linkedin") or {}).get("value", "")),
           "twitter": _clean("twitter", (f.get("twitter") or {}).get("value", "")),
           "instagram": _clean("instagram", (f.get("instagram") or {}).get("value", "")),
           "why": gc.get("why", ""), "queued_at": now_et().isoformat(), "applied": False}
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    with open(GC_QUEUE, "a") as fh:
        fh.write(json.dumps(row) + "\n")
    res["google_contact_queued"] = acct
    return f"Google Contacts ({acct}): queued to create or correct ({gc.get('why','')})."


def cmd_contacts_apply(a) -> None:
    """Apply queued Google Contacts rows: search by email/name, append missing
    values to an existing card, or create one. Never removes a value."""
    gws = str(VAULT / "x_System/Scripts/gws-acct")
    rows = [json.loads(l) for l in GC_QUEUE.read_text().splitlines()] if GC_QUEUE.exists() else []
    todo = [r for r in rows if not r.get("applied")]
    rc, so, se = run([gws, "work", "people", "people", "searchContacts", "--params",
                      json.dumps({"query": "a", "readMask": "names"})], timeout=60)
    if rc != 0 or "route_not_reviewed" in (so + se) or "unavailable" in (so + se):
        print(json.dumps({"ok": False, "blocked": (so + se).strip()[-200:], "queued": len(todo)}))
        return
    mask = "names,emailAddresses,phoneNumbers,organizations,urls,metadata"
    done = 0
    for r in todo:
        q = r.get("email") or r.get("name")
        rc, so, se = run([gws, r["account"], "people", "people", "searchContacts", "--params",
                          json.dumps({"query": q, "readMask": mask})], timeout=60)
        hits = ((jparse(so) or {}).get("results") or [])
        urls = [u for u in [r.get("linkedin"),
                            f"https://x.com/{r['twitter']}" if r.get("twitter") else "",
                            f"https://instagram.com/{r['instagram']}" if r.get("instagram") else ""] if u]
        if hits:
            p = hits[0]["person"]
            ems = p.get("emailAddresses") or []
            if r.get("email") and r["email"].lower() not in [e.get("value", "").lower() for e in ems]:
                ems.append({"value": r["email"]})
            phs = p.get("phoneNumbers") or []
            if r.get("phone") and r["phone"] not in [x.get("value") for x in phs]:
                phs.append({"value": r["phone"]})
            us = p.get("urls") or []
            us += [{"value": u} for u in urls if u not in [x.get("value") for x in us]]
            orgs = p.get("organizations") or []
            if r.get("company") and not any((o.get("name") or "").lower() == r["company"].lower() for o in orgs):
                for o in orgs:
                    o["current"] = False  # keep the old employer, mark it past
                orgs.insert(0, {"name": r["company"], "title": r.get("job_title", ""), "current": True})
            body = {"etag": p.get("etag"), "emailAddresses": ems, "phoneNumbers": phs, "urls": us, "organizations": orgs}
            rc, so, se = run([gws, r["account"], "people", "people", "updateContact", "--params",
                              json.dumps({"resourceName": p["resourceName"],
                                          "updatePersonFields": "emailAddresses,phoneNumbers,urls,organizations"}),
                              "--json", json.dumps(body)], timeout=60)
        else:
            body = {"names": [{"unstructuredName": r["name"]}],
                    "emailAddresses": [{"value": r["email"]}] if r.get("email") else [],
                    "phoneNumbers": [{"value": r["phone"]}] if r.get("phone") else [],
                    "organizations": [{"name": r["company"], "title": r.get("job_title", ""), "current": True}] if r.get("company") else [],
                    "urls": [{"value": u} for u in urls]}
            rc, so, se = run([gws, r["account"], "people", "people", "createContact", "--json", json.dumps(body)], timeout=60)
        r["applied"] = rc == 0
        r["result"] = (so if rc == 0 else se or so)[-300:]
        done += rc == 0
    GC_QUEUE.write_text("".join(json.dumps(r) + "\n" for r in rows))
    print(json.dumps({"ok": True, "applied": done, "attempted": len(todo)}))


def apply(res: dict, do_apply: bool) -> dict:
    v = res["v"]
    new = new_status(res["old_status"], v)
    res["new_status"] = new
    if not do_apply:
        return res
    WORK.mkdir(parents=True, exist_ok=True)
    contact_lines = attio_contact_update(res, do_apply)
    contact_lines.append(queue_google_contact(res))
    res["contact_step"] = True
    nf = WORK / f"{res['record_id']}.note.txt"
    nf.write_text(note_text(res, new) + "\nContact upkeep:\n" + "\n".join(f"- {l}" for l in contact_lines))
    rc, so, se = run(["python3", str(ATTIO / "attio_write_note.py"), "create", "--parent-record-id", res["record_id"],
                      "--parent-object", "people", "--title", f"YourProduct contact review {now_et():%Y-%m-%d}: {v.get('verdict')}",
                      "--content-file", str(nf)], timeout=90)
    res["note_ok"] = rc == 0 and '"ok": true' in (so or "").replace('"ok":true', '"ok": true')
    m = re.search(r'"note_id"\s*:\s*"([0-9a-f-]{36})"', so or "")
    if m:
        res["note_id"] = m.group(1)
    if rc != 0:
        res["note_err"] = (se or so)[-300:]
    if new:
        vf = WORK / f"{res['record_id']}.status.json"
        vf.write_text(json.dumps({STATUS_SLUG: new}))
        rc, so, se = run(["python3", str(ATTIO / "attio_update_record.py"), "update-entry", "--list", LIST_ID,
                          "--entry-id", res["entry_id"], "--values-file", str(vf)], timeout=90)
        res["status_ok"] = rc == 0
        if rc != 0:
            res["status_err"] = (se or so)[-300:]
    em = (v.get("email") or "").lower()
    if v.get("verdict") in ("skip", "hold") and em and em in pending_card_emails():
        res["flag_card"] = True
        post(f"**Heads up:** {v.get('name')} has a YourProduct draft card waiting in this thread, but the per-person review says {v.get('verdict')}.\n{v.get('stakes','')}\nI left the card alone. Skip it if you agree.")
    return res


# ---------------------------------------------------------------- run

def load_results() -> dict[str, dict]:
    done = {}
    if RESULTS.exists():
        for line in RESULTS.read_text().splitlines():
            try:
                r = json.loads(line)
            except Exception:
                continue
            if "v" in r:
                done[r["record_id"]] = r
    return done


def cmd_run(a) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    lockf = open(LOCK, "w")
    try:
        fcntl.flock(lockf, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print(json.dumps({"ok": True, "skipped": "another run holds the lock"}))
        return
    if not QUEUE.exists():
        cmd_snapshot(a)
    items = json.loads(QUEUE.read_text())["items"]
    done = load_results()
    todo = [i for i in items if not done.get(i["record_id"], {}).get("contact_step")]
    if a.only:
        todo = [i for i in items if i["record_id"] in a.only.split(",")]
    if a.max:
        todo = todo[: a.max]
    deadline = time.time() + a.budget_min * 60
    n_done, errors = 0, 0
    total = len(items)
    with cf.ThreadPoolExecutor(a.lanes) as ex:
        futs = {}
        it = iter(todo)

        def submit_next():
            if time.time() > deadline:
                return
            nxt = next(it, None)
            if nxt:
                futs[ex.submit(worker, nxt)] = nxt

        for _ in range(a.lanes):
            submit_next()
        while futs:
            fin, _ = cf.wait(list(futs), return_when=cf.FIRST_COMPLETED)
            for f in fin:
                futs.pop(f)
                res = f.result()
                if "v" in res:
                    res = apply(res, not a.no_apply)
                    n_done += 1
                else:
                    errors += 1
                with open(RESULTS, "a") as fh:
                    fh.write(json.dumps(res) + "\n")
                if res.get("error") == "rate_limited":
                    deadline = 0  # stop starting new people; next LaunchAgent run resumes
                total_done = len(load_results())
                if total_done and total_done % PROGRESS_EVERY == 0 and "v" in res:
                    post(progress_line())
                submit_next()
    remaining = total - len(load_results())
    print(json.dumps({"ok": True, "reviewed_this_run": n_done, "errors": errors, "remaining": remaining}))
    if remaining == 0 and not (STATE_DIR / "final_posted").exists() and not a.only:
        cmd_summary(a)
        post(final_post())
        (STATE_DIR / "final_posted").write_text(now_et().isoformat())


def counts() -> dict:
    from collections import Counter
    done = load_results()
    c = Counter(r["v"].get("verdict") for r in done.values())
    ch = Counter((r.get("old_status") or "(blank)") + " -> " + r["new_status"] for r in done.values() if r.get("new_status"))
    return {"reviewed": len(done), "verdicts": dict(c), "status_changes": dict(ch)}


def progress_line() -> str:
    c = counts()
    total = len(json.loads(QUEUE.read_text())["items"])
    v = c["verdicts"]
    return (f"**YourProduct contact review:** {c['reviewed']} of {total} people done.\n"
            f"Reach out: {v.get('reach_out',0)}\nAlready in motion: {v.get('in_motion',0)}\n"
            f"Skip: {v.get('skip',0)}\nHold for you: {v.get('hold',0)}")


def final_post() -> str:
    return progress_line().replace("**YourProduct contact review:**", "**YourProduct contact review finished:**") + \
        "\nThe full list with stakes per person is in the vault note YourProduct Contact Review - 2026-12. Nothing was sent."


def cmd_status(_a) -> None:
    print(json.dumps(counts(), indent=1))


def cmd_summary(_a) -> None:
    done = load_results()
    rows = sorted(done.values(), key=lambda r: (r["v"].get("verdict", ""), -(r["v"].get("scores", {}).get("fit") or 0)))
    c = counts()
    out = ["---", "type: report", f"updated: {now_et():%Y-%m-%d}", "tags: [yourproduct, outreach, attio]", "---", "",
           "# YourProduct Contact Review (one person at a time)", "",
           "Requested by Owner on Dec 3, 2026 in the YourProduct Personal Network Outreach Batches thread. "
           "Every person on the Attio list YourProduct Launch - Contacts gets a deep review and a dated Attio note. Nothing is sent.", "",
           f"Reviewed: {c['reviewed']}", f"Verdicts: {json.dumps(c['verdicts'])}", f"Status changes: {json.dumps(c['status_changes'])}", ""]
    for verdict in ("hold", "reach_out", "in_motion", "skip"):
        grp = [r for r in rows if r["v"].get("verdict") == verdict]
        out += [f"## {verdict} ({len(grp)})", "", "| Person | Company | Fit | Rel | Up | Risk | Stakes | Status |", "|---|---|---|---|---|---|---|---|"]
        for r in grp:
            v, s = r["v"], r["v"].get("scores") or {}
            link = f"{v.get('name','?')}"
            stakes = (v.get("hold_question") or v.get("stakes") or "").replace("|", "/").replace("\n", " ")
            out.append(f"| {link} | {v.get('company','')} | {s.get('fit')} | {s.get('relationship')} | {s.get('upside')} | {s.get('risk')} | {stakes} | {(r.get('old_status') or 'blank')} -> {r.get('new_status') or 'same'} |")
        out.append("")
    SUMMARY_NOTE.parent.mkdir(parents=True, exist_ok=True)
    SUMMARY_NOTE.write_text("\n".join(out).replace("\u2014", ",").replace("\u2013", "-"))
    print(str(SUMMARY_NOTE))


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = p.add_subparsers(dest="cmd", required=True)
    sp.add_parser("snapshot")
    r = sp.add_parser("run")
    r.add_argument("--lanes", type=int, default=3)
    r.add_argument("--budget-min", type=float, default=50)
    r.add_argument("--max", type=int, default=0)
    r.add_argument("--only", default="")
    r.add_argument("--no-apply", action="store_true")
    sp.add_parser("status")
    sp.add_parser("summary")
    sp.add_parser("contacts-apply")
    a = p.parse_args()
    {"snapshot": cmd_snapshot, "run": cmd_run, "status": cmd_status, "summary": cmd_summary,
     "contacts-apply": cmd_contacts_apply}[a.cmd](a)


if __name__ == "__main__":
    main()
