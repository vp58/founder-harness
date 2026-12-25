#!/usr/bin/env python3
"""Check a HubSpot marketing email's audience against everyone who must not get it. READ-ONLY.

  marketing_never_send.py audit --email <id>    exit 0 clean, 2 people would wrongly get it, 3 could not check
  marketing_never_send.py replay --email-name "[YourProduct] YourProduct offer opens"    who already got a sent email

Rules live in ../reference/marketing-never-send-rules.json. People are found by searching contact and
company records directly, never by reading the suppression list, so this is an independent check on it.
Any read error exits 3: an unreadable source is never a pass.
"""
import argparse, json, subprocess, sys, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve()
RULES = HERE.parent.parent / "reference/marketing-never-send-rules.json"
SECRET = HERE.parents[5] / "Scripts/get-secret.sh"
PROPS = ["email", "hs_marketable_status", "hs_email_optout", "hs_email_optout_SUBSCRIPTION_ID", "yourco_max_user_level__c",
         "site-b_audience", "site-b_yourco_overlap", "hs_email_last_email_name",
         "hs_email_hard_bounce_reason_enum", "hs_email_quarantined", "hs_email_bad_address"]
_tok = None


class ReadError(Exception):
    pass


def api(path, body=None):
    global _tok
    if not _tok:
        _tok = subprocess.run([str(SECRET), "hubspot-private-app-token"], capture_output=True, text=True, timeout=30).stdout.strip()
        if not _tok:
            raise ReadError("HubSpot token unavailable")
    err = ""
    for k in range(7):
        req = urllib.request.Request("https://api.hubapi.com" + path, data=None if body is None else json.dumps(body).encode(),
                                     headers={"Authorization": "Bearer " + _tok, "Content-Type": "application/json"})
        try:
            return json.load(urllib.request.urlopen(req, timeout=25))
        except urllib.error.HTTPError as e:
            err = f"HTTP {e.code} {e.read().decode()[:200]}"
            if e.code not in (429, 500, 502, 503, 504):
                break
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            err = str(e)
        time.sleep(0.6 + k)
    raise ReadError(f"{path.split('?')[0]}: {err}")


def pages(path, body=None):
    after = None
    while True:
        if body is None:
            d = api(path + (f"&after={after}" if after else ""))
        else:
            d = api(path, dict(body, after=after) if after else body)
        yield from d.get("results", [])
        after = d.get("paging", {}).get("next", {}).get("after")
        if not after:
            return


def eq(p, v):
    return {"propertyName": p, "operator": "EQ", "value": v}


def search(filters):
    d = {"filterGroups": [{"filters": filters}], "properties": PROPS, "limit": 200}
    return {r["id"]: r["properties"] for r in pages("/crm/v3/objects/contacts/search", d)}


def read(ids):
    out, ids = {}, sorted(ids)
    for k in range(0, len(ids), 100):
        for r in api("/crm/v3/objects/contacts/batch/read", {"properties": PROPS, "inputs": [{"id": i} for i in ids[k:k + 100]]})["results"]:
            out[r["id"]] = r["properties"]
    return out


def members(list_id):
    return {str(r["recordId"]) for r in pages(f"/crm/v3/lists/{list_id}/memberships?limit=250")}


def sendable(p):
    """HubSpot itself skips everyone else: opted out, non-marketing, bounced, quarantined."""
    return (p["hs_marketable_status"] == "true" and p["hs_email_optout"] != "true" and p["hs_email_optout_SUBSCRIPTION_ID"] != "true"
            and not p["hs_email_hard_bounce_reason_enum"] and p["hs_email_quarantined"] != "true" and p["hs_email_bad_address"] != "true")


def protected(rules):
    """{contact id: {props, why}} for everyone the rules cover, sendable or not."""
    allow, out = {e.lower() for e in rules["exceptions"]}, {}

    def add(found, why, keep=lambda p: True):
        for i, p in found.items():
            if (p.get("email") or "").lower() not in allow and keep(p):
                out.setdefault(i, {"props": p, "why": []})["why"].append(why)

    def company(c):
        ids = {str(r["toObjectId"]) for r in pages(f"/crm/v4/objects/companies/{c['id']}/associations/contacts?limit=500")}
        guests = c["rule"] == "no_guests"
        return (read(ids), "Customer: " + c["name"] + (" (guests)" if guests else ""),
                (lambda p: (p["yourco_max_user_level__c"] or "").lower() == "guest") if guests else (lambda p: True))

    # Companies customer success marked in HubSpot count too, so the one field there is enough.
    known = {c["id"] for c in rules["companies"]}
    marked = [{"id": r["id"], "name": r["properties"]["name"], "rule": r["properties"][rules["company_property"]]}
              for r in pages("/crm/v3/objects/companies/search", {"filterGroups": [{"filters": [{"propertyName": rules["company_property"], "operator": "HAS_PROPERTY"}]}],
                                                                  "properties": ["name", rules["company_property"]], "limit": 100}) if r["id"] not in known]
    live = [eq("hs_marketable_status", "true")]  # non-marketing contacts cannot be emailed, and the full opt-out sets are huge
    jobs = [lambda c=c: company(c) for c in rules["companies"] + marked]
    jobs += [lambda d=d: (search([eq("hs_email_domain", d)]), "Domain: " + d) for d in rules["domains"]]
    jobs += [lambda r=r: (search([eq(r["property"], r["value"])] + live), r["label"]) for r in rules["contact_rules"] + rules.get("audit_only_rules", [])]
    jobs += [lambda l=l: (read(members(l)), f"Hold list {l}") for l in rules["hold_lists"]]
    jobs += [lambda: (read({x["id"] for x in rules["asked_in_writing"]}), "Asked in writing"),
             lambda: (attio_named(rules), "Owner's own exclusions (Attio tags)")]
    api("/crm/v3/lists/" + rules["audience_list"])  # loads the token once before the threads start
    with ThreadPoolExecutor(4) as ex:
        for res in ex.map(lambda j: j(), jobs):  # any ReadError propagates: no partial answer
            add(*res)
    return out


def attio_named(rules):
    """HubSpot contacts carrying an Attio tag for people Owner keeps out of YourProduct marketing. Read live."""
    tok = subprocess.run([str(SECRET), "attio-api-key"], capture_output=True, text=True, timeout=30).stdout.strip()
    if not tok:
        raise ReadError("Attio key unavailable")

    def people(tag):
        off, out = 0, set()
        while True:
            req = urllib.request.Request("https://api.attio.com/v2/objects/people/records/query",
                                         data=json.dumps({"filter": {"tag_1": tag}, "limit": 500, "offset": off}).encode(),
                                         headers={"Authorization": "Bearer " + tok, "Content-Type": "application/json"})
            try:
                rows = json.load(urllib.request.urlopen(req, timeout=30))["data"]
            except (urllib.error.URLError, TimeoutError, OSError) as e:
                raise ReadError(f"Attio tag {tag}: {e}")
            out |= {e["email_address"].lower() for r in rows for e in r["values"].get("email_addresses", [])}
            if len(rows) < 500:
                return out
            off += 500

    with ThreadPoolExecutor(3) as ex:
        emails = sorted(set().union(*ex.map(people, rules["attio_tags"])))
    found = {}
    for k in range(0, len(emails), 100):
        d = api("/crm/v3/objects/contacts/batch/read", {"idProperty": "email", "properties": PROPS, "inputs": [{"id": e} for e in emails[k:k + 100]]})
        found.update({r["id"]: r["properties"] for r in d["results"]})
    return found


def tally(rows):
    t = {}
    for r in rows:
        for w in r["why"]:
            t[w] = t.get(w, 0) + 1
    return dict(sorted(t.items(), key=lambda z: -z[1]))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("audit"); a.add_argument("--email", required=True); a.add_argument("--json")
    b = sub.add_parser("replay"); b.add_argument("--email-name", required=True); b.add_argument("--json")
    args = ap.parse_args()
    try:
        rules = json.loads(RULES.read_text())
        prot = protected(rules)
        if args.cmd == "replay":
            hit = {i: r for i, r in prot.items() if r["props"]["hs_email_last_email_name"] == args.email_name}
            head = f'"{args.email_name}" went to {len(hit)} people it must not go to'
        else:
            e = api(f"/marketing/v3/emails/{args.email}")
            to = (e.get("to") or {}).get("contactIlsLists") or {}
            inc, exc = to.get("include") or [], to.get("exclude") or []
            if not inc:
                raise ReadError("email has no include list, so its audience cannot be checked")
            pool = {i for i, r in prot.items() if sendable(r["props"])}
            inc, exc = set(map(str, inc)), set(map(str, exc))

            def batch(ids):  # ask per person: the audience lists can be very large
                d = api("/crm/v3/lists/records/memberships/batch/read", {"inputs": [{"objectTypeId": "0-1", "recordId": i} for i in ids]})
                rows = {str(r["recordId"]): {str(m["listId"]) for m in r["recordListMemberships"]} for r in d["results"]}
                if d.get("status") != "COMPLETE" or set(rows) != set(ids):
                    raise ReadError("HubSpot did not return list membership for everyone asked about")
                return [i for i, got in rows.items() if got & inc and not got & exc]

            ids = sorted(pool)
            with ThreadPoolExecutor(4) as ex:
                aud = {i for r in ex.map(batch, [ids[k:k + 100] for k in range(0, len(ids), 100)]) for i in r}
            hit = {i: prot[i] for i in aud}
            head = f'{e["name"]} ({e["state"]}): {len(hit)} people would wrongly get it'
        print(head)
        for w, n in tally(hit.values()).items():
            print(f"  {n:>5}  {w}")
        if args.json:
            Path(args.json).write_text(json.dumps({i: {"email": r["props"]["email"], "why": r["why"]} for i, r in hit.items()}, indent=1))
        return 2 if hit else 0
    except (ReadError, KeyError, ValueError, OSError, subprocess.SubprocessError) as ex:
        print(f"COULD NOT CHECK, treat as not safe to send: {ex}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
