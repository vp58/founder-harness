"""Reproduces the Nov 2026 resolver failure class: a new skill with no
skill_subjects.yaml entry. build_skills must register it so lint passes."""
import sys
import tempfile
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import build_skills as bs  # noqa: E402

YAML = """version: 1
subjects:
  existing/skill: []
  entity/skill:
  - person
entity_priority:
- person
"""


def rec(path, status="active", subjects=""):
    return {"path": path, "status": status, "_subjects": subjects}


def test_new_skill_without_entry_is_registered():
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "skill_subjects.yaml"
        p.write_text(YAML, encoding="utf-8")
        recs = [rec("existing/skill"), rec("entity/skill"), rec("marketing/brand-new-loop"),
                rec("old/retired", status="sunset"), rec("fm/subjects", subjects=["person"]),
                rec("auto/free-text-status", status="built, not scheduled (waiting on go)")]
        added = bs.register_missing_subjects(recs, p)
        assert added == ["auto/free-text-status", "marketing/brand-new-loop"], added
        cfg = yaml.safe_load(p.read_text(encoding="utf-8"))
        assert cfg["subjects"]["marketing/brand-new-loop"] == []
        assert cfg["subjects"]["entity/skill"] == ["person"]
        assert cfg["entity_priority"] == ["person"]
        assert bs.register_missing_subjects(recs, p) == []  # idempotent


def test_live_inventory_has_no_unregistered_skill():
    recs = bs.records()
    cfg = bs.subjects_config()
    gaps = [r["path"] for r in recs if r["status"].lower() not in bs.INACTIVE and not r["_subjects"]
            and r["path"] not in (cfg.get("subjects") or {})]
    assert gaps == [], gaps


if __name__ == "__main__":
    test_new_skill_without_entry_is_registered()
    test_live_inventory_has_no_unregistered_skill()
    print("ok")
