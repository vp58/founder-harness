#!/usr/bin/env python3
"""Tests for the voice-first system, ensuring drafts always load and follow the actual voice
guide. Offline: no model calls.

Run: python3 x_System/Skills/marketing/voice-lab/scripts/test_voice_first.py
"""
import importlib.util, json, shutil, sys, tempfile, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("voice_lab", HERE / "voice_lab.py")
vl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vl)

SEP = "━" * 10
POST = ("Sample post about shipping work: teams often adopt new tools without checking daily habits. "
        "Keeping workflows inside existing tools lowers friction and makes consistent adoption much easier.")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self._saved = (vl.VOICE_RECEIPTS, vl.SLOP_DIR, vl.LEDGER, vl.DATA)
        vl.VOICE_RECEIPTS = self.tmp / "voice-receipts"
        vl.SLOP_DIR = self.tmp / "slop-receipts"
        vl.LEDGER = self.tmp / "ledger.jsonl"
        vl.DATA = self.tmp

    def tearDown(self):
        vl.VOICE_RECEIPTS, vl.SLOP_DIR, vl.LEDGER, vl.DATA = self._saved
        shutil.rmtree(self.tmp)


class Routing(Base):
    def test_every_social_and_longform_route_leads_with_the_guide(self):
        for ch in ("linkedin", "x", "facebook", "threads", "instagram", "blog", "article", "slack", "teams", "chat"):
            _, (fam, files) = vl.route(ch)
            self.assertEqual(files[0], vl.GUIDE, ch)

    def test_email_leads_with_email_voice_then_guide(self):
        _, (fam, files) = vl.route("email")
        self.assertEqual(files[:2], [vl.EMAIL_VOICE, vl.GUIDE])

    def test_customer_story_uses_brand_voice(self):
        _, (fam, files) = vl.route("customer-story")
        self.assertEqual(fam, "brand")
        self.assertEqual(files[0], vl.PRODUCT_VOICE)

    def test_pack_contains_the_full_guide(self):
        ch, fam, text, used = vl.voice_pack("linkedin")
        guide = vl.GUIDE.read_text().strip()
        self.assertIn(guide, text)
        self.assertTrue(text.startswith("=== AUTHORITATIVE: Atlas/Reference/Writing as Owner.md"))

    def test_judges_now_read_the_full_pack(self):
        self.assertIn(vl.GUIDE.read_text().strip()[:400], vl.voice_file("linkedin"))

    def test_unknown_channel_refused(self):
        with self.assertRaises(SystemExit):
            vl.route("carrier-pigeon")


class Receipts(Base):
    def _voice(self, channel="linkedin", locked=None):
        class A: pass
        a = A(); a.channel = channel; a.task = "test"; a.locked = None
        if locked:
            p = self.tmp / "locked.txt"; p.write_text("\n".join(locked)); a.locked = str(p)
        vl.cmd_voice(a)
        return sorted(vl.VOICE_RECEIPTS.glob("*.json"))[-1].stem

    def test_voice_writes_receipt(self):
        rid = self._voice()
        rec = vl.voice_receipt(rid, "linkedin")
        self.assertIsNotNone(rec)
        self.assertEqual(rec["files"][0]["path"], "Atlas/Reference/Writing as Owner.md")

    def test_receipt_family_must_match(self):
        rid = self._voice("linkedin")
        self.assertIsNotNone(vl.voice_receipt(rid, "x"))
        self.assertIsNone(vl.voice_receipt(rid, "email"))

    def test_same_run_retries_only_reuse_fresh_double_pass(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        draft = self.tmp / "draft"
        draft.write_text(POST)
        args = SimpleNamespace(file=str(draft), channel="blog", voice_receipt="a", locked=None)
        receipt = {"family": "longform", "id": "a"}
        def run(code=0):
            with self.assertRaises(SystemExit) as cm:
                vl.cmd_slop(args)
            self.assertEqual(cm.exception.code, code)
        with patch.object(vl, "voice_receipt", return_value=receipt), \
             patch.object(vl, "voice_pack", return_value=(None,None,"guide",None)) as pack, \
             patch.object(vl, "run_claude", return_value='{"verdict":"PASS"}') as judge, \
             patch("builtins.print"):
            run()
            run()
            self.assertEqual(judge.call_count, 2)
            self.assertEqual(json.loads(vl.LEDGER.read_text().splitlines()[-1])["calls_avoided"], 2)
            pack.return_value = (None,None,"new guide",None)
            run()
            receipt["locked"] = ["new lock"]
            run()
            receipt["id"] = "b"
            run()
            draft.write_text(POST + " ")
            run()
            self.assertEqual(judge.call_count, 10)
            args.fresh = True
            judge.return_value = '{"verdict":"FAIL"}'
            run(3)
            args.fresh = False
            run(3)
            self.assertEqual(judge.call_count, 14)
            judge.return_value = '{"verdict":"PASS"}'
            with patch.object(vl, "now", return_value="2000-01-01T00:00:00+00:00"):
                run()
            run()
            self.assertEqual(judge.call_count, 18)

    def test_slop_holds_without_voice_receipt(self):
        f = self.tmp / "d.txt"; f.write_text(POST)
        class A: pass
        a = A(); a.file = str(f); a.channel = "linkedin"; a.voice_receipt = None; a.locked = None
        with self.assertRaises(SystemExit) as cm:
            vl.cmd_slop(a)
        self.assertEqual(cm.exception.code, 4)

    def test_old_style_pass_receipt_no_longer_counts(self):
        vl.SLOP_DIR.mkdir(parents=True)
        (vl.SLOP_DIR / f"{vl.slop_sha(POST)}.json").write_text(json.dumps({"verdict": "PASS"}))
        self.assertFalse(vl.slop_receipt_ok(POST))

    def test_voice_backed_pass_counts(self):
        vl.SLOP_DIR.mkdir(parents=True)
        (vl.SLOP_DIR / f"{vl.slop_sha(POST)}.json").write_text(json.dumps(
            {"verdict": "PASS", "voice_receipt": "abc123abc123", "voice_pack_sha256": "x" * 64}))
        self.assertTrue(vl.slop_receipt_ok(POST))


class Authority(unittest.TestCase):
    LOCKED = ["2027 is the year of proactive agents.", "Slack people stay in Slack."]

    def test_fail_resting_only_on_locked_line_becomes_pass(self):
        s = {"verdict": "FAIL", "reason": "slogan", "flags": [{"quote": "2027 is the year of proactive agents", "tell": "slogan"}]}
        out = vl.apply_authority(s, self.LOCKED)
        self.assertEqual(out["verdict"], "PASS")
        self.assertEqual(out["flags"], [])
        self.assertEqual(len(out["guide_conflicts"]), 1)

    def test_other_flags_still_veto(self):
        s = {"verdict": "FAIL", "flags": [{"quote": "Slack people stay in Slack"}, {"quote": "The future of work is here"}]}
        out = vl.apply_authority(s, self.LOCKED)
        self.assertEqual(out["verdict"], "FAIL")
        self.assertEqual([f["quote"] for f in out["flags"]], ["The future of work is here"])

    def test_prompt_states_order_of_authority(self):
        self.assertIn("LOCKED LINES", vl.SLOP_PROMPT)
        self.assertIn("the guide\nwins", vl.SLOP_PROMPT)


class PasteGate(Base):
    def msg(self, head, body):
        return f"Intro line.\n\n{head}\n{SEP}\n\n{body}\n\n{SEP}\n\nAfter."

    def test_linkedin_block_without_receipt_blocked(self):
        ok, why = vl.paste_gate(self.msg("LinkedIn post (text only)", POST))
        self.assertFalse(ok)
        self.assertIn("voice-first gate", why)

    def test_linkedin_block_with_voice_backed_pass_allowed(self):
        vl.SLOP_DIR.mkdir(parents=True)
        (vl.SLOP_DIR / f"{vl.slop_sha(POST)}.json").write_text(json.dumps(
            {"verdict": "PASS", "voice_receipt": "abc123abc123", "voice_pack_sha256": "x" * 64}))
        ok, _ = vl.paste_gate(self.msg("LinkedIn post (text only)", POST))
        self.assertTrue(ok)

    def test_first_comment_and_non_social_blocks_exempt(self):
        self.assertTrue(vl.paste_gate(self.msg("First comment", POST))[0])
        self.assertTrue(vl.paste_gate(self.msg("YourProduct prompt for #sales", POST))[0])
        self.assertTrue(vl.paste_gate("No blocks here at all. " + POST)[0])

    def test_short_block_exempt(self):
        self.assertTrue(vl.paste_gate(self.msg("X post", "Short line only."))[0])


if __name__ == "__main__":
    unittest.main(verbosity=1)
