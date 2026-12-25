"""The additive revision check: a new version of a draft must not silently drop what the last one said.

The invented case: the owner asked to ADD one concern to a note about a warehouse move. The second version added it and
cut the test they ran, the open question and one reason. The third put them back.
"""
import json
import sys
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import additive_revision_check as arc  # noqa: E402

FIRST = """Thanks for the plan to move the night shift to the new warehouse.

*What I tried*

I walked the loading route twice on Tuesday with a full pallet.

The second dock door sticks when the floor is wet.

*My concerns*

Drivers would wait outside on the main road before six in the morning.

If you think the old dock should stay open for a month, I am happy with that too."""
CONCERN = "The forklift lease ends in March and nobody has asked for an extension."
SHORTENED = f"""Thanks for the plan to move the night shift to the new warehouse.

*My concerns*

{CONCERN}"""
RESTORED = FIRST.replace("*My concerns*", f"*My concerns*\n\n{CONCERN}")


class AdditiveRevision(unittest.TestCase):
    def test_a_silent_cut_is_caught_and_named(self):
        dropped = arc.dropped_sentences([FIRST], [SHORTENED])
        for said in ("I walked the loading route", "The second dock door", "Drivers would wait", "If you think the old dock"):
            self.assertTrue(any(said in d for d in dropped), said)
        block = arc.card_block(dropped)
        self.assertTrue(block.startswith("**Removed since the last version"))
        self.assertIn("I walked the loading route", block)

    def test_adding_or_splitting_flags_nothing(self):
        self.assertEqual(arc.dropped_sentences([FIRST], [RESTORED]), [])
        cut = FIRST.index("*My concerns*")
        self.assertEqual(arc.dropped_sentences([FIRST], [FIRST[:cut], FIRST[cut:]]), [])

    def test_the_last_version_is_found_in_all_its_parts(self):
        with tempfile.TemporaryDirectory() as t:
            pending, voided = Path(t, "pending"), Path(t, "voided")

            def card(folder, sha, text, minutes_ago, to="D1"):
                folder.mkdir(exist_ok=True)
                made = datetime.fromtimestamp(time.time() - minutes_ago * 60, tz=timezone.utc).isoformat()
                (folder / f"{sha}.json").write_text(json.dumps({
                    "sha_prefix": sha, "discord_prompt_channel_id": "T1", "created_at": made,
                    "slack": {"channel": to, "thread_ts": "", "text": text}}))

            cut = FIRST.index("*My concerns*")
            card(voided, "old1", FIRST[:cut], 30)
            card(voided, "old2", FIRST[cut:], 29)
            card(pending, "new1", SHORTENED[:80], 2)
            card(pending, "other", "A note to someone else entirely.", 1, to="D2")
            key = arc.recipient_key({"slack": {"channel": "D1", "thread_ts": ""}})
            prior, parts = arc.prior_and_siblings("T1", key, 2, 2, exclude_shas={"new2"}, pending_dir=pending, voided_dir=voided)
            self.assertEqual(prior, [FIRST[:cut], FIRST[cut:]])
            self.assertEqual(parts, [SHORTENED[:80]])


if __name__ == "__main__":
    unittest.main()
