#!/usr/bin/env python3
"""Create one code-approved Google Ads plan, paused, exactly once, then read it back.

The only agent path that writes to Google Ads (rule gads-build-paused-by-code,
requiring a code-approved manifest of paused Google Ads
campaigns). Shaped like meta-ads/scripts/meta_apply.py.

What it does: reads a Google Ads Editor plan file (CSV), turns it into one atomic
googleAds mutate request (budgets, campaigns, location and language, negatives,
ad groups, keywords, responsive search ads) and sends it once.

It refuses the whole run before anything changes unless ALL of these hold:
  * --approval-code NN is a code Owner typed, redeemed in the approval ledger in
    the last 7 days, and its manifest sha256 is listed in
    x_System/Assistant/state/gads-build-policy.json for this customer;
  * every campaign in the plan is named in that manifest, with its daily budget
    ("US$N a day"), ad group count, keyword count and bid range on the same line,
    and the plan's numbers equal the manifest's;
  * every operation is a create (no update, no remove), every campaign is created
    PAUSED, every budget equals its listed daily amount, Google Search only
    (no search partners, no Display), manual CPC, every bid inside the listed range;
  * no campaign with the same name already exists in the account;
  * the code has not been used before (receipt in state/gads-apply-receipts).
    A retry is allowed only after an atomic failure that created nothing,
    confirmed by a fresh read of the account.

It never switches anything on, never edits or raises an existing budget and never
touches an existing campaign. Switching on stays with Owner.

Usage:
  gads_apply.py --plan FILE --customer 5550100100 --approval-code NN --check
      validate everything, then ask Google to validate the request (validateOnly)
  gads_apply.py --plan FILE --customer 5550100100 --approval-code NN --apply
  gads_apply.py --plan FILE --customer 5550100100 --readback
"""
import argparse
import csv
import datetime as dt
import hashlib
import json
import re
import sys
import urllib.error
import urllib.request
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
VAULT = HERE.parents[4]
sys.path.insert(0, str(HERE))
POLICY = VAULT / "x_System/Assistant/state/gads-build-policy.json"
RECEIPTS = VAULT / "x_System/Assistant/state/gads-apply-receipts"
APPROVALS = VAULT / "x_System/Assistant/scripts"
CODE_MAX_AGE_DAYS = 7
US = "geoTargetConstants/2840"
ENGLISH = "languageConstants/1000"


class Refused(SystemExit):
    pass


# ---------------------------------------------------------------- plan parsing

def _usd_micros(text):
    return int(round(float(text) * 1_000_000))


def parse_plan(path):
    """Google Ads Editor CSV -> {campaign name: {...}} in file order."""
    plan = {}
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    for r in rows:
        name = r["Campaign"].strip()
        if not name:
            continue
        c = plan.setdefault(name, {"name": name, "budget": None, "status": None, "negatives": [],
                                    "ad_groups": {}, "suffix": "", "networks": "", "bidding": "",
                                    "languages": "", "location": "", "type": ""})
        crit = r["Criterion Type"].strip()
        ag = r["Ad Group"].strip()
        if r["Budget"].strip():
            c.update(budget=_usd_micros(r["Budget"]), status=r["Campaign Status"].strip(),
                     suffix=r["Final URL suffix"].strip(), networks=r["Networks"].strip(),
                     bidding=r["Bid Strategy Type"].strip(), languages=r["Languages"].strip(),
                     location=r["Location"].strip(), type=r["Campaign Type"].strip(),
                     budget_type=r["Budget type"].strip())
        elif crit == "Campaign Negative Phrase":
            c["negatives"].append(r["Keyword"].strip())
        elif ag:
            g = c["ad_groups"].setdefault(ag, {"name": ag, "bid": None, "status": None,
                                               "keywords": [], "negatives": [], "ads": []})
            if r["Ad type"].strip():
                g["ads"].append({
                    "final_url": r["Final URL"].strip(),
                    "headlines": [r[f"Headline {i}"].strip() for i in range(1, 16) if r[f"Headline {i}"].strip()],
                    "descriptions": [r[f"Description {i}"].strip() for i in range(1, 5) if r[f"Description {i}"].strip()],
                    "path1": r["Path 1"].strip(), "path2": r["Path 2"].strip(),
                    "status": r["Status"].strip() or "Enabled"})
            elif crit in ("Exact", "Phrase", "Broad"):
                # Google refuses ";" in keyword text (KEYWORD_HAS_INVALID_CHARS) and matches
                # punctuation as a space, so "foo;bar" is sent as "foo bar". Same search, same count.
                g["keywords"].append({"text": re.sub(r"\s*;\s*", " ", r["Keyword"].strip()), "match": crit.upper(),
                                      "final_url": r["Final URL"].strip(),
                                      "status": r["Status"].strip() or "Enabled"})
            elif crit == "Negative Phrase":
                g["negatives"].append(r["Keyword"].strip())
            elif r["Max CPC"].strip():
                g.update(bid=_usd_micros(r["Max CPC"]), status=r["Ad Group Status"].strip())
            else:
                raise Refused(f"plan row not understood: campaign {name!r} ad group {ag!r} type {crit!r}")
        else:
            raise Refused(f"plan row not understood: campaign {name!r} type {crit!r}")
    return plan


def plan_counts(c):
    groups = c["ad_groups"].values()
    bids = [g["bid"] for g in groups]
    return {"ad_groups": len(c["ad_groups"]), "keywords": sum(len(g["keywords"]) for g in groups),
            "min_bid": min(bids), "max_bid": max(bids)}


# ---------------------------------------------------------------- approval

def approved_manifest(code, now=None, ledger=None):
    """Manifest text and sha for a code Owner typed and the listener redeemed."""
    if not re.fullmatch(r"\d{2}", code or ""):
        raise Refused("refused: --approval-code must be a two-digit code Owner typed")
    if ledger is None:
        sys.path.insert(0, str(APPROVALS))
        import approval_code  # read only; never issues or redeems here
        ledger = approval_code.load_state()["approvals"]
    now = now or dt.datetime.now(dt.timezone.utc)
    hits = []
    for item in ledger:
        if item.get("code") != code or item.get("status") != "redeemed":
            continue
        try:
            at = dt.datetime.fromisoformat(item["redeemed_at"].replace("Z", "+00:00"))
        except (KeyError, ValueError, AttributeError):
            continue
        if now - at <= dt.timedelta(days=CODE_MAX_AGE_DAYS):
            hits.append(item)
    if len(hits) != 1:
        raise Refused(f"refused: code {code} is not exactly one code redeemed in the last {CODE_MAX_AGE_DAYS} days")
    text = hits[0]["manifest"]
    return text, hashlib.sha256(text.encode()).hexdigest(), hits[0].get("sha256")


def policy_entry(code, manifest_sha, customer, policy=None):
    if policy is None:
        policy = json.loads(POLICY.read_text())
    for p in policy.get("approvals", []):
        if p.get("code") == code and p.get("manifest_sha256") == manifest_sha and p.get("customer_id") == customer:
            return p
    raise Refused("refused: this code's list is not a recorded Google Ads build approval "
                  "(gads-build-policy.json). A new list needs a new code from Owner.")


def _money(text):
    return int(round(float(text.replace(",", "")) * 1_000_000))


def manifest_problems(plan, manifest, customer):
    problems = []
    dashed = f"{customer[:3]}-{customer[3:6]}-{customer[6:]}"
    if "google ads" not in manifest.lower() or (customer not in manifest and dashed not in manifest):
        problems.append("manifest does not name Google Ads and this customer id")
    lines = manifest.splitlines()
    for name, c in plan.items():
        line = next((l for l in lines if f'"{name}"' in l), None)
        if line is None:
            problems.append(f"campaign {name!r} is not named on the approved list")
            continue
        n = plan_counts(c)
        budget = re.search(r"US\$(\d+(?:\.\d+)?) a day", line)
        if not budget or _money(budget.group(1)) != c["budget"]:
            problems.append(f"{name}: plan budget US${c['budget'] / 1e6:.2f} a day is not the listed daily budget")
        groups = re.search(r"(\d+) ad groups", line)
        if not groups or int(groups.group(1)) != n["ad_groups"]:
            problems.append(f"{name}: plan has {n['ad_groups']} ad groups, list says {groups.group(1) if groups else 'none'}")
        kws = re.search(r"(\d+) (?:[a-z-]+ )?keywords", line)
        if not kws or int(kws.group(1)) != n["keywords"]:
            problems.append(f"{name}: plan has {n['keywords']} keywords, list says {kws.group(1) if kws else 'none'}")
        rng = re.search(r"US\$(\d+(?:\.\d+)?) to US\$(\d+(?:\.\d+)?)", line)
        if not rng:
            problems.append(f"{name}: no bid range on the list")
        elif n["min_bid"] < _money(rng.group(1)) or n["max_bid"] > _money(rng.group(2)):
            problems.append(f"{name}: plan bids fall outside the listed range")
        if c["status"] != "Paused":
            problems.append(f"{name}: plan campaign status is {c['status']!r}, only Paused may be built")
        if c["networks"] != "Google search" or c["type"] != "Search" or c["bidding"] != "Manual CPC":
            problems.append(f"{name}: plan must be Search, Google search only, Manual CPC")
        if c.get("budget_type") != "Daily":
            problems.append(f"{name}: plan budget must be Daily")
        if c["location"] != "United States" or c["languages"] != "en":
            problems.append(f"{name}: plan must target United States, English")
    return problems


# ---------------------------------------------------------------- operations

def build_operations(plan, customer):
    ops, n = [], [0]

    def tmp(kind):
        n[0] += 1
        return f"customers/{customer}/{kind}/-{n[0]}"

    status = lambda s: "PAUSED" if s.lower() == "paused" else "ENABLED"
    for name, c in plan.items():
        b, camp = tmp("campaignBudgets"), tmp("campaigns")
        ops.append({"campaignBudgetOperation": {"create": {
            "resourceName": b, "name": f"{name} budget", "amountMicros": str(c["budget"]),
            "deliveryMethod": "STANDARD", "explicitlyShared": False}}})
        create = {"resourceName": camp, "name": name, "status": "PAUSED",
                  "advertisingChannelType": "SEARCH", "campaignBudget": b,
                  "manualCpc": {"enhancedCpcEnabled": False},
                  "networkSettings": {"targetGoogleSearch": True, "targetSearchNetwork": False,
                                      "targetContentNetwork": False, "targetPartnerSearchNetwork": False},
                  "containsEuPoliticalAdvertising": "DOES_NOT_CONTAIN_EU_POLITICAL_ADVERTISING"}
        if c["suffix"]:
            create["finalUrlSuffix"] = c["suffix"]
        ops.append({"campaignOperation": {"create": create}})
        ops.append({"campaignCriterionOperation": {"create": {"campaign": camp, "location": {"geoTargetConstant": US}}}})
        ops.append({"campaignCriterionOperation": {"create": {"campaign": camp, "language": {"languageConstant": ENGLISH}}}})
        for kw in c["negatives"]:
            ops.append({"campaignCriterionOperation": {"create": {
                "campaign": camp, "negative": True, "keyword": {"text": kw, "matchType": "PHRASE"}}}})
        for g in c["ad_groups"].values():
            agr = tmp("adGroups")
            ops.append({"adGroupOperation": {"create": {
                "resourceName": agr, "name": g["name"], "campaign": camp, "status": status(g["status"] or "Enabled"),
                "type": "SEARCH_STANDARD", "cpcBidMicros": str(g["bid"])}}})
            for kw in g["keywords"]:
                crit = {"adGroup": agr, "status": status(kw["status"]),
                        "keyword": {"text": kw["text"], "matchType": kw["match"]}}
                if kw["final_url"]:
                    crit["finalUrls"] = [kw["final_url"]]
                ops.append({"adGroupCriterionOperation": {"create": crit}})
            for kw in g["negatives"]:
                ops.append({"adGroupCriterionOperation": {"create": {
                    "adGroup": agr, "negative": True, "keyword": {"text": kw, "matchType": "PHRASE"}}}})
            for ad in g["ads"]:
                rsa = {"headlines": [{"text": h} for h in ad["headlines"]],
                       "descriptions": [{"text": d} for d in ad["descriptions"]]}
                if ad["path1"]:
                    rsa["path1"] = ad["path1"]
                if ad["path2"]:
                    rsa["path2"] = ad["path2"]
                ops.append({"adGroupAdOperation": {"create": {
                    "adGroup": agr, "status": status(ad["status"]),
                    "ad": {"finalUrls": [ad["final_url"]], "responsiveSearchAd": rsa}}}})
    return ops


ALLOWED_OPS = {"campaignBudgetOperation", "campaignOperation", "campaignCriterionOperation",
               "adGroupOperation", "adGroupCriterionOperation", "adGroupAdOperation"}


def guard_operations(ops, customer, listed_budgets, bid_ceiling):
    """Independent last check over the exact request bytes. Empty list = allowed."""
    problems = []
    prefix = f"customers/{customer}/"
    budgets_seen = []
    for i, op in enumerate(ops):
        if len(op) != 1:
            problems.append(f"op {i}: more than one operation in one entry")
            continue
        (kind, body), = op.items()
        if kind not in ALLOWED_OPS:
            problems.append(f"op {i}: {kind} is not allowed")
            continue
        if set(body) != {"create"}:
            problems.append(f"op {i}: only create is allowed (found {sorted(body)})")
            continue
        obj = body["create"]
        for key in ("resourceName", "campaign", "adGroup", "campaignBudget"):
            val = obj.get(key)
            if val and not re.fullmatch(re.escape(prefix) + r"[A-Za-z]+/-\d+", val):
                problems.append(f"op {i}: {key} {val} is not a new object in this account")
        if kind == "campaignBudgetOperation":
            budgets_seen.append(int(obj.get("amountMicros", -1)))
            if obj.get("explicitlyShared") is not False or obj.get("deliveryMethod") != "STANDARD":
                problems.append(f"op {i}: budget must be a standard, unshared daily budget")
            if set(obj) - {"resourceName", "name", "amountMicros", "deliveryMethod", "explicitlyShared"}:
                problems.append(f"op {i}: budget carries fields outside the list")
        if kind == "campaignOperation":
            if obj.get("status") != "PAUSED":
                problems.append(f"op {i}: campaign status {obj.get('status')!r}; only PAUSED may be created")
            ns = obj.get("networkSettings", {})
            if ns != {"targetGoogleSearch": True, "targetSearchNetwork": False,
                      "targetContentNetwork": False, "targetPartnerSearchNetwork": False}:
                problems.append(f"op {i}: networks must be Google Search only")
            if obj.get("advertisingChannelType") != "SEARCH" or "manualCpc" not in obj:
                problems.append(f"op {i}: campaign must be Search with manual CPC")
            if any(k in obj for k in ("startDate", "endDate", "targetSpend", "maximizeConversions",
                                      "maximizeConversionValue", "targetCpa", "targetRoas")):
                problems.append(f"op {i}: campaign carries a bidding or schedule field outside the list")
        if kind == "adGroupOperation":
            bid = int(obj.get("cpcBidMicros", 10**12))
            if bid > bid_ceiling or bid <= 0:
                problems.append(f"op {i}: ad group bid US${bid / 1e6:.2f} is outside the listed range")
            if obj.get("status") not in ("ENABLED", "PAUSED"):
                problems.append(f"op {i}: ad group status {obj.get('status')!r}")
        if kind in ("campaignCriterionOperation", "adGroupCriterionOperation") and "cpcBidMicros" in obj:
            problems.append(f"op {i}: keyword-level bids are outside the list")
    if sorted(budgets_seen) != sorted(listed_budgets):
        problems.append(f"budgets {[b / 1e6 for b in budgets_seen]} differ from the listed "
                        f"{[b / 1e6 for b in listed_budgets]}")
    return problems


# ---------------------------------------------------------------- receipts

def receipt_path(code, manifest_sha, root=None):
    return (root or RECEIPTS) / f"code-{code}-{manifest_sha[:16]}.json"


def claim(code, manifest_sha, root=None, names_live=None):
    """One code, one build. A retry only after an atomic failure that created nothing."""
    p = receipt_path(code, manifest_sha, root)
    if p.exists():
        prior = json.loads(p.read_text())
        if prior.get("status") == "failed_nothing_created" and names_live == []:
            pass
        else:
            raise Refused(f"refused: code {code} was already used for this list ({prior.get('status')} at "
                          f"{prior.get('at')}). A second build needs a new code from Owner.")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"status": "claimed", "at": dt.datetime.now(dt.timezone.utc).isoformat()}, indent=2))
    return p


def finish(p, status, **extra):
    p.write_text(json.dumps(dict(status=status, at=dt.datetime.now(dt.timezone.utc).isoformat(), **extra), indent=2))


# ---------------------------------------------------------------- API

def _mutate(customer, ops, validate_only):
    import gads
    body = {"mutateOperations": ops, "partialFailure": False, "validateOnly": bool(validate_only)}
    url = f"{gads.API}/customers/{customer}/googleAds:mutate"
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={
        "Authorization": "Bearer " + gads._token(), "Content-Type": "application/json"})
    try:
        return json.load(urllib.request.urlopen(req, timeout=180))
    except urllib.error.HTTPError as e:
        text = e.read().decode(errors="replace")
        msgs = []
        try:
            for d in json.loads(text)["error"].get("details", []):
                for err in d.get("errors", []):
                    loc = ".".join(str(x.get("fieldName", "")) + (f"[{x['index']}]" if "index" in x else "")
                                   for x in err.get("location", {}).get("fieldPathElements", []))
                    msgs.append(f"{err.get('errorCode')}: {err.get('message')} at {loc}")
        except Exception:
            msgs.append(text[:1500])
        raise RuntimeError(f"HTTP {e.code}: " + "; ".join(msgs[:25]))


def existing_names(customer, names):
    import gads
    rows = gads.search(customer, "SELECT campaign.name, campaign.status FROM campaign WHERE campaign.status != 'REMOVED'")
    have = {r["campaign"]["name"] for r in rows}
    return sorted(n for n in names if n in have)


def readback(customer, plan):
    """Read every listed object back from Google Ads and compare it with the plan."""
    import gads
    names = list(plan)
    quoted = ", ".join("'" + n.replace("'", "\\'") + "'" for n in names)
    camps = gads.search(customer, f"""SELECT campaign.id, campaign.name, campaign.status, campaign.serving_status,
        campaign.advertising_channel_type, campaign.bidding_strategy_type, campaign.final_url_suffix,
        campaign.network_settings.target_google_search, campaign.network_settings.target_search_network,
        campaign.network_settings.target_content_network, campaign_budget.amount_micros
        FROM campaign WHERE campaign.name IN ({quoted}) AND campaign.status != 'REMOVED'""")
    groups = gads.search(customer, f"""SELECT campaign.name, ad_group.id, ad_group.name, ad_group.status,
        ad_group.cpc_bid_micros FROM ad_group WHERE campaign.name IN ({quoted}) AND ad_group.status != 'REMOVED'""")
    crits = gads.search(customer, f"""SELECT campaign.name, ad_group.name, ad_group_criterion.keyword.text,
        ad_group_criterion.keyword.match_type, ad_group_criterion.negative, ad_group_criterion.status,
        ad_group_criterion.final_urls FROM ad_group_criterion WHERE campaign.name IN ({quoted})
        AND ad_group_criterion.type = 'KEYWORD' AND ad_group_criterion.status != 'REMOVED'""")
    ccrits = gads.search(customer, f"""SELECT campaign.name, campaign_criterion.type, campaign_criterion.negative,
        campaign_criterion.keyword.text, campaign_criterion.location.geo_target_constant,
        campaign_criterion.language.language_constant FROM campaign_criterion WHERE campaign.name IN ({quoted})""")
    ads = gads.search(customer, f"""SELECT campaign.name, ad_group.name, ad_group_ad.status, ad_group_ad.ad.final_urls,
        ad_group_ad.policy_summary.approval_status, ad_group_ad.policy_summary.review_status
        FROM ad_group_ad WHERE campaign.name IN ({quoted}) AND ad_group_ad.status != 'REMOVED'""")

    out = {"campaigns": [], "ad_groups": [], "mismatches": []}
    mm = out["mismatches"]
    by_c = {r["campaign"]["name"]: r for r in camps}
    for name, c in plan.items():
        r = by_c.get(name)
        if not r:
            mm.append(f"{name}: not found in the account")
            continue
        cc = r["campaign"]
        ns = cc.get("networkSettings", {})
        budget = int(r["campaignBudget"]["amountMicros"])
        row = {"name": name, "id": cc["id"], "status": cc["status"], "serving": cc.get("servingStatus"),
               "budget_usd": budget / 1e6, "bidding": cc.get("biddingStrategyType"),
               "google_search": ns.get("targetGoogleSearch"), "search_partners": ns.get("targetSearchNetwork"),
               "display": ns.get("targetContentNetwork")}
        out["campaigns"].append(row)
        if cc["status"] != "PAUSED":
            mm.append(f"{name}: status {cc['status']}, expected PAUSED")
        if budget != c["budget"]:
            mm.append(f"{name}: budget {budget / 1e6}, expected {c['budget'] / 1e6}")
        if ns.get("targetSearchNetwork") or ns.get("targetContentNetwork") or not ns.get("targetGoogleSearch"):
            mm.append(f"{name}: networks are not Google Search only")
        cc_rows = [x for x in ccrits if x["campaign"]["name"] == name]
        negs = sorted(x["campaignCriterion"]["keyword"]["text"] for x in cc_rows
                      if x["campaignCriterion"].get("negative") and x["campaignCriterion"].get("type") == "KEYWORD")
        if negs != sorted(c["negatives"]):
            mm.append(f"{name}: {len(negs)} campaign negatives, expected {len(c['negatives'])}")
        if not any(x["campaignCriterion"].get("location", {}).get("geoTargetConstant") == US for x in cc_rows):
            mm.append(f"{name}: United States location missing")
        if not any(x["campaignCriterion"].get("language", {}).get("languageConstant") == ENGLISH for x in cc_rows):
            mm.append(f"{name}: English language missing")
        live_groups = {g["adGroup"]["name"]: g for g in groups if g["campaign"]["name"] == name}
        for gname, g in c["ad_groups"].items():
            lg = live_groups.get(gname)
            if not lg:
                mm.append(f"{name} / {gname}: ad group missing")
                continue
            kw = [x for x in crits if x["campaign"]["name"] == name and x["adGroup"]["name"] == gname]
            pos = sorted((x["adGroupCriterion"]["keyword"]["text"], x["adGroupCriterion"]["keyword"]["matchType"])
                         for x in kw if not x["adGroupCriterion"].get("negative"))
            neg = sorted(x["adGroupCriterion"]["keyword"]["text"] for x in kw if x["adGroupCriterion"].get("negative"))
            ad_rows = [a for a in ads if a["campaign"]["name"] == name and a["adGroup"]["name"] == gname]
            bid = int(lg["adGroup"].get("cpcBidMicros", 0))
            out["ad_groups"].append({"campaign": name, "ad_group": gname, "id": lg["adGroup"]["id"],
                                     "status": lg["adGroup"]["status"], "max_cpc_usd": bid / 1e6,
                                     "keywords": len(pos), "negatives": len(neg), "ads": len(ad_rows),
                                     "final_url": (ad_rows[0]["adGroupAd"]["ad"].get("finalUrls") or [""])[0] if ad_rows else "",
                                     "ad_review": ad_rows[0]["adGroupAd"].get("policySummary", {}).get("reviewStatus") if ad_rows else None})
            want_pos = sorted((k["text"], k["match"]) for k in g["keywords"])
            if pos != want_pos:
                mm.append(f"{name} / {gname}: keywords differ ({len(pos)} live, {len(want_pos)} planned)")
            if neg != sorted(g["negatives"]):
                mm.append(f"{name} / {gname}: negatives differ")
            if bid != g["bid"]:
                mm.append(f"{name} / {gname}: bid {bid / 1e6}, expected {g['bid'] / 1e6}")
            want_status = "PAUSED" if (g["status"] or "").lower() == "paused" else "ENABLED"
            if lg["adGroup"]["status"] != want_status:
                mm.append(f"{name} / {gname}: status {lg['adGroup']['status']}, expected {want_status}")
            if len(ad_rows) != len(g["ads"]):
                mm.append(f"{name} / {gname}: {len(ad_rows)} ads, expected {len(g['ads'])}")
        extra = set(live_groups) - set(c["ad_groups"])
        if extra:
            mm.append(f"{name}: unexpected ad groups {sorted(extra)}")
    return out


# ---------------------------------------------------------------- main

def preflight(plan_path, customer, code, ledger=None, policy=None):
    plan = parse_plan(plan_path)
    manifest, msha, ledger_sha = approved_manifest(code, ledger=ledger)
    if ledger_sha and ledger_sha != msha:
        raise Refused("refused: the approval ledger's manifest hash does not match its text")
    policy_entry(code, msha, customer, policy)
    problems = manifest_problems(plan, manifest, customer)
    ops = build_operations(plan, customer)
    listed = [c["budget"] for c in plan.values()]
    ceiling = max(plan_counts(c)["max_bid"] for c in plan.values())
    problems += guard_operations(ops, customer, listed, ceiling)
    if problems:
        raise Refused("refused, nothing changed:\n- " + "\n- ".join(problems))
    return plan, ops, msha


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--plan", required=True)
    ap.add_argument("--customer", required=True)
    ap.add_argument("--approval-code")
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--apply", action="store_true")
    mode.add_argument("--readback", action="store_true")
    ap.add_argument("--out", help="write the readback JSON here")
    a = ap.parse_args(argv)
    customer = a.customer.replace("-", "")

    if a.readback:
        rb = readback(customer, parse_plan(a.plan))
        text = json.dumps(rb, indent=2)
        if a.out:
            Path(a.out).write_text(text)
        print(text)
        return 1 if rb["mismatches"] else 0

    plan, ops, msha = preflight(a.plan, customer, a.approval_code)
    live = existing_names(customer, list(plan))
    summary = {n: plan_counts(c) for n, c in plan.items()}
    print(json.dumps({"operations": len(ops), "plan": summary, "already_in_account": live}, indent=2))
    if live:
        raise Refused(f"refused, nothing changed: campaigns already exist: {live}")
    if a.check:
        _mutate(customer, ops, validate_only=True)
        print("check passed: every guard holds and Google validated the request (nothing created)")
        return 0
    rec = claim(a.approval_code, msha, names_live=live)
    try:
        res = _mutate(customer, ops, validate_only=False)
    except RuntimeError as e:
        after = existing_names(customer, list(plan))
        finish(rec, "failed_nothing_created" if not after else "failed_partial", error=str(e)[:2000], live=after)
        raise
    finish(rec, "done", results=len(res.get("mutateOperationResponses", [])))
    rb = readback(customer, plan)
    print(json.dumps(rb, indent=2))
    return 1 if rb["mismatches"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
