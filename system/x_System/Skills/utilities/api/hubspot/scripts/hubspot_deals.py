#!/usr/bin/env python3
"""Read-only HubSpot deals reader: the canonical pipeline source for YourCompany and YourProduct.

If HubSpot is the owner's designated CRM, treat superseded CRM data
as historical only. In that configuration, use HubSpot deals for every
opportunity, renewal and expansion. This script provides an alternative to legacy BI queries and
comms/pipeline-review/reference/active-opportunities.sql for current pipeline reads.

Subcommands (all read-only, JSON or table output):
  pipelines                     list deal pipelines and stages
  open [--pipeline LABEL]       every open deal (stage not closed), with owner and company
  recent --days N               deals that really changed in the last N days: created,
                                moved stage, or had notes logged. Complete (paginated, no
                                cap). Each row carries change_reasons.
  recent --days N --all-modified
                                every deal whose hs_lastmodifieddate is in the window,
                                including bulk-sync touches. Paginated
                                to completion by splitting the window under HubSpot's
                                10,000-result search ceiling.
  search --query TEXT           deals whose name contains TEXT, plus deals on companies
                                whose name or domain matches TEXT

Auth: Keychain harness-secret account hubspot-private-app-token via get-secret.sh
(noninteractive). The token is never printed. This script never writes to HubSpot.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import subprocess
import sys
import urllib.error
import urllib.request

SECRET_HELPER = "__HARNESS_HOME__/x_System/Scripts/get-secret.sh"
BASE = "https://api.hubapi.com"
PORTAL = "YOUR_HUBSPOT_PORTAL_ID"
DEAL_PROPS = [
    "dealname", "pipeline", "dealstage", "amount", "hubspot_owner_id", "createdate",
    "closedate", "hs_lastmodifieddate", "dealtype", "hs_salesforceopportunityid",
    "hs_v2_date_entered_current_stage", "notes_last_updated",
]
# Signals of a real change, as opposed to a bulk-sync touch of hs_lastmodifieddate
# Bulk syncs can update modification timestamps without changing deal stages.
CHANGE_SIGNALS = {
    "createdate": "created",
    "hs_v2_date_entered_current_stage": "stage_changed",
    "notes_last_updated": "notes_updated",
}
SEARCH_CEILING = 10000  # HubSpot CRM search returns at most 10,000 results per query


def _token() -> str:
    try:
        out = subprocess.run([SECRET_HELPER, "hubspot-private-app-token"], capture_output=True,
                             text=True, timeout=20, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        sys.exit("hubspot_deals: secret helper timed out (bounded failure, no retry)")
    tok = out.stdout.strip()
    if out.returncode != 0 or not tok:
        sys.exit(f"hubspot_deals: could not read hubspot-private-app-token (rc={out.returncode})")
    return tok


class HS:
    def __init__(self) -> None:
        self.tok = _token()
        self._owners: dict[str, str] | None = None
        self._pipes: dict | None = None

    def call(self, path: str, body: dict | None = None) -> dict:
        req = urllib.request.Request(
            BASE + path, data=json.dumps(body).encode() if body is not None else None,
            headers={"Authorization": "Bearer " + self.tok, "Content-Type": "application/json"},
            method="POST" if body is not None else "GET")
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            sys.exit(f"hubspot_deals: {path} -> HTTP {e.code} {e.read()[:300]!r}")

    def pipelines(self) -> dict:
        if self._pipes is None:
            self._pipes = {}
            for p in self.call("/crm/v3/pipelines/deals")["results"]:
                stages = {s["id"]: {"label": s["label"],
                                    "closed": str(s.get("metadata", {}).get("isClosed", "false")).lower() == "true"}
                          for s in p["stages"]}
                self._pipes[p["id"]] = {"label": p["label"], "stages": stages}
        return self._pipes

    def owners(self) -> dict[str, str]:
        if self._owners is None:
            self._owners = {}
            after = None
            while True:
                q = "/crm/v3/owners?limit=100&archived=false" + (f"&after={after}" if after else "")
                r = self.call(q)
                for o in r.get("results", []):
                    name = " ".join(x for x in [o.get("firstName"), o.get("lastName")] if x) or o.get("email", "")
                    self._owners[str(o["id"])] = name
                after = r.get("paging", {}).get("next", {}).get("after")
                if not after:
                    break
        return self._owners

    def search(self, filter_groups: list, limit_total: int | None = 2000) -> list[dict]:
        """Paginate one search. limit_total=None reads every page (below the ceiling)."""
        out, after = [], None
        while True:
            body = {"filterGroups": filter_groups, "properties": DEAL_PROPS, "limit": 200,
                    "sorts": [{"propertyName": "hs_lastmodifieddate", "direction": "DESCENDING"}]}
            if after:
                body["after"] = after
            r = self.call("/crm/v3/objects/deals/search", body)
            out.extend(r.get("results", []))
            self.last_total = r.get("total", len(out))
            after = r.get("paging", {}).get("next", {}).get("after")
            if not after or (limit_total is not None and len(out) >= limit_total):
                return out

    def count(self, filter_groups: list) -> int:
        r = self.call("/crm/v3/objects/deals/search",
                      {"filterGroups": filter_groups, "properties": ["dealname"], "limit": 1})
        return int(r.get("total", 0))

    def modified_between(self, start_ms: int, end_ms: int) -> list[dict]:
        """Every deal with hs_lastmodifieddate in [start, end), splitting the window
        until each slice is under the 10,000-result search ceiling."""
        g = [{"filters": [
            {"propertyName": "hs_lastmodifieddate", "operator": "GTE", "value": str(start_ms)},
            {"propertyName": "hs_lastmodifieddate", "operator": "LT", "value": str(end_ms)}]}]
        n = self.count(g)
        if n == 0:
            return []
        if n >= SEARCH_CEILING - 200:
            if end_ms - start_ms <= 1000:
                sys.exit(f"hubspot_deals: {n} deals modified inside one second; cannot paginate completely")
            mid = (start_ms + end_ms) // 2
            return self.modified_between(start_ms, mid) + self.modified_between(mid, end_ms)
        # A deal edited while we page moves to a later hs_lastmodifieddate and can
        # drop out of this slice; recent() re-reads everything modified since the
        # read started, so such a deal is still captured once.
        return self.search(g, None)

    def companies_for(self, deal_ids: list[str]) -> dict[str, str]:
        res: dict[str, str] = {}
        for i in range(0, len(deal_ids), 100):
            chunk = deal_ids[i:i + 100]
            r = self.call("/crm/v4/associations/deals/companies/batch/read",
                          {"inputs": [{"id": d} for d in chunk]})
            pairs = {}
            for row in r.get("results", []):
                tos = row.get("to", [])
                if tos:
                    pairs[str(row["from"]["id"])] = str(tos[0]["toObjectId"])
            if pairs:
                cr = self.call("/crm/v3/objects/companies/batch/read",
                               {"inputs": [{"id": c} for c in set(pairs.values())],
                                "properties": ["name", "domain"]})
                names = {c["id"]: (c["properties"].get("name") or c["properties"].get("domain") or "")
                         for c in cr.get("results", [])}
                for d, c in pairs.items():
                    res[d] = names.get(c, "")
        return res

    def shape(self, deals: list[dict], with_company: bool = True) -> list[dict]:
        pipes, owners = self.pipelines(), self.owners()
        comp = self.companies_for([d["id"] for d in deals]) if (with_company and deals) else {}
        rows = []
        for d in deals:
            p = d["properties"]
            pipe = pipes.get(p.get("pipeline") or "", {"label": p.get("pipeline"), "stages": {}})
            stage = pipe["stages"].get(p.get("dealstage") or "", {"label": p.get("dealstage"), "closed": None})
            rows.append({
                "id": d["id"], "name": p.get("dealname"), "company": comp.get(d["id"], ""),
                "pipeline": pipe["label"], "stage": stage["label"], "closed": stage["closed"],
                "amount": p.get("amount"), "owner": owners.get(str(p.get("hubspot_owner_id") or ""), ""),
                "created": (p.get("createdate") or "")[:10], "close_date": (p.get("closedate") or "")[:10],
                "modified": (p.get("hs_lastmodifieddate") or "")[:10],
                "legacy_salesforce_id": p.get("hs_salesforceopportunityid") or "",
                "url": f"https://app.hubspot.com/contacts/{PORTAL}/record/0-3/{d['id']}",
            })
        return rows


def _print(rows: list[dict], fmt: str) -> None:
    if fmt == "json":
        print(json.dumps(rows, indent=1))
        return
    for r in rows:
        amt = r["amount"] or "-"
        print(f"{r['pipeline'][:22]:22} | {r['stage'][:20]:20} | {str(amt)[:10]:>10} | {r['owner'][:18]:18} | "
              f"{r['company'][:28]:28} | {r['name'][:60] if r['name'] else ''} | {r['url']}")
    print(f"-- {len(rows)} deals")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--format", choices=["table", "json"], default="table")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("pipelines")
    o = sub.add_parser("open")
    o.add_argument("--pipeline", help="substring of pipeline label, e.g. Sales, Renewals, YourProduct")
    o.add_argument("--exclude-test", action="store_true", default=True)
    rc = sub.add_parser("recent")
    rc.add_argument("--days", type=int, default=1)
    rc.add_argument("--all-modified", action="store_true",
                    help="every hs_lastmodifieddate touch, including bulk syncs (complete, can be thousands)")
    s = sub.add_parser("search")
    s.add_argument("--query", required=True)
    a = ap.parse_args()
    hs = HS()

    if a.cmd == "pipelines":
        pipes = hs.pipelines()
        if a.format == "json":
            print(json.dumps(pipes, indent=1))
        else:
            for pid, p in pipes.items():
                print(f"{p['label']} ({pid}): " + ", ".join(
                    s["label"] + (" [closed]" if s["closed"] else "") for s in p["stages"].values()))
        return

    if a.cmd == "open":
        pipes = hs.pipelines()
        groups = []
        for pid, p in pipes.items():
            if a.pipeline and a.pipeline.lower() not in p["label"].lower():
                continue
            if "test" in p["label"].lower():
                continue
            open_stages = [sid for sid, s in p["stages"].items() if not s["closed"]]
            if open_stages:
                groups.append({"filters": [{"propertyName": "pipeline", "operator": "EQ", "value": pid},
                                           {"propertyName": "dealstage", "operator": "IN", "values": open_stages}]})
        deals = []
        for g in groups:  # one group per call keeps each search under HubSpot's filter limits
            deals.extend(hs.search([g], None))
        _print(hs.shape(deals), a.format)
        return

    if a.cmd == "recent":
        now_ms = int(dt.datetime.now(dt.timezone.utc).timestamp() * 1000)
        since = now_ms - a.days * 86400 * 1000
        if a.all_modified:
            deals = list({d["id"]: d for d in hs.modified_between(since, now_ms)}.values())
            # Catch-up pass: anything modified after the read began (including deals
            # that moved between slices mid-read) plus anything created in the window.
            seen = {d["id"] for d in deals}
            for g in ([{"filters": [{"propertyName": "hs_lastmodifieddate", "operator": "GTE", "value": str(now_ms)}]}],
                      [{"filters": [{"propertyName": "createdate", "operator": "GTE", "value": str(since)}]}]):
                for d in hs.search(g, None):
                    if d["id"] not in seen:
                        seen.add(d["id"])
                        deals.append(d)
            mode = "all-modified"
        else:
            groups = [{"filters": [{"propertyName": prop, "operator": "GTE", "value": str(since)}]}
                      for prop in CHANGE_SIGNALS]
            expected = hs.count(groups)
            if expected >= SEARCH_CEILING:
                sys.exit(f"hubspot_deals: {expected} changed deals exceeds the search ceiling; narrow --days")
            deals = hs.search(groups, None)
            if len(deals) < expected:
                sys.exit(f"hubspot_deals: recent returned {len(deals)} of {expected}; coverage incomplete")
            mode = "changes"
        rows = hs.shape(deals)
        by_id = {d["id"]: d["properties"] for d in deals}
        tally: dict[str, int] = {}
        for row in rows:
            props = by_id.get(row["id"], {})
            reasons = []
            for prop, label in CHANGE_SIGNALS.items():
                raw = props.get(prop)
                try:
                    if raw and dt.datetime.fromisoformat(raw.replace("Z", "+00:00")).timestamp() * 1000 >= since:
                        reasons.append(label)
                except ValueError:
                    pass
            row["change_reasons"] = reasons or ["modified_only"]
            row["stage_entered"] = (props.get("hs_v2_date_entered_current_stage") or "")[:19]
            for r in row["change_reasons"]:
                tally[r] = tally.get(r, 0) + 1
        _print(rows, a.format)
        # Coverage line for callers (stderr so JSON stdout stays a plain list).
        print(f"hubspot_deals recent: mode={mode} days={a.days} deals={len(rows)} coverage=complete "
              f"reasons={json.dumps(tally, sort_keys=True)}", file=sys.stderr)
        return

    if a.cmd == "search":
        q = a.query.strip()
        deals = hs.search([{"filters": [{"propertyName": "dealname", "operator": "CONTAINS_TOKEN", "value": f"*{q}*"}]}], 500)
        seen = {d["id"] for d in deals}
        cr = hs.call("/crm/v3/objects/companies/search", {
            "filterGroups": [{"filters": [{"propertyName": "name", "operator": "CONTAINS_TOKEN", "value": f"*{q}*"}]},
                             {"filters": [{"propertyName": "domain", "operator": "CONTAINS_TOKEN", "value": f"*{q}*"}]}],
            "properties": ["name", "domain"], "limit": 50})
        cids = [c["id"] for c in cr.get("results", [])]
        if cids:
            ar = hs.call("/crm/v4/associations/companies/deals/batch/read", {"inputs": [{"id": c} for c in cids]})
            extra = [str(t["toObjectId"]) for row in ar.get("results", []) for t in row.get("to", [])]
            extra = [e for e in extra if e not in seen]
            for i in range(0, len(extra), 100):
                br = hs.call("/crm/v3/objects/deals/batch/read",
                             {"inputs": [{"id": e} for e in extra[i:i + 100]], "properties": DEAL_PROPS})
                deals.extend(br.get("results", []))
        _print(hs.shape(deals), a.format)


if __name__ == "__main__":
    main()
