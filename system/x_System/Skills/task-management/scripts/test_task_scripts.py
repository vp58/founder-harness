#!/usr/bin/env python3
"""Tests for the task scripts. They work on made-up notes in a temporary folder and never touch your tasks.

  python3 x_System/Skills/task-management/scripts/test_task_scripts.py
"""
from __future__ import annotations

import datetime as dt
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from task_common import field, now, split_note  # noqa: E402


def day(offset: int) -> str:
    return (now().date() + dt.timedelta(days=offset)).isoformat()


class TaskScripts(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.active = self.root / "Efforts/Tasks/Active"
        self.active.mkdir(parents=True)

    def run_script(self, name: str, *args: str) -> str:
        done = subprocess.run([sys.executable, str(HERE / name), *args], capture_output=True, text=True,
                              env={**os.environ, "TASK_VAULT_ROOT": str(self.root), "PYTHONDONTWRITEBYTECODE": "1"})
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout

    def note(self, title: str, number: int, **values: str) -> str:
        tid = f"TH-{number:08d}"
        values = {"date": day(-5), "task_id": tid, "task_status": "active", "owner": "Owner", **values}
        front = "\n".join(f"{k}: {v}" for k, v in values.items())
        (self.active / f"{title}.md").write_text(f"---\n{front}\n---\n\n## Log\n", encoding="utf-8")
        return tid

    def value(self, title: str, key: str) -> str:
        return field(split_note((self.active / f"{title}.md").read_text(encoding="utf-8"))[0], key)

    def record(self, tid: str, verdict: str, *more: str) -> str:
        return self.run_script("task-liveness.py", "record", "--task", tid, "--verdict", verdict, "--evidence", "read the thread today", *more)

    def ranking(self) -> dict:
        return json.loads(self.run_script("rank-tasks.py", "--json"))

    def ranked(self) -> list[str]:
        return [x["title"] for x in self.ranking()["ranked"]]

    def due(self) -> list[str]:
        return [x["title"] for x in json.loads(self.run_script("task-liveness.py", "due", "--json"))]

    # A task nobody could confirm
    def test_unconfirmed_task_is_listed_apart_and_never_ranked(self):
        customs = self.note("Old customs hold", 1, damage="operations", due=day(-1))
        self.note("Send the price list", 2, damage="low")
        self.assertEqual(self.ranked()[0], "Old customs hold")
        self.record(customs, "unverified")
        result = self.ranking()
        self.assertEqual([x["title"] for x in result["ranked"]], ["Send the price list"])
        self.assertEqual([x["title"] for x in result["not_confirmed"]], ["Old customs hold"])
        self.assertEqual(self.value("Old customs hold", "priority_rank"), "")
        self.assertIn("Old customs hold", self.run_script("rank-tasks.py", "--top", "1"))

    def test_unconfirmed_task_is_not_shown_as_overdue_in_the_index(self):
        self.record(self.note("Old customs hold", 1, due=day(-1)), "unverified")
        self.run_script("regen-index.py")
        page = (self.root / "Efforts/Tasks/_Task Index.md").read_text(encoding="utf-8")
        self.assertNotIn("## Overdue", page)
        self.assertIn("## Not confirmed, check first", page)
        self.assertIn("[[Old customs hold]]", page)

    def test_unconfirmed_task_stays_on_the_list_to_check(self):
        tid = self.note("Old customs hold", 1)
        self.record(tid, "open")
        self.assertEqual(self.due(), [])
        self.record(tid, "unverified")
        self.assertEqual(self.due(), ["Old customs hold"])

    def test_confirmed_again_is_ranked_again(self):
        tid = self.note("Old customs hold", 1)
        self.record(tid, "unverified")
        self.record(tid, "open")
        self.assertEqual(self.ranked(), ["Old customs hold"])

    # A task that was put aside and is the owner's again
    def test_open_brings_a_waiting_task_back(self):
        tid = self.note("Choose the pallet supplier", 1, waiting_on='"Alex"', check_in=day(9))
        self.record(tid, "waiting")
        self.assertEqual(self.ranked(), [])
        self.record(tid, "open", "--next", "Choose one of the two offers")
        self.assertEqual(self.ranked(), ["Choose the pallet supplier"])
        for key in ("waiting_on", "check_in"):
            self.assertEqual(self.value("Choose the pallet supplier", key), "", key)
        self.assertIn("Alex", (self.active / "Choose the pallet supplier.md").read_text(encoding="utf-8"))

    def test_open_brings_a_blocked_task_back(self):
        tid = self.note("Book the second van", 1, task_status="blocked", blocker='"no budget yet"')
        self.record(tid, "open")
        self.assertEqual(self.ranked(), ["Book the second van"])

    def test_open_clears_looks_finished_and_the_same_sign_does_not_hide_it_again(self):
        tid = self.note("Renew the insurance", 1)
        log = self.root / "x_System/Assistant/daily"
        log.mkdir(parents=True)
        (log / f"{day(-1)}.md").write_text("- done: [[Renew the insurance]]\n", encoding="utf-8")
        self.run_script("check-completion.py")
        self.assertEqual(self.ranked(), [])
        self.record(tid, "open")
        self.run_script("check-completion.py")
        self.assertEqual(self.ranked(), ["Renew the insurance"])

    def test_open_after_moot_is_ranked(self):
        tid = self.note("Renew the insurance", 1)
        self.record(tid, "moot", "--source", "mail of Monday")
        self.assertEqual(self.ranked(), [])
        self.record(tid, "open")
        self.assertEqual(self.ranked(), ["Renew the insurance"])

    def test_open_leaves_the_owners_own_choices_alone(self):
        snoozed = self.note("Paint the office", 1, task_status="snoozed", snooze_until=day(6))
        someday = self.note("Learn Dutch", 2, task_status="someday")
        theirs = self.note("Sam checks the tyres", 3, owner="Sam", task_status="waiting", check_in=day(2))
        for tid in (snoozed, someday, theirs):
            self.record(tid, "open")
        self.assertEqual(self.value("Paint the office", "snooze_until"), day(6))
        self.assertEqual(self.value("Paint the office", "task_status"), "snoozed")
        self.assertEqual(self.value("Learn Dutch", "task_status"), "someday")
        self.assertEqual(self.value("Sam checks the tyres", "check_in"), day(2))
        self.assertEqual(self.ranked(), [])

    def test_reopened_task_is_not_hidden_by_the_old_log_line(self):
        tid = self.note("Renew the insurance", 1)
        log = self.root / "x_System/Assistant/daily"
        log.mkdir(parents=True)
        (log / f"{day(0)}.md").write_text("- done: [[Renew the insurance]]\n", encoding="utf-8")
        self.run_script("task-action.py", "--action", "complete", "--task-id", tid, "--evidence", "receipt")
        self.run_script("task-action.py", "--action", "reopen", "--task-id", tid)
        self.run_script("check-completion.py")
        self.assertEqual(self.ranked(), ["Renew the insurance"])

    def test_a_new_task_never_replaces_a_note(self):
        mine = self.active / "Acme manual.md"
        mine.write_text("my own words")
        for title, code in (("Acme manual", 3), ("acme Manual", 3), ("Job - Acme manual", 2)):
            done = subprocess.run([sys.executable, str(HERE / "task-action.py"), "--action", "create", "--title", title, "--source", "the owner asked"], capture_output=True, text=True,
                                  env={**os.environ, "TASK_VAULT_ROOT": str(self.root), "PYTHONDONTWRITEBYTECODE": "1"})
            self.assertEqual(done.returncode, code, done.stdout + done.stderr)
        self.assertEqual([p.name for p in self.active.iterdir()], [mine.name])
        self.assertEqual(mine.read_text(), "my own words")

    def test_a_short_word_can_be_the_whole_difference(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("check_completion", HERE / "check-completion.py")
        check = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(check)
        done = lambda title: [(Path(f"{title}.md"), "---\ntags: [Task]\n---\n")]
        self.assertEqual(check.finished_twin(Path("Translate the Acme contract to FR.md"), "", done("Translate the Acme contract to EN")), "")
        self.assertEqual(check.finished_twin(Path("Translate brochure EL.md"), "", done("Translate brochure DE")), "")
        self.assertEqual(check.finished_twin(Path("Translate the Tremblay employment contract from EN to FR.md"), "", done("Translate the Tremblay employment contract from FR to EN")), "")
        self.assertIn("almost the same", check.finished_twin(Path("Translate the Acme contract to FR.md"), "", done("Translate Acme contract to FR")))

    def test_a_wait_without_a_date_says_so(self):
        self.assertIn("check_in", self.record(self.note("Ask for the quote", 1), "waiting"))


if __name__ == "__main__":
    unittest.main()
