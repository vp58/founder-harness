#!/usr/bin/env python3
"""Source registry for the pre-draft and pre-proposal context sweep.

Rule `full-context-sweep-before-proposing` (P0). Principle: scan every system, not a fixed short list. Why
does it not scan all systems? What about Microsoft Teams? What about my other inboxes? What
about my other messaging platforms?"

This module searches for relevant context
using a REGISTRY of configured communication and record-keeping sources. Every entry is
searched by person, company, email domain and topic terms, in parallel, under a time box.

Rules the registry enforces:
  * Every source is listed in every result, as searched, unchecked (with the exact error and
    the unblock step) or banned. Nothing is skipped silently.
  * A CORE source that cannot be read makes the sweep `unavailable`, and callers fail closed
    (the draft or proposal is held).
  * iMessage and SMS are BANNED (2FA channel, see the access control rule -
    2FA Channel and 1Password.md). They appear as banned and are never read.
  * New integrations auto-join: drop a module in `context_sources.d/` that defines SOURCE (a
    dict with id, label, core, search) and it is loaded on the next run. Any integration skill
    under x_System/Skills/utilities/api/ that is not mapped here is reported as
    "unregistered", so a new tool can never sit outside the sweep unnoticed.

Search adapters take (terms, person, domains) and return a list of evidence lines. They raise
on any access failure; the sweep records the exact message.

CLI: context_sources.py --person "PersonJ" --terms "proposal,shipping" [--domain example.com]
     context_sources.py --list   (registry and status, no searches)
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import datetime as dt
import importlib.util as _ilu
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

VAULT = Path(__file__).resolve().parents[5]
GWS = VAULT / "x_System/Scripts/gws-acct"
GET_SECRET = VAULT / "x_System/Scripts/get-secret.sh"
TEAMS_DIR = VAULT / "x_System/Skills/utilities/api/teams-api/scripts"
ATTIO_READ = VAULT / "x_System/Skills/utilities/attio/scripts/attio_read.py"
LINEAR_GQL = VAULT / "x_System/Skills/utilities/api/linear-api/scripts/linear_gql.sh"
API_SKILLS = VAULT / "x_System/Skills/utilities/api"
PLUGIN_DIR = Path(__file__).resolve().parent / "context_sources.d"
LOOKBACK_DAYS = 365
PER_SOURCE_TIMEOUT = int(os.environ.get("CONTEXT_SOURCE_TIMEOUT", "75"))
CORE_RETRY_DELAY = 5
_sweep_sleep = time.sleep  # patched in tests
MAX_LINES = 8


def _q(terms: list[str], n: int = 4) -> list[str]:
    return [t for t in terms if t][:n]


def _gmail_fast():
    """gmail_fast.py under one shared module name, so the sweep reuses the token that
    prior_context_check took on the main thread."""
    name = "harness_gmail_fast"
    mod = sys.modules.get(name)
    if mod is None:
        spec = _ilu.spec_from_file_location(name, Path(__file__).resolve().parent / "gmail_fast.py")
        mod = _ilu.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
    return mod


def _gws(account: str, service: list[str], params: dict, timeout: int = 45) -> dict:
    if service[:3] == ["gmail", "users", "messages"] and service[3:] in (["list"], ["get"]):
        # One-token reader first (each gws-acct start reads the Keychain again,
        # which failed under load). Any problem falls through to gws-acct below.
        try:
            gf = _gmail_fast()
            if service[3] == "list":
                return gf.messages_list(account, params["q"], params.get("maxResults", MAX_LINES), min(timeout, 25))
            return gf.messages_get(account, params["id"], params.get("format", "full"), min(timeout, 25))
        except Exception:  # noqa: BLE001
            pass
    r = subprocess.run([str(GWS), account, *service, "--params", json.dumps(params)],
                       capture_output=True, text=True, timeout=timeout)
    if r.returncode != 0:
        raise RuntimeError(f"rc={r.returncode}: {(r.stderr or r.stdout).strip()[-250:]}")
    return json.loads(r.stdout or "{}")


# ---------- adapters ----------

def _gmail_topic(account: str):
    """Topic search: catches mail to the person's OTHER addresses and threads where they are
    only named. Address-keyed history is pulled separately by prior_context_check."""
    def run(terms, person, domains):
        parts = []
        if person:
            parts.append(f'"{person}"')
        parts += [f"from:{d} OR to:{d}" for d in domains[:2]]
        topic = " OR ".join(f'"{t}"' for t in _q(terms, 5) if t.lower() not in person.lower())
        if not parts and not topic:
            return []
        q = "(" + " OR ".join(parts) + ")" if parts else ""
        if topic:
            q = f"{q} ({topic})".strip()
        q += f" newer_than:{LOOKBACK_DAYS}d -category:promotions -category:updates"
        lst = _gws(account, ["gmail", "users", "messages", "list"], {"userId": "me", "q": q, "maxResults": 8})
        out = []
        for ref in (lst.get("messages") or [])[:MAX_LINES]:
            m = _gws(account, ["gmail", "users", "messages", "get"],
                     {"userId": "me", "id": ref["id"], "format": "metadata"})
            if "DRAFT" in (m.get("labelIds") or []):
                continue
            h = {x["name"].lower(): x["value"] for x in m.get("payload", {}).get("headers", [])}
            tag = "SENT BY OWNER" if "SENT" in (m.get("labelIds") or []) else "received"
            out.append(f"{tag} | {h.get('date','')} | from {h.get('from','')} | to {h.get('to','')} | "
                       f"{h.get('subject','')} | {m.get('snippet','')[:300]}")
        return out
    return run


def _drive(account: str):
    def run(terms, person, domains):
        ts = ([person] if person else []) + _q(terms, 3)
        clauses = " or ".join("fullText contains '" + t.replace("'", " ") + "'" for t in ts if t)
        if not clauses:
            return []
        r = _gws(account, ["drive", "files", "list"], {
            "q": f"({clauses}) and trashed = false", "pageSize": MAX_LINES, "orderBy": "modifiedTime desc",
            "fields": "files(id,name,modifiedTime,webViewLink)", "corpora": "allDrives",
            "includeItemsFromAllDrives": True, "supportsAllDrives": True})
        return [f"{f.get('modifiedTime','')[:10]} | {f.get('name','')} | {f.get('webViewLink','')}"
                for f in r.get("files") or []]
    return run


def _calendar(account: str):
    def run(terms, person, domains):
        ts = ([person] if person else []) + list(domains[:1]) + _q(terms, 2)
        start = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=LOOKBACK_DAYS)).strftime("%Y-%m-%dT00:00:00Z")
        out = []
        for t in dict.fromkeys(x for x in ts if x):
            r = _gws(account, ["calendar", "events", "list"], {
                "calendarId": "primary", "q": t, "timeMin": start, "maxResults": 5,
                "singleEvents": True, "orderBy": "startTime"})
            for e in r.get("items") or []:
                s = (e.get("start") or {}).get("dateTime") or (e.get("start") or {}).get("date", "")
                out.append(f"{s[:16]} | {e.get('summary','')} | {e.get('htmlLink','')}")
            if len(out) >= MAX_LINES:
                break
        return out[:MAX_LINES]
    return run


# Teams is NON-CORE (a broken Teams read must not hang any
# operation"). A broken or slow Teams read is a labeled warning on the card, never a hold.
# Hard deadline, and after a failure the next calls skip Teams at once for TEAMS_SKIP_SEC
# instead of paying the deadline again on every card.
TEAMS_TIMEOUT = int(os.environ.get("TEAMS_SOURCE_TIMEOUT", "20"))
TEAMS_SKIP_SEC = int(os.environ.get("TEAMS_SKIP_SEC", "900"))
TEAMS_HEALTH = Path(os.environ.get("TEAMS_HEALTH_FILE",
                                   str(Path.home() / ".cache/harness/teams_health.json")))


def _teams_recent_failure() -> str:
    try:
        d = json.loads(TEAMS_HEALTH.read_text())
    except Exception:  # noqa: BLE001
        return ""
    age = time.time() - float(d.get("failed_at") or 0)
    if 0 <= age < TEAMS_SKIP_SEC:
        return f"skipped, Teams failed {int(age // 60)} min ago: {str(d.get('error') or '')[:200]}"
    return ""


def _teams_mark(error: str = "") -> None:
    try:
        TEAMS_HEALTH.parent.mkdir(parents=True, exist_ok=True)
        TEAMS_HEALTH.write_text(json.dumps({"failed_at": time.time(), "error": error[:400]} if error else {}))
    except Exception:  # noqa: BLE001
        pass


def _teams(terms, person, domains):
    """Non-core wrapper: hard deadline plus fast skip while Teams is known broken."""
    recent = _teams_recent_failure()
    if recent:
        raise RuntimeError(recent)
    ex = cf.ThreadPoolExecutor(max_workers=1)
    fut = ex.submit(_teams_search, terms, person, domains)
    try:
        out = fut.result(timeout=TEAMS_TIMEOUT)
    except cf.TimeoutError:
        _teams_mark(f"no answer within {TEAMS_TIMEOUT}s")
        raise RuntimeError(f"Teams no answer within {TEAMS_TIMEOUT}s")
    except Exception as e:  # noqa: BLE001
        _teams_mark(str(e))
        raise
    finally:
        ex.shutdown(wait=False, cancel_futures=True)
    _teams_mark("")
    return out


def _teams_search(terms, person, domains):
    """Microsoft Teams chats and channel messages via Graph search (scope ChannelMessage.Read.All, Chat.ReadWrite)."""
    sys.path.insert(0, str(TEAMS_DIR))
    try:
        import graph_auth  # noqa: E402
    finally:
        sys.path.pop(0)
    tok = graph_auth.get_access_token()
    ts = ([person] if person else []) + _q(terms, 4)
    qs = " OR ".join(f'"{t}"' for t in dict.fromkeys(x for x in ts if x))
    if not qs:
        return []
    r = graph_auth.graph_post("/search/query", {"requests": [{
        "entityTypes": ["chatMessage"], "query": {"queryString": qs}, "from": 0, "size": MAX_LINES}]}, tok)
    out = []
    for c in (r.get("value") or [{}])[0].get("hitsContainers") or []:
        for h in c.get("hits") or []:
            res = h.get("resource") or {}
            who = (((res.get("from") or {}).get("emailAddress") or {}).get("name")) or ""
            summ = re.sub(r"<[^>]+>", "", h.get("summary") or "")
            out.append(f"{res.get('createdDateTime','')[:16]} | {who} | {summ[:300]}")
    return out


def _attio(terms, person, domains):
    spec = _ilu.spec_from_file_location("attio_read", ATTIO_READ)
    mod = _ilu.module_from_spec(spec)
    spec.loader.exec_module(mod)
    tok = mod.load_token()
    recs = []
    if person:
        r = mod.attio_request(tok, "POST", "/objects/people/records/query",
                              {"filter": {"name": {"$contains": person}}, "limit": 3})
        if not r["ok"]:
            raise RuntimeError(f"people query HTTP {r['status']}: {r['error'][:200]}")
        recs += [("people", x) for x in r["data"].get("data", [])]
    for d in domains[:2]:
        r = mod.attio_request(tok, "POST", "/objects/companies/records/query",
                              {"filter": {"domains": {"domain": {"$eq": d}}}, "limit": 2})
        if not r["ok"]:
            raise RuntimeError(f"companies query HTTP {r['status']}: {r['error'][:200]}")
        recs += [("companies", x) for x in r["data"].get("data", [])]
    out = []
    for obj, rec in recs[:4]:
        rid = rec["id"]["record_id"]
        n = mod.attio_request(tok, "GET", f"/notes?parent_object={obj}&parent_record_id={rid}&limit=5")
        if not n["ok"]:
            raise RuntimeError(f"notes HTTP {n['status']}: {n['error'][:200]}")
        for note in n["data"].get("data", []):
            out.append(f"{note.get('created_at','')[:10]} | {obj} note | {note.get('title','')} | "
                       f"{(note.get('content_plaintext') or '')[:300]}")
    return out[:MAX_LINES]


def _hubspot(terms, person, domains):
    import urllib.request
    tok = subprocess.run(["bash", str(GET_SECRET), "hubspot-private-app-token"],
                         capture_output=True, text=True, timeout=20).stdout.strip()
    if not tok:
        raise RuntimeError("hubspot-private-app-token unreadable from Keychain")
    out = []
    q = person or (domains[0] if domains else (terms[0] if terms else ""))
    if not q:
        return []
    for obj, props in (("notes", ["hs_note_body", "hs_timestamp"]),
                       ("emails", ["hs_email_subject", "hs_email_text", "hs_timestamp"]),
                       ("calls", ["hs_call_title", "hs_call_body", "hs_timestamp"])):
        body = json.dumps({"query": q, "limit": 3, "properties": props}).encode()
        req = urllib.request.Request(f"https://api.hubapi.com/crm/v3/objects/{obj}/search", data=body,
                                     method="POST", headers={"Authorization": f"Bearer {tok}",
                                                             "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read())
        for x in data.get("results") or []:
            p = x.get("properties") or {}
            txt = " ".join(str(p.get(k) or "") for k in props[:-1])
            out.append(f"{str(p.get('hs_timestamp',''))[:10]} | hubspot {obj} | {re.sub(r'<[^>]+>', ' ', txt)[:300]}")
    return out[:MAX_LINES]


def _linear(terms, person, domains):
    ts = ([person] if person else []) + _q(terms, 2)
    out = []
    for t in dict.fromkeys(x for x in ts if x):
        r = subprocess.run(["bash", str(LINEAR_GQL),
                            "query($t:String!){ searchIssues(term:$t, first:3){ nodes{ identifier title updatedAt state{name} } } }",
                            json.dumps({"t": t})], capture_output=True, text=True, timeout=30)
        if r.returncode != 0:
            raise RuntimeError(f"rc={r.returncode}: {(r.stderr or r.stdout).strip()[-200:]}")
        for n in json.loads(r.stdout).get("data", {}).get("searchIssues", {}).get("nodes", []):
            out.append(f"{n['updatedAt'][:10]} | {n['identifier']} {n['title']} | {(n.get('state') or {}).get('name','')}")
    return out[:MAX_LINES]


def _not_connected(msg: str):
    def run(terms, person, domains):
        raise RuntimeError(msg)
    return run


# ---------- registry ----------
# core=True: unreadable means the sweep is `unavailable` and callers fail closed.
# Gmail mailboxes, Slack and the assistant threads are pulled by prior_context_check itself
# (address history, Slack search, vault rounds); they are listed here so coverage is one table.
REGISTRY: list[dict] = [
    {"id": "gmail-work", "label": "Gmail work (you@company.example, also receives other aliases)",
     "core": True, "search": _gmail_topic("work")},
    {"id": "gmail-personal", "label": "Gmail personal (you@personal.example, also receives other aliases)",
     "core": True, "search": _gmail_topic("personal")},
    {"id": "teams", "label": "Microsoft Teams chats and channels", "core": False, "search": _teams},
    {"id": "attio", "label": "Attio person and company notes", "core": True, "search": _attio},
    {"id": "drive-work", "label": "Google Drive work (docs, Gemini meeting notes)", "core": False, "search": _drive("work")},
    {"id": "drive-personal", "label": "Google Drive personal", "core": False, "search": _drive("personal")},
    {"id": "calendar-work", "label": "Calendar work", "core": False, "search": _calendar("work")},
    {"id": "calendar-personal", "label": "Calendar personal", "core": False, "search": _calendar("personal")},
    {"id": "hubspot", "label": "HubSpot notes, emails and calls", "core": False, "search": _hubspot},
    {"id": "linear", "label": "Linear issues (YourProduct workspace)", "core": False, "search": _linear},
    {"id": "outlook", "label": "Outlook mail (Microsoft 365)", "core": False, "search": _not_connected(
        "Outlook mail adapter is not connected. Unblock: grant the needed mail read permission, "
        "while signed in as you@company.example, then the sweep reads Outlook mail automatically.")},
    {"id": "whatsapp", "label": "WhatsApp", "core": False, "search": _not_connected(
        "WhatsApp adapter is not connected. Unblock: install a linked-device bridge, "
        "Owner scans its QR code with their phone's WhatsApp, then add context_sources.d/whatsapp.py.")},
    {"id": "signal", "label": "Signal", "core": False, "search": _not_connected(
        "Signal adapter is not connected. Unblock: link signal-cli as a secondary device, scan the QR code "
        "in Signal on their phone, then add context_sources.d/signal.py.")},
    {"id": "gong", "label": "Gong call transcripts", "core": False, "search": _not_connected(
        "adapter not wired into the sweep yet (helper exists: gong-api). Call recaps still arrive via Gmail.")},
    {"id": "attio-recordings", "label": "Attio call recordings and transcripts", "core": False, "search": _not_connected(
        "adapter not wired into the sweep yet (attio_read.py meetings and transcript). Attio notes are searched.")},
]
# Read by prior_context_check, shown in the same coverage table.
BUILTIN = [
    {"id": "slack", "label": "Slack (YourCompany workspace incl. Slack Connect channels)", "core": True},
    {"id": "vault", "label": "Owner's assistant threads (Discord), task files and suppressions", "core": True},
]
BANNED = [{"id": "imessage-sms", "label": "iMessage and SMS",
           "reason": "never read: Owner's 2FA channel (Agent Access Control rule)"}]
# API skills that hold no conversations with people (tools, publishing, analytics).
NON_CONTEXT_SKILLS = {
    "ahrefs-api", "blotato-api", "brainboot-api", "canva-api", "chartmogul-api", "clearbit-api", "cloudflare-api",
    "gamma-api", "github-api", "google-search-performance", "higgsfield-api", "hubspot-data-model", "hunter-api",
    "ibkr-api", "ideogram-api", "n8n-yourcompany-api", "primeindexer-api", "proposal-tool", "quickbooks-api",
    "x-api", "yourcompany-api", "notion-api", "jira-api", "linkedin", "zoom",
}
SKILL_TO_SOURCE = {
    "gmail-api": "gmail-work", "apple-mail-api": "gmail-personal", "google-drive-api": "drive-work",
    "google-calendar-api": "calendar-work", "teams-api": "teams", "slack-api": "slack", "discord-api": "vault",
    "hubspot": "hubspot", "linear-api": "linear", "gong-api": "gong",
}


def load_registry() -> list[dict]:
    reg = list(REGISTRY)
    if PLUGIN_DIR.exists():
        for f in sorted(PLUGIN_DIR.glob("*.py")):
            spec = _ilu.spec_from_file_location(f"ctxsrc_{f.stem}", f)
            mod = _ilu.module_from_spec(spec)
            spec.loader.exec_module(mod)
            src = getattr(mod, "SOURCE", None)
            if src:
                reg = [r for r in reg if r["id"] != src["id"]] + [src]
    return reg


def unregistered_skills() -> list[str]:
    if not API_SKILLS.exists():
        return []
    known = set(NON_CONTEXT_SKILLS) | set(SKILL_TO_SOURCE)
    plugin_ids = {r["id"] for r in load_registry()}
    return sorted(d.name for d in API_SKILLS.iterdir()
                  if d.is_dir() and not d.name.startswith((".", "_")) and d.name not in known
                  and d.name.replace("-api", "") not in plugin_ids)


def sweep(terms: list[str], person: str = "", domains: list[str] | None = None,
          registry: list[dict] | None = None) -> dict:
    """Search every registered source in parallel. Returns
    {status, lines, coverage: [{id,label,core,state,detail,hits}], errors}."""
    reg = registry if registry is not None else load_registry()
    domains = [d for d in (domains or []) if d]
    cov, lines, errors, warnings = [], [], [], []

    def one(src):
        t0 = time.time()
        try:
            hits = src["search"](terms, person, domains) or []
            return src, "searched", hits, f"{len(hits)} hits in {time.time() - t0:.0f}s"
        except Exception as e:  # noqa: BLE001
            return src, "unchecked", [], str(e)[:400]

    def run_round(sources: list[dict]) -> dict[str, tuple]:
        """Enforce a per-source deadline. Waiting in
        as_completed() without a timeout lets one hung Graph or Drive call block the whole
        card. A source still running at the deadline is `unchecked`, and the pool is
        abandoned without waiting for it."""
        got: dict[str, tuple] = {}
        ex = cf.ThreadPoolExecutor(max_workers=max(1, len(sources)))
        futs = {ex.submit(one, s): s for s in sources}
        try:
            for fut in cf.as_completed(futs, timeout=PER_SOURCE_TIMEOUT):
                src, state, hits, detail = fut.result()
                got[src["id"]] = (src, state, hits, detail)
        except cf.TimeoutError:
            pass
        finally:
            ex.shutdown(wait=False, cancel_futures=True)
        for fut, src in futs.items():
            if src["id"] not in got:
                got[src["id"]] = (src, "unchecked", [], f"no answer within {PER_SOURCE_TIMEOUT}s")
        return got

    results = run_round(reg)
    # One retry for a CORE source that failed (transient credential, rate limit or network
    # errors were the usual cause). Still fails closed if the retry also fails.
    retry = [r[0] for r in results.values() if r[1] != "searched" and r[0].get("core")]
    if retry:
        _sweep_sleep(CORE_RETRY_DELAY)
        for sid, r in run_round(retry).items():
            if r[1] == "searched":
                results[sid] = (r[0], r[1], r[2], r[3] + " (passed on retry)")
            else:
                results[sid] = (r[0], r[1], r[2], f"{results[sid][3]} | retry: {r[3]}")
    for src, state, hits, detail in results.values():
        cov.append({"id": src["id"], "label": src["label"], "core": bool(src.get("core")),
                    "state": state, "detail": detail, "hits": len(hits)})
        lines += [f"[{src['label']}] {h}" for h in hits[:MAX_LINES]]
        if state != "searched":
            if src.get("core"):
                errors.append(f"core source {src['id']} unreadable: {detail}")
            else:
                # Non-core: a labeled warning on the card, never a block.
                warnings.append(f"{'Teams' if src['id'] == 'teams' else src['id']} unchecked: {detail[:160]}")
    for b in BANNED:
        cov.append({"id": b["id"], "label": b["label"], "core": False, "state": "banned", "detail": b["reason"], "hits": 0})
    for s in unregistered_skills():
        cov.append({"id": s, "label": f"{s} (integration not in the registry)", "core": False,
                    "state": "unregistered", "detail": "add a context_sources.d adapter or list it as non-conversation", "hits": 0})
    order = {"searched": 0, "unchecked": 1, "unregistered": 2, "banned": 3}
    cov.sort(key=lambda c: (order.get(c["state"], 9), c["id"]))
    return {"status": "unavailable" if errors else "pass", "lines": lines, "coverage": cov, "errors": errors,
            "warnings": warnings}


def coverage_line(res: dict) -> str:
    ok = [c["id"] for c in res["coverage"] if c["state"] == "searched"]
    bad = [f"{c['id']} ({c['detail'][:120]})" for c in res["coverage"] if c["state"] in ("unchecked", "unregistered")]
    return f"searched {len(ok)}: {', '.join(ok)}" + (f"; UNCHECKED {len(bad)}: {'; '.join(bad)}" if bad else "")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--person", default="")
    ap.add_argument("--terms", default="")
    ap.add_argument("--domain", action="append", default=[])
    a = ap.parse_args()
    if a.list:
        for r in load_registry() + BUILTIN:
            print(f"{'CORE ' if r.get('core') else '     '}{r['id']:<18} {r['label']}")
        for b in BANNED:
            print(f"BAN  {b['id']:<18} {b['label']}: {b['reason']}")
        for s in unregistered_skills():
            print(f"NEW? {s:<18} not in registry")
        return
    res = sweep([t.strip() for t in a.terms.split(",") if t.strip()], a.person, a.domain)
    print(json.dumps(res, indent=2))
    sys.exit(0 if res["status"] == "pass" else 3)


if __name__ == "__main__":
    main()
