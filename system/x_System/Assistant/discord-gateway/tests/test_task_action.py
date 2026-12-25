#!/usr/bin/env python3
"""Unit tests for task-action.py.

Creates a throwaway task file, then verifies complete and snooze produce the
right frontmatter mutations and file moves.
"""
from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
import uuid
from datetime import timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
VAULT = Path(__file__).resolve().parents[4]
TASK_ACTION = VAULT / "x_System/Skills/task-management/scripts"
sys.path.insert(0, str(TASK_ACTION))
from task_common import now  # noqa: E402  the scripts use the owner's day, not this computer's

# We import task-action as a module via importlib (hyphen in filename).
import importlib.util

spec = importlib.util.spec_from_file_location(
    "task_action", str(TASK_ACTION / "task-action.py")
)
task_action = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(task_action)


SAMPLE_TASK = """---
date: 2026-05-22
tags:
  - Task
task_status: active
priority: P2
due: 2026-05-25
task_id: TH-{tid}
project: smoke-test
---

## What

Smoke test task created by test_task_action.py. Delete me.

## Log

## Activity
"""


class TaskActionTests(unittest.TestCase):
    def setUp(self) -> None:
        # Use a unique task id so we can find it without colliding with real tasks.
        self.tid = "tt" + uuid.uuid4().hex[:6]
        self.task_id = f"TH-{self.tid}"
        self.active_dir = task_action.TASKS_ROOT / "Active"
        self.completed_dir = task_action.TASKS_ROOT / "Completed"
        self.completed_dir.mkdir(parents=True, exist_ok=True)
        self.task_path = self.active_dir / f"_test_task_{self.tid}.md"
        self.task_path.write_text(SAMPLE_TASK.format(tid=self.tid))

    def tearDown(self) -> None:
        for p in (self.task_path, self.completed_dir / self.task_path.name,
                  self.active_dir / self.task_path.name):
            if p.exists():
                p.unlink()

    def test_find_by_id(self) -> None:
        found = task_action.find_task_by_id(self.task_id)
        self.assertEqual(found, self.task_path)

    def test_snooze_1d_keeps_due(self) -> None:
        rc, msg = task_action.action_snooze(self.task_path, self.task_id, "1d")
        self.assertEqual(rc, 0, msg)
        text = self.task_path.read_text()
        self.assertIn("task_status: snoozed", text)
        # A snooze never moves the real deadline.
        self.assertIn("due: 2026-05-25", text)
        snooze = (now().date() + timedelta(days=1)).isoformat()
        self.assertIn(f"snooze_until: {snooze}", text)

    def test_snooze_1w_keeps_due(self) -> None:
        rc, msg = task_action.action_snooze(self.task_path, self.task_id, "1w")
        self.assertEqual(rc, 0, msg)
        text = self.task_path.read_text()
        self.assertIn("due: 2026-05-25", text)

    def test_complete_moves_file_and_updates_status(self) -> None:
        rc, msg = task_action.action_complete(self.task_path, self.task_id)
        self.assertEqual(rc, 0, msg)
        self.assertFalse(self.task_path.exists())
        moved = self.completed_dir / self.task_path.name
        self.assertTrue(moved.exists())
        text = moved.read_text()
        self.assertIn("task_status: completed", text)
        self.assertIn(f"completed: {now().date().isoformat()}", text)
        # cleanup for next tests
        moved.unlink()

    def test_offset_parsing(self) -> None:
        self.assertEqual(task_action.offset_to_days("1d"), 1)
        self.assertEqual(task_action.offset_to_days("1w"), 7)
        self.assertEqual(task_action.offset_to_days("1m"), 30)
        self.assertEqual(task_action.offset_to_days("14d"), 14)
        with self.assertRaises(ValueError):
            task_action.offset_to_days("bogus")


if __name__ == "__main__":
    unittest.main()
