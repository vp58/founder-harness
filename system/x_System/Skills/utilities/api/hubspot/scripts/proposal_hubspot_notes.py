#!/usr/bin/env python3
# RETIRED. Proposal logging belongs in the product that generates the proposal.
# Keep this reference implementation disabled when the product handles logging.
"""Log a "Proposal generated" note in HubSpot for every new YourCompany proposal.

When generating a proposal, add a link to
the proposal in a HubSpot note associated with both the company and the contact.
Include the generator, timestamp, Slack channel, a link to the conversation
with YourProduct and the proposal link. Exclude commercial details that a sales representative may edit
after generation. Record only immutable facts. Omit price, plan, seats, line items,
totals, dates, team, status or prepared-for: only customer, who, when, channel, YourProduct thread, links, ids.

Flow (scheduled every 2 minutes through run-cron.sh):
  1. GET  proposal.yourcompany.net/api/hubspot-notes/pending  (service key, proposals with no note yet)
  2. Find the HubSpot deal, company and main contact.
  3. Ask YourProduct (YourCompany workspace, platform MCP product_ask) to create the note through YourProduct's own HubSpot
     connection, "YourProduct for HubSpot", associated to company, contact and deal. Then read the note
     back and require that source, the exact body and every association.
  4. POST /api/proposals/<id>/hubspot-note to record the result on the proposal (shows in proposal_status).

Test proposals (fields.is_test or a TEST CLIENT name) are recorded as skipped and never touch HubSpot.
Keep the HubSpot key in a local credential store and never copy it into the Worker.

Write attribution matters. The note
must come from YourProduct's HubSpot connection. The separate lookup credential
is used here for READS only (matching records, dedupe, read-back). There is no fallback write with it: if YourProduct
cannot create the note, the proposal is marked failed and #errors sees it.

Usage:
  proposal_hubspot_notes.py [--since ISO] [--proposal-id prop_x] [--dry-run]
Exit 1 when any proposal failed or had no HubSpot match, so run-cron.sh posts it to #errors.
"""
from __future__ import annotations
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(next(p for p in _Path(__file__).resolve().parents if (p / "x_System").is_dir()) / "x_System/Scripts"))
import owner_settings as _owner_settings      # the owner's time zone (owner.yaml), read each time this runs

import argparse
import html
import json
import re
import subprocess
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

GET_SECRET = "__HARNESS_HOME__/x_System/Scripts/get-secret.sh"
APP = "https://proposal.yourcompany.net"
HS = "https://api.hubapi.com"
PORTAL = "YOUR_HUBSPOT_PORTAL_ID"
GO_LIVE = "2026-11-11T00:00:00Z"
PRODUCT_HUBSPOT_APP_ID = "YOUR_HUBSPOT_APP_ID"  # App ID for the configured YourProduct HubSpot connection
BRIDGE = "__HARNESS_HOME__/x_System/Scripts/http_mcp_bridge.py"
NOTE_TO_CONTACT, NOTE_TO_COMPANY, NOTE_TO_DEAL = 202, 190, 214
ET = ZoneInfo(_owner_settings.time_zone())


def secret(name: str) -> str:
    out = subprocess.run([GET_SECRET, name], capture_output=True, text=True, timeout=20)
    if out.returncode != 0 or not out.stdout.strip():
        raise SystemExit(f"credential {name} unavailable (get-secret.sh rc={out.returncode})")
    return out.stdout.strip()


def call(method: str, url: str, token: str, body: dict | None = None) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={
        "Authorization": f"Bearer {token}", "Content-Type": "application/json", "User-Agent": "proposal-hubspot-notes"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            raw = r.read()
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"{method} {url.split('?')[0]} -> HTTP {e.code}: {e.read()[:300].decode(errors='replace')}")


class HubSpot:
    def __init__(self, token: str):
        self.t = token

    def assoc(self, obj: str, oid: str, to: str) -> list[str]:
        r = call("GET", f"{HS}/crm/v4/objects/{obj}/{oid}/associations/{to}?limit=100", self.t)
        return [str(x["toObjectId"]) for x in r.get("results", [])]

    def get(self, obj: str, oid: str, props: list[str]) -> dict | None:
        try:
            return call("GET", f"{HS}/crm/v3/objects/{obj}/{oid}?properties={','.join(props)}", self.t)
        except RuntimeError as e:
            if "HTTP 404" in str(e):
                return None
            raise

    def search(self, obj: str, filters: list[dict], props: list[str]) -> list[dict]:
        r = call("POST", f"{HS}/crm/v3/objects/{obj}/search", self.t,
                 {"filterGroups": [{"filters": filters}], "properties": props, "limit": 10})
        return r.get("results", [])


def product_ask(question: str) -> str:
    """Ask the YourCompany YourProduct through the platform MCP bridge (key read from Keychain by the bridge)."""
    p = subprocess.Popen([sys.executable, BRIDGE, "yourproduct"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    try:
        def rpc(i: int, method: str, params: dict) -> dict:
            p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": i, "method": method, "params": params}) + "\n")
            p.stdin.flush()
            while True:
                line = p.stdout.readline()
                if not line:
                    raise RuntimeError("YourProduct MCP bridge closed")
                try:
                    o = json.loads(line)
                except ValueError:
                    continue
                if o.get("id") == i:
                    if "error" in o:
                        raise RuntimeError(f"YourProduct MCP error: {o['error']}")
                    res = o.get("result") or {}
                    return json.loads(res["content"][0]["text"]) if "content" in res else res
        rpc(1, "initialize", {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "proposal-hubspot-notes", "version": "1"}})
        p.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n")
        p.stdin.flush()
        r = rpc(2, "tools/call", {"name": "product_ask", "arguments": {"question": question}})
        for i in range(3, 10):  # up to ~16 more minutes
            if r.get("status") != "running":
                break
            r = rpc(i, "tools/call", {"name": "product_wait_for_answer", "arguments": {"askId": r["askId"]}})
        if r.get("status") != "answered":
            raise RuntimeError(f"YourProduct did not answer: {json.dumps(r)[:300]}")
        return str(r.get("answer") or "")
    finally:
        p.terminate()


def create_note_via_product(hs: HubSpot, payload: dict) -> str:
    q = ("System task from the YourCompany proposal generator (automated, no human is reading this reply). "
         "Using this workspace's HubSpot connection, call createCrmObject ONCE to create a HubSpot note (object type: notes) "
         "with EXACTLY this JSON as the request body. Do not change, summarise or reformat any field, do not add anything, "
         "do not create anything else, do not post to Slack.\n\n```json\n" + json.dumps(payload) + "\n```\n\n"
         'Reply with only one line of JSON: {"note_id": "<the new note id>"} or {"error": "<exact error>"}.')
    ans = product_ask(q)
    m = re.search(r'"note_id"\s*:\s*"?(\d+)', ans)
    if not m:
        raise RuntimeError(f"YourProduct did not create the note: {ans[:300]}")
    return m.group(1)


def verify_product_note(hs: HubSpot, note_id: str, body: str, assoc: list[tuple[str, int]]) -> None:
    n = call("GET", f"{HS}/crm/v3/objects/notes/{note_id}?properties=hs_note_body,hs_object_source_id,hs_object_source_detail_1"
                    "&associations=companies,contacts,deals", hs.t)
    pr = n.get("properties", {})
    if str(pr.get("hs_object_source_id")) != PRODUCT_HUBSPOT_APP_ID:
        raise RuntimeError(f"note {note_id} came from {pr.get('hs_object_source_detail_1')!r}, not YourProduct for HubSpot")
    if pr.get("hs_note_body") != body:
        raise RuntimeError(f"note {note_id} body differs from the generated body")
    got = {i["id"] for v in n.get("associations", {}).values() for i in v.get("results", [])}
    missing = {i for i, _ in assoc} - got
    if missing:
        raise RuntimeError(f"note {note_id} is missing associations {sorted(missing)}")


def existing_product_note(hs: HubSpot, proposal_id: str) -> str | None:
    """Dedupe: a YourProduct-created note already carrying this proposal id (e.g. a retry after a slow answer)."""
    for x in hs.search("notes", [{"propertyName": "hs_note_body", "operator": "CONTAINS_TOKEN", "value": proposal_id},
                                 {"propertyName": "hs_object_source_id", "operator": "EQ", "value": PRODUCT_HUBSPOT_APP_ID}],
                       ["hs_object_source_id"]):
        return x["id"]
    return None


def split_name(full: str) -> tuple[str, str]:
    parts = full.strip().split()
    return (parts[0], " ".join(parts[1:])) if len(parts) > 1 else (full.strip(), "")


def main_contact_name(fields: dict, company: str) -> str:
    prepared = str(fields.get("prepared_for") or "")
    name = prepared.split(",")[0].strip()
    return "" if not name or name.lower() == company.lower() else name


def resolve(hs: HubSpot, p: dict) -> dict:
    f = p["fields"]
    company_name = p["company_name"]
    deal_id = str(f.get("hubspot_deal_id") or "").strip()
    out = {"deal_ids": [], "company_ids": [], "contact_ids": [], "notes": []}
    deal_companies: list[str] = []
    deal_contacts: list[str] = []
    if deal_id:
        if hs.get("deals", deal_id, ["dealname"]):
            out["deal_ids"] = [deal_id]
            deal_companies = hs.assoc("deals", deal_id, "companies")
            deal_contacts = hs.assoc("deals", deal_id, "contacts")
        else:
            out["notes"].append(f"deal {deal_id} not found")

    # Person: explicit id, then email, then the prepared_for name among deal contacts, then a name search.
    contact = str(f.get("hubspot_contact_id") or "").strip()
    if not contact and f.get("contact_email"):
        hits = hs.search("contacts", [{"propertyName": "email", "operator": "EQ", "value": str(f["contact_email"]).strip()}], ["email"])
        contact = hits[0]["id"] if hits else ""
    name = main_contact_name(f, company_name)
    if not contact and name and deal_contacts:
        first, last = split_name(name)
        for cid in deal_contacts:
            c = hs.get("contacts", cid, ["firstname", "lastname"]) or {}
            pr = c.get("properties", {})
            if (pr.get("firstname") or "").strip().lower() == first.lower() and (pr.get("lastname") or "").strip().lower() == last.lower():
                contact = cid
                break
    if not contact and name:
        first, last = split_name(name)
        flt = [{"propertyName": "firstname", "operator": "EQ", "value": first}]
        if last:
            flt.append({"propertyName": "lastname", "operator": "EQ", "value": last})
        hits = hs.search("contacts", flt, ["firstname", "lastname", "company", "email"])
        scoped = [h for h in hits if company_name.lower() in str(h["properties"].get("company") or "").lower()
                  or company_name.lower() in str(h["properties"].get("email") or "").lower()]
        if len(scoped) == 1 or len(hits) == 1:
            contact = (scoped or hits)[0]["id"]
    if not contact and len(deal_contacts) == 1:
        contact = deal_contacts[0]
    if contact:
        out["contact_ids"] = [contact]
    else:
        out["notes"].append(f"no HubSpot contact matched '{name or 'prepared_for missing'}'")

    # Company: explicit id, then the deal's company, then the contact's company, then a unique name match.
    company = str(f.get("hubspot_company_id") or "").strip()
    if not company and deal_companies:
        company = deal_companies[0]
    if not company and contact:
        cc = hs.assoc("contacts", contact, "companies")
        company = cc[0] if cc else ""
    if not company:
        hits = hs.search("companies", [{"propertyName": "name", "operator": "EQ", "value": company_name}], ["name", "domain"])
        company = hits[0]["id"] if len(hits) == 1 else ""
    if company:
        out["company_ids"] = [company]
    else:
        out["notes"].append(f"no HubSpot company matched '{company_name}'")
    return out


def fmt_time(iso: str) -> str:
    dt = datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(ET)
    return dt.strftime("%B %-d, %Y at %-I:%M %p ET")


def link(url: str, label: str) -> str:
    return f'<a href="{html.escape(url, quote=True)}">{html.escape(label)}</a>'


def note_body(p: dict, ids: dict) -> str:
    f = p["fields"]
    e = html.escape
    who = str(f.get("generated_by") or "").strip()
    who_email = str(f.get("generated_by_email") or "").strip()
    if not who:
        who = str(f.get("account_lead") or "").strip() or (p.get("owner_email") or "")
        who_email = who_email or str(f.get("account_lead_email") or "") or (p.get("owner_email") or "")
    generated = f"{e(who)}" + (f" ({e(who_email)})" if who_email and who_email != who else "") + " via YourProduct"
    channel = str(f.get("slack_channel") or "").strip()
    channel_id = str(f.get("slack_channel_id") or "").strip()
    convo = str(f.get("product_conversation_url") or "").strip()
    if channel and channel_id:
        channel_html = link(f"https://yourcompany.slack.com/archives/{channel_id}", channel)
    else:
        channel_html = e(channel or channel_id or "Not recorded")
    rows = [
        ("Customer", e(p["company_name"])),
        ("Generated by", generated),
        ("Time", e(fmt_time(p["created_at"]))),
        ("Slack channel", channel_html),
        ("Conversation with YourProduct", link(convo, "Open the Slack thread") if convo else "Not recorded"),
        ("Proposal (internal draft)", link(p["draft_url"], p["draft_url"])),
        ("Customer link", link(p["public_url"], p["public_url"])),
    ]
    # Record only data that cannot change after generation. A rep may edit price, plan,
    # seats, term, dates, team and status later, so none of those go in the note.
    if ids["deal_ids"]:
        rows.append(("Deal", link(f"https://app.hubspot.com/contacts/{PORTAL}/record/0-3/{ids['deal_ids'][0]}", "Open the HubSpot deal")))
    rows.append(("Proposal ID", e(p["id"])))
    lis = "".join(f"<li><strong>{k}:</strong> {v}</li>" for k, v in rows)
    return f"<p><strong>Proposal generated</strong></p><ul>{lis}</ul>"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", default=GO_LIVE)
    ap.add_argument("--proposal-id")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    app_key = secret("proposal-gen-service-api-key")
    q = f"proposal_id={a.proposal_id}" if a.proposal_id else f"since={a.since}"
    pending = call("GET", f"{APP}/api/hubspot-notes/pending?{q}", app_key).get("proposals", [])
    if not pending:
        print("no proposals waiting for a HubSpot note")
        return 0
    hs = HubSpot(secret("hubspot-private-app-token"))
    problems = 0
    for p in pending:
        label = f"{p['id']} {p['company_name']}"
        if p.get("is_test"):
            print(f"SKIP test proposal {label}")
            if not a.dry_run:
                call("POST", f"{APP}/api/proposals/{p['id']}/hubspot-note", app_key, {"outcome": "skipped", "reason": "test proposal"})
            continue
        try:
            ids = resolve(hs, p)
            body = note_body(p, ids)
            assoc = ([(c, NOTE_TO_COMPANY) for c in ids["company_ids"]] + [(c, NOTE_TO_CONTACT) for c in ids["contact_ids"]]
                     + [(d, NOTE_TO_DEAL) for d in ids["deal_ids"]])
            if not ids["company_ids"] and not ids["contact_ids"]:
                problems += 1
                print(f"NO MATCH {label}: {'; '.join(ids['notes'])}")
                if not a.dry_run:
                    call("POST", f"{APP}/api/proposals/{p['id']}/hubspot-note", app_key,
                         {"outcome": "skipped", "reason": "no HubSpot company or contact matched: " + "; ".join(ids["notes"])})
                continue
            if a.dry_run:
                print(f"DRY {label} -> companies {ids['company_ids']} contacts {ids['contact_ids']} deals {ids['deal_ids']} {ids['notes']}\n{body}")
                continue
            ts = datetime.fromisoformat(p["created_at"].replace("Z", "+00:00")).astimezone(timezone.utc)
            payload = {
                "properties": {"hs_timestamp": ts.strftime("%Y-%m-%dT%H:%M:%S.000Z"), "hs_note_body": body},
                "associations": [{"to": {"id": i}, "types": [{"associationCategory": "HUBSPOT_DEFINED", "associationTypeId": t}]} for i, t in assoc],
            }
            note_id = existing_product_note(hs, p["id"]) or create_note_via_product(hs, payload)
            verify_product_note(hs, note_id, body, assoc)
            note = {"id": note_id}
            call("POST", f"{APP}/api/proposals/{p['id']}/hubspot-note", app_key, {
                "outcome": "logged", "note_id": note.get("id"), "company_ids": ids["company_ids"],
                "contact_ids": ids["contact_ids"], "deal_ids": ids["deal_ids"], "reason": "; ".join(ids["notes"]) or None})
            print(f"LOGGED {label} note {note.get('id')} companies {ids['company_ids']} contacts {ids['contact_ids']} deals {ids['deal_ids']} {ids['notes']}")
            if ids["notes"]:
                problems += 1
        except Exception as ex:  # noqa: BLE001 - one bad proposal must not block the rest
            problems += 1
            print(f"FAILED {label}: {ex}")
            if not a.dry_run:  # three failures park it, so #errors is not paged every 2 minutes
                try:
                    call("POST", f"{APP}/api/proposals/{p['id']}/hubspot-note", app_key, {"outcome": "failed", "reason": str(ex)[:500]})
                except Exception:  # noqa: BLE001
                    pass
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
