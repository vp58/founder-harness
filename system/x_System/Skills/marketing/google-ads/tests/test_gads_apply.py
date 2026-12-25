"""Guard tests for gads_apply.py (rule gads-build-paused-by-code).

Proves: an enabled campaign, a budget not on the list, an unlisted campaign, a bid
over the listed range, an update or remove, Display or partner networks, an
unredeemed or unrecorded code and any second use of a code are all refused, and
the approved list passes.
"""
import copy
import datetime as dt
import hashlib
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
import gads_apply as g  # noqa: E402

CUST = "5550100100"
HEADER = ("Campaign,Campaign Type,Networks,Budget,Budget type,Bid Strategy Type,Languages,Location,Final URL suffix,"
          "Ad Group,Max CPC,Keyword,Criterion Type,Final URL,Ad type,"
          + ",".join(f"Headline {i}" for i in range(1, 16)) + ","
          + ",".join(f"Description {i}" for i in range(1, 5)) + ",Path 1,Path 2,Campaign Status,Ad Group Status,Status")
COLS = HEADER.split(",")


def row(**kv):
    return ",".join(kv.get(c.replace(" ", "_"), "") for c in COLS)


def plan_csv(budget="20.00", status="Paused", bid="2.00", networks="Google search"):
    rows = [HEADER,
            row(Campaign="Test Camp", Campaign_Type="Search", Networks=networks, Budget=budget, Budget_type="Daily",
                Bid_Strategy_Type="Manual CPC", Languages="en", Location="United States", Campaign_Status=status),
            row(Campaign="Test Camp", Keyword="jobs", Criterion_Type="Campaign Negative Phrase"),
            row(Campaign="Test Camp", Ad_Group="Acme", Max_CPC=bid, Ad_Group_Status="Enabled"),
            row(Campaign="Test Camp", Ad_Group="Acme", Keyword="acme tool", Criterion_Type="Exact",
                Final_URL="https://product.example/alternatives/acme/", Status="Enabled"),
            row(Campaign="Test Camp", Ad_Group="Acme", Keyword="unrelated", Criterion_Type="Negative Phrase"),
            row(Campaign="Test Camp", Ad_Group="Acme", Final_URL="https://product.example/alternatives/acme/",
                Ad_type="Responsive search ad", Headline_1="A", Headline_2="B", Headline_3="C",
                Description_1="D one", Description_2="D two", Status="Enabled")]
    f = tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False)
    f.write("\n".join(rows) + "\n")
    f.close()
    return f.name


MANIFEST = ('Item: plan loaded paused into the YourProduct Google Ads account 555-010-0100)\n'
            '- "Test Camp": 1 ad groups, 1 exact-match keywords, US$20 a day, manual max bids US$1.00 to US$2.00\n')
MSHA = hashlib.sha256(MANIFEST.encode()).hexdigest()


def ledger(status="redeemed", age_days=0, code="90", manifest=MANIFEST):
    at = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=age_days)).isoformat()
    return [{"code": code, "status": status, "redeemed_at": at, "manifest": manifest,
             "sha256": hashlib.sha256(manifest.encode()).hexdigest()}]


POLICY = {"approvals": [{"code": "90", "manifest_sha256": MSHA, "customer_id": CUST}]}


class Guard(unittest.TestCase):
    def ok(self, path, **kw):
        return g.preflight(path, CUST, kw.get("code", "90"), ledger=kw.get("ledger", ledger()),
                           policy=kw.get("policy", POLICY))

    def test_approved_list_passes(self):
        plan, ops, msha = self.ok(plan_csv())
        self.assertEqual(msha, MSHA)
        camp = [o for o in ops if "campaignOperation" in o][0]["campaignOperation"]["create"]
        self.assertEqual(camp["status"], "PAUSED")

    def test_enabled_campaign_refused(self):
        with self.assertRaises(g.Refused):
            self.ok(plan_csv(status="Enabled"))

    def test_budget_not_listed_refused(self):
        with self.assertRaises(g.Refused):
            self.ok(plan_csv(budget="21.00"))

    def test_bid_over_range_refused(self):
        with self.assertRaises(g.Refused):
            self.ok(plan_csv(bid="5.00"))

    def test_display_network_refused(self):
        with self.assertRaises(g.Refused):
            self.ok(plan_csv(networks="Google search;Display Network"))

    def test_unredeemed_code_refused(self):
        with self.assertRaises(g.Refused):
            self.ok(plan_csv(), ledger=ledger(status="active"))

    def test_old_code_refused(self):
        with self.assertRaises(g.Refused):
            self.ok(plan_csv(), ledger=ledger(age_days=8))

    def test_code_not_in_policy_refused(self):
        with self.assertRaises(g.Refused):
            self.ok(plan_csv(), policy={"approvals": []})

    def test_unlisted_campaign_refused(self):
        other = MANIFEST.replace('"Test Camp"', '"Other Camp"')
        pol = {"approvals": [{"code": "90", "manifest_sha256": hashlib.sha256(other.encode()).hexdigest(),
                              "customer_id": CUST}]}
        with self.assertRaises(g.Refused):
            self.ok(plan_csv(), ledger=ledger(manifest=other), policy=pol)

    def test_guard_refuses_enabled_status_in_request(self):
        plan = g.parse_plan(plan_csv())
        ops = g.build_operations(plan, CUST)
        bad = copy.deepcopy(ops)
        for o in bad:
            if "campaignOperation" in o:
                o["campaignOperation"]["create"]["status"] = "ENABLED"
        self.assertTrue(g.guard_operations(bad, CUST, [20_000_000], 2_000_000))
        self.assertFalse(g.guard_operations(ops, CUST, [20_000_000], 2_000_000))

    def test_guard_refuses_update_remove_and_existing_objects(self):
        upd = [{"campaignBudgetOperation": {"update": {"resourceName": f"customers/{CUST}/campaignBudgets/10000000001",
                                                       "amountMicros": "10000000"}}}]
        self.assertTrue(g.guard_operations(upd, CUST, [], 4_500_000))
        rem = [{"campaignOperation": {"remove": f"customers/{CUST}/campaigns/10000000002"}}]
        self.assertTrue(g.guard_operations(rem, CUST, [], 4_500_000))
        plan = g.parse_plan(plan_csv())
        ops = g.build_operations(plan, CUST)
        for o in ops:
            if "adGroupOperation" in o:
                o["adGroupOperation"]["create"]["campaign"] = f"customers/{CUST}/campaigns/10000000002"
        self.assertTrue(g.guard_operations(ops, CUST, [20_000_000], 2_000_000))

    def test_guard_refuses_unlisted_budget_amount(self):
        plan = g.parse_plan(plan_csv())
        ops = g.build_operations(plan, CUST)
        self.assertTrue(g.guard_operations(ops, CUST, [40_000_000], 4_500_000))

    def test_second_use_refused(self):
        with tempfile.TemporaryDirectory() as d:
            p = g.claim("90", MSHA, root=Path(d), names_live=[])
            g.finish(p, "done")
            with self.assertRaises(g.Refused):
                g.claim("90", MSHA, root=Path(d), names_live=[])

    def test_claimed_but_unfinished_refused(self):
        with tempfile.TemporaryDirectory() as d:
            g.claim("90", MSHA, root=Path(d), names_live=[])
            with self.assertRaises(g.Refused):
                g.claim("90", MSHA, root=Path(d), names_live=[])

    def test_retry_only_after_atomic_failure_with_nothing_live(self):
        with tempfile.TemporaryDirectory() as d:
            p = g.claim("90", MSHA, root=Path(d), names_live=[])
            g.finish(p, "failed_nothing_created")
            g.claim("90", MSHA, root=Path(d), names_live=[])  # allowed
            g.finish(p, "failed_nothing_created")
            with self.assertRaises(g.Refused):
                g.claim("90", MSHA, root=Path(d), names_live=["Test Camp"])


class ManifestMatch(unittest.TestCase):
    """The plan that runs must be the plan the owner approved."""

    def approved(self, plan, extra=0):
        lines = [f"Google Ads account {CUST}"]
        for name, c in plan.items():
            n = g.plan_counts(c)
            lines.append(f'"{name}": US${c["budget"] / 1e6 + extra:.2f} a day, {n["ad_groups"]} ad groups, {n["keywords"]} keywords, '
                         f'bids US${n["min_bid"] / 1e6:.2f} to US${n["max_bid"] / 1e6:.2f}')
        return "\n".join(lines)

    def test_the_approved_plan_passes(self):
        plan = g.parse_plan(plan_csv())
        self.assertEqual(g.manifest_problems(plan, self.approved(plan), CUST), [])

    def test_another_budget_account_or_list_is_refused(self):
        plan = g.parse_plan(plan_csv())
        self.assertTrue(g.manifest_problems(plan, self.approved(plan, extra=1), CUST))
        self.assertTrue(g.manifest_problems(plan, self.approved(plan), "9999999999"))
        self.assertTrue(g.manifest_problems(plan, "An approval for something else", CUST))


if __name__ == "__main__":
    unittest.main()
