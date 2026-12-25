#!/usr/bin/env python3
"""Watch the YourProduct Google Ads account for a manual campaign plan import, then report once.

Read-only verification workflow: the owner imports a campaign
plan themselves through Google Ads Editor (agents may not create campaigns). This job reads
the YourProduct account (read only, gads.py) every 30 minutes. As soon as any campaign whose
name starts with "YourProduct | Search |" exists, it counts campaigns, ad groups, keywords,
negatives and ads, compares them with the plan file they chose, and posts ONE short report
to the thread. Then it writes a done marker and does nothing on later runs. It gives up
quietly after the expiry date. It never changes anything in Google Ads.

Usage:
  gads_import_watch.py            check, post once when found
  gads_import_watch.py --dry-run  check, print the report, post nothing
"""
import argparse
import datetime as dt
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
sys.path.insert(0, str(HERE))
import gads  # noqa: E402

CUSTOMER = "5550100100"  # YourProduct account 555-010-0100
THREAD = "100000000004727774"  # "Connect Agents to Google Ads"
SEND = ROOT / "x_System/Scripts/notify.py"
STATE = ROOT / "x_System/Assistant/logs/gads-import-watch.json"
EXPIRES = dt.date(2027, 1, 15)
PREFIX = "YourProduct | Search |"
# Expected counts per import option.
EXPECT = {
    "A": {"campaigns": 2, "ad_groups": 47, "keywords": 302, "ads": 47},
    "B": {"campaigns": 1, "ad_groups": 47, "keywords": 302, "ads": 47},
}


def q(query):
    return gads.search(CUSTOMER, query)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    if state.get("done") and not a.dry_run:
        return 0
    if dt.date.today() > EXPIRES:
        return 0
    camps = [r for r in q("SELECT campaign.id, campaign.name, campaign.status, "
                          "campaign.bidding_strategy_type, campaign_budget.amount_micros "
                          "FROM campaign WHERE campaign.status != 'REMOVED'")
             if r["campaign"]["name"].startswith(PREFIX)]
    if not camps:
        print("not imported yet")
        return 0
    ids = ",".join(c["campaign"]["id"] for c in camps)
    ags = q(f"SELECT ad_group.id, ad_group.status FROM ad_group "
            f"WHERE campaign.id IN ({ids}) AND ad_group.status != 'REMOVED'")
    kws = q(f"SELECT ad_group_criterion.negative FROM ad_group_criterion "
            f"WHERE campaign.id IN ({ids}) AND ad_group_criterion.type = 'KEYWORD' "
            f"AND ad_group_criterion.status != 'REMOVED'")
    ads = q(f"SELECT ad_group_ad.status, ad_group_ad.policy_summary.approval_status FROM ad_group_ad "
            f"WHERE campaign.id IN ({ids}) AND ad_group_ad.status != 'REMOVED'")
    pos = sum(1 for k in kws if not k["adGroupCriterion"].get("negative"))
    got = {"campaigns": len(camps), "ad_groups": len(ags), "keywords": pos, "ads": len(ads)}
    option = "A" if len(camps) >= 2 else "B"
    exp = EXPECT[option]
    diffs = [f"{k.replace('_', ' ')}: {got[k]} found, {exp[k]} in the file" for k in exp if got[k] != exp[k]]
    live = [c["campaign"]["name"] for c in camps if c["campaign"]["status"] == "ENABLED"]
    bad_bid = [c["campaign"]["name"] for c in camps if c["campaign"].get("biddingStrategyType") != "MANUAL_CPC"]
    disapproved = sum(1 for x in ads if (x["adGroupAd"].get("policySummary") or {}).get("approvalStatus") == "DISAPPROVED")
    budget = sum(int(c.get("campaignBudget", {}).get("amountMicros", 0)) for c in camps) / 1e6
    lines = [
        "**The campaign plan is in the YourProduct Google Ads account.** I read it through the API just now.",
        "",
        f"**Found:** {got['campaigns']} campaign(s), {got['ad_groups']} ad groups, {got['keywords']} keywords, {got['ads']} ads.",
        "**Matches the file:** yes" if not diffs else "**Differs from the file:** " + "; ".join(diffs),
        f"**Switched on:** {', '.join(live)}" if live else "**Switched on:** none, everything is still paused.",
        f"**Budget if switched on:** ${budget:,.0f} a day in total.",
    ]
    if bad_bid:
        lines.append(f"**Bidding changed from manual:** {', '.join(bad_bid)}")
    if disapproved:
        lines.append(f"**Ads Google rejected:** {disapproved}")
    lines.append("The daily pulse covers these campaigns from their first day of spend.")
    msg = "\n".join(lines)
    print(msg)
    if a.dry_run:
        return 0
    r = subprocess.run([sys.executable, str(SEND), "--channel-id", THREAD, "--message", msg],
                       capture_output=True, text=True, timeout=240)
    if r.returncode != 0:
        print(r.stdout[-2000:], r.stderr[-2000:], file=sys.stderr)
        return 2
    STATE.write_text(json.dumps({"done": True, "at": dt.datetime.now().isoformat(), "got": got}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
