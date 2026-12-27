"""Local fixtures only. No Google login, generation, device or network needed."""
import json
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

from ultra_trial_checks import FLOW_SHOT, check_colab, check_flow, classify_ultra_page, flow_estimate


class UltraPageClassification(unittest.TestCase):
    def test_signed_out_and_migrated_flow_host(self):
        cases = [
            (dict(site="Gemini", url="https://gemini.google.com/app",
                  account_labels=[], has_visible_sign_in=True), "sign-in-required"),
            (dict(site="Flow", url="https://flow.google.com/about",
                  account_labels=[], has_visible_sign_in=False), "sign-in-required"),
            (dict(site="Colab", url="https://colab.research.google.com/",
                  account_labels=[], has_visible_sign_in=True), "sign-in-required"),
            (dict(site="Flow", url="https://accounts.google.com/v3/signin",
                  account_labels=[], has_visible_sign_in=False), "sign-in-required"),
            (dict(site="Flow", url="https://flow.google.com/project/demo",
                  account_labels=["Google Account: Owner (you@personal.example)"],
                  has_visible_sign_in=False), "account-visible"),
            (dict(site="Colab", url="https://colab.research.google.com/",
                  account_labels=["Google Account: you@personal.example"],
                  has_visible_sign_in=False), "account-visible"),
            (dict(site="Flow", url="https://flow.google.com/project/demo",
                  account_labels=["Google Account: Owner (you@company.example)"],
                  has_visible_sign_in=False), "wrong-account"),
            (dict(site="Flow", url="https://flow.google.com/project/demo",
                  account_labels=["you@personal.example", "you@company.example"],
                  has_visible_sign_in=False), "wrong-account"),
            (dict(site="Flow", url="https://flow.google.com/project/demo",
                  account_labels=[], has_visible_sign_in=False), "unverified"),
            (dict(site="Flow", url="https://flow.google.com/project/demo",
                  account_labels=["you@personal.example", "you@personal.example"],
                  has_visible_sign_in=False), "unverified"),
            (dict(site="Flow", url="https://example.com/flow",
                  account_labels=["you@personal.example"],
                  has_visible_sign_in=False), "unverified"),
            (dict(site="Flow", url="https://flow.google.com/about",
                  account_labels=["you@personal.example"],
                  has_visible_sign_in=False), "sign-in-required"),
            (dict(site="Flow", url="https://flow.google.com/u/1/",
                  account_labels=["Google Account: the owner (you@personal.example), Google membership"],
                  has_visible_sign_in=False, has_onboarding_dialog=True), "onboarding-required"),
            (dict(site="Flow", url="https://flow.google.com/u/1/",
                  account_labels=["Google Account: Owner (you@company.example)"],
                  has_visible_sign_in=False, has_onboarding_dialog=True), "wrong-account"),
            (dict(site="Flow", url="https://flow.google.com/u/1/",
                  account_labels=[],
                  has_visible_sign_in=False, has_onboarding_dialog=True), "unverified"),
        ]
        for payload, expected in cases:
            with self.subTest(payload=payload):
                self.assertEqual(classify_ultra_page(**payload)["status"], expected)

        for bad in [
            dict(site="Other", url="https://flow.google.com/", account_labels=[], has_visible_sign_in=False),
            dict(site="Flow", url="http://flow.google.com/", account_labels=[], has_visible_sign_in=False),
            dict(site="Flow", url="https://flow.google.com/", account_labels="you@personal.example", has_visible_sign_in=False),
            dict(site="Flow", url="https://flow.google.com/", account_labels=[], has_visible_sign_in="no"),
            dict(site="Flow", url="https://flow.google.com/", account_labels=[], has_visible_sign_in=False, has_onboarding_dialog="yes"),
            dict(site="Flow", url="https://flow.google.com/", account_labels=["x" * 300], has_visible_sign_in=False),
        ]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                classify_ultra_page(**bad)


class FlowEstimate(unittest.TestCase):
    def test_dedicated_allowance(self):
        args = dict(settings=FLOW_SHOT.copy(), observed_at=time.time(), priority="Lower Priority",
                    quoted_units=0, included_remaining=0, overages_off=True,
                    prior_submission="none", lower_priority_eligible=True)
        standard = dict(args, priority="Standard", quoted_units=5, included_remaining=5,
                        lower_priority_eligible=False)
        for options, units in [(args, 0), (standard, 5)]:
            with self.subTest(priority=options["priority"]):
                estimate = flow_estimate(**options)
                self.assertEqual(estimate["total_units"], units)
                self.assertIs(estimate["approved"], False)
                self.assertEqual(estimate["extra_usd"], 0)
        for overrides in [
            dict(lower_priority_eligible=None), dict(lower_priority_eligible=False),
            dict(priority="Standard"), dict(priority="unknown"), dict(quoted_units=5),
            dict(quoted_units=False), dict(included_remaining=None),
            dict(priority="Standard", quoted_units=5, included_remaining=4),
            dict(overages_off=False), dict(overages_off=None), dict(prior_submission="unknown"),
            dict(observed_at=time.time()-90), dict(observed_at=time.time()+60),
        ]:
            with self.subTest(overrides=overrides), self.assertRaises(ValueError):
                flow_estimate(**{**args, **overrides})
        for key, value in [
            ("account", "other"), ("provider", "Higgsfield"), ("plan", "Pro"),
            ("mode", "Video Ingredients"), ("model", "Omni Flash"), ("aspect", "9:16"),
            ("resolution", "360p"), ("seconds", 8), ("outputs", 2), ("outputs", True),
            ("retakes", 1), ("prompt", "different"), ("references", ["input"]),
        ]:
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                flow_estimate(**dict(args, settings={**FLOW_SHOT, key: value}))


class FlowDownload(unittest.TestCase):
    def test_downloads(self):
        root = Path(__file__).resolve().parents[1] / "Attachments"
        cases = [
            ("moving", "testsrc2", "1280x720", 4, None),
            ("short", "testsrc2", "1280x720", 2, "four seconds"),
            ("frozen", "color", "1280x720", 4, "identical"),
            ("wrong-size", "testsrc2", "640x360", 4, "1280x720"),
        ]
        with tempfile.TemporaryDirectory(dir=root, prefix="ultra-fixtures-") as tmp:
            for name, source, size, seconds, error in cases:
                with self.subTest(name=name):
                    path = Path(tmp) / f"{name}.mp4"
                    subprocess.run(
                        ["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                         f"{source}=size={size}:rate=24:duration={seconds}",
                         "-c:v", "mpeg4", str(path)], check=True, timeout=30,
                    )
                    if error:
                        with self.assertRaisesRegex(ValueError, error):
                            check_flow(path)
                    else:
                        self.assertEqual(check_flow(path), {
                            "decoded_frames": 96, "seconds": 4, "visual_review": "required",
                        })
            bad = Path(tmp) / "broken.mp4"
            bad.write_bytes(b"not a clip")
            with self.assertRaisesRegex(ValueError, "decode failed"):
                check_flow(bad)


class ColabResult(unittest.TestCase):
    def test_reconcile(self):
        account = "you@personal.example"
        now = time.time()
        trial = dict(name="runtimes/trial", endpoint="assigned-host")
        other = dict(name="runtimes/other", endpoint=None)
        after = dict(account=account, source="server", complete=True,
                     observed_at=now, runtimes=[other], assignmentsCount=1)
        args = dict(stdout=json.dumps({"device": "Tesla T4", "sum_squares": 357389824}),
                    exit_code=0, account=account, runtime=trial, finished_at=now-10, after=after)
        for observation in [after, dict(after, runtimes=[], assignmentsCount=0)]:
            with self.subTest(observation=observation):
                self.assertEqual(check_colab(**dict(args, after=observation)), {
                    "calculation_matches": True, "runtime_absent": True, "billing_review": "required",
                })
        for overrides in [
            dict(stdout="CPU reference checked; no GPU claim"),
            dict(stdout=None),
            dict(stdout='{"device":"CPU","device":"Tesla T4","sum_squares":357389824}'),
            dict(stdout='{"device":"CPU","sum_squares":357389824}'),
            dict(stdout='{"device":"Tesla T4","sum_squares":1}'),
            dict(exit_code=1), dict(account="another"), dict(runtime=""), dict(after=None),
            dict(after=dict(after, observed_at=now-11)),
            dict(after=dict(after, observed_at=now-90), finished_at=now-100),
            dict(after=dict(after, observed_at=now+60)),
            dict(after=dict(after, runtimes=[trial])),
            dict(after=dict(after, runtimes=None, assignmentsCount=0)),
            dict(after=dict(after, runtimes=[dict(trial, endpoint=None)])),
            dict(after=dict(after, runtimes=[dict(other, endpoint="assigned-host")])),
            dict(after=dict(after, runtimes=[dict(other, name="runtimes/assigned-host")])),
            dict(after=dict(after, runtimes=[dict(other, endpoint="trial")])),
            dict(after=dict(after, runtimes=[other, other], assignmentsCount=2)),
            dict(after=dict(after, runtimes=[dict(other, connectionInfo={})])),
            dict(after=dict(after, runtimes=[])),
            dict(after=dict(after, assignmentsCount=True)),
            dict(after=dict(after, assignmentsCount=None)),
            dict(after=dict(after, nextPageToken="more")),
            dict(runtime=dict(trial, name="trial")),
            dict(runtime=dict(trial, endpoint="")),
            dict(after=dict(after, source="local")),
            dict(after=dict(after, complete=False)),
            dict(after=dict(after, account="another")),
        ]:
            with self.subTest(overrides=overrides), self.assertRaises(ValueError):
                check_colab(**{**args, **overrides})


if __name__ == "__main__":
    unittest.main()
