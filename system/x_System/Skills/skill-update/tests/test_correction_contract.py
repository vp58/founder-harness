"""Hermetic contract regression tests, never evidence of prose effectiveness."""
import contextlib
import copy
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/validate_correction.py"
spec = importlib.util.spec_from_file_location("correction_contract", SCRIPT)
c = importlib.util.module_from_spec(spec)
spec.loader.exec_module(c)


class ContractTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="correction-contract-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "vault"
        self.root.mkdir()
        self.bundle = Path(self.temp.name) / "bundle"
        self.bundle.mkdir()
        self.owner = "x_System/Skills/example/SKILL.md"
        self.code = "x_System/Skills/example/scripts/gate.py"
        self.adapter = "x_System/Skills/example/tests/test_gate.py"
        self.write(self.root, self.owner, "Synthetic skill fixture only.\n")
        self.write(self.root, self.code, "def route(known): return 'success'\n")
        self.write(self.bundle, "candidate/" + self.code, "def route(known): return 'success' if known else 'unknown'\n")
        self.write(self.root, self.adapter, "# Reviewed adapter fixture for contract tests, not a real behavior report.\n")
        self.mapping = "| Vault skill | YourProduct skill name | Present in `yourcompany` | Present in `yourcompany-teams` |\n|---|---|---|---|\n"
        self.write(self.root, c.MAPPING, self.mapping)
        self.source = {"owner": self.owner, "source": {"kind": "verified_defect", "ref": "synthetic:uncertainty-gate", "verified": True},
                       "problem": "Unknown read became success.", "expected": "Unknown read stays unknown.",
                       "scope": "This synthetic gate only.", "root_cause": "Code failure classification.", "related": []}
        self.packet = c.normalize_draft(self.source, self.root)
        cases = []
        for name, role in (("unknown-read", "correction"), ("confirmed-read", "neighbor"), ("forged-success", "uncertainty")):
            path = "x_System/Skills/example/evals/" + name + ".json"
            self.write(self.root, path, json.dumps({"id": name, "synthetic": True}))
            cases.append({"id": name, "role": role, **self.ref(self.root, path)})
        rubric = "x_System/Skills/example/evals/rubric.json"
        self.write(self.root, rubric, '{"criterion": "Preserve unknown and zero effects."}')
        self.packet.update(resolution="fixed", manifest={
            "change": "behavior", "mechanism": "code", "files": [{"path": self.code,
                "base_sha256": c.file_hash(self.root / self.code), "candidate_sha256": c.file_hash(self.bundle / "candidate" / self.code)}],
            "dependencies": [self.ref(self.root, path) for path in (self.owner, c.MAPPING, self.adapter)],
            "cases": cases, "rubric": self.ref(self.root, rubric),
            "runtimes": [{"id": "python", "evidence_kind": "deterministic", "adapter": self.adapter}],
            "propagation": ["vault"], "sensitive": True})
        self.report = {"schema_version": 1, "manifest_sha256": c.digest(self.packet["manifest"]),
            "evidence_kind": "deterministic", "runtime": "python", "status": "passed", "tests_run": 3, "expected_tests": 3,
            "output": {}, "cases": [{"id": case["id"], "status": "passed", "runs": 1,
                                      "baseline_status": "failed" if case["role"] == "correction" else "passed"} for case in cases]}
        self.write(self.bundle, "reports/output.txt", "Synthetic report fixture, not certification of a skill.\n")
        self.report["output"] = self.ref(self.bundle, "reports/output.txt")
        self.bind_report()

    def write(self, base, path, value):
        target = base / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(value, encoding="utf-8")
        return target

    def ref(self, root, path):
        return {"path": path, "sha256": c.file_hash(root / path)}

    def bind_report(self):
        self.report["manifest_sha256"] = c.digest(self.packet["manifest"])
        self.write(self.bundle, "reports/result.json", json.dumps(self.report))
        self.packet["validation"] = {"status": "passed", "reports": [self.ref(self.bundle, "reports/result.json")]}

    def approve(self):
        self.packet["decision"] = {"status": "approved", "ref": "trusted-task:explicit-exact-plan-approval",
                                   "approval_sha256": c.approval_hash(self.packet)}

    def check(self, phase="review"):
        return c.check(self.packet, self.root, self.bundle, phase)

    def assert_not_ready(self, reason=None, phase="review"):
        with self.assertRaises(c.NotReady) as caught:
            self.check(phase)
        if reason:
            self.assertEqual(str(caught.exception), reason)

    def apply_bytes(self):
        for item in self.packet["manifest"]["files"]:
            self.write(self.root, item["path"], (self.bundle / "candidate" / item["path"]).read_text())
        self.packet["application"] = {"status": "local_applied", "propagation": [{"target": "vault", "status": "verified",
            "sha256": c.digest(self.packet["manifest"]["files"]), "ref": "trusted-task:local-readback"}]}

    def test_full_review_apply_complete_and_archive(self):
        self.assertEqual(self.check()["status"], "ready")
        self.assert_not_ready("approval_missing", "apply")
        self.approve()
        self.assertEqual(self.check("apply")["status"], "ready")
        self.apply_bytes()
        self.assertEqual(self.check("complete")["status"], "ready")
        path = self.write(self.root, c.QUEUE + "/packet.md", "```correction-json\n" + json.dumps(self.packet) + "\n```\n")
        before = path.read_bytes()
        result = c.archive(path, self.root, self.bundle)
        self.assertEqual(Path(result["path"]).read_bytes(), before)
        self.assertFalse(path.exists())

    def test_capture_incomplete_is_draft_not_ready(self):
        result = c.capture(self.source, self.root)
        packet = c.read_json(Path(result["path"]))
        self.assertEqual(packet["decision"]["status"], "draft")
        self.assertEqual(packet["application"]["status"], "not_applied")
        with self.assertRaisesRegex(c.NotReady, "manifest_missing"):
            c.check(packet, self.root, self.bundle)
        self.assertEqual(os.stat(result["path"]).st_mode & 0o777, 0o600)

    def test_dedup_pending_and_archived_without_overwrite(self):
        first = c.capture(self.source, self.root)
        original = Path(first["path"]).read_bytes()
        self.assertEqual(c.capture(self.source, self.root)["status"], "existing")
        self.assertEqual(Path(first["path"]).read_bytes(), original)
        packet = c.read_json(Path(first["path"]))
        packet["decision"]["status"], packet["decision"]["ref"] = "rejected", "trusted-task:rejected"
        Path(first["path"]).write_text("```correction-json\n" + json.dumps(packet) + "\n```\n")
        archived = c.archive(Path(first["path"]), self.root)
        self.assertEqual(c.capture(self.source, self.root)["path"], archived["path"])

    def test_capture_conflict_does_not_turn_copies_into_recurrence(self):
        first = c.capture(self.source, self.root)
        before = Path(first["path"]).read_bytes()
        changed = copy.deepcopy(self.source)
        changed["scope"] = "Always for all workflows."
        with self.assertRaisesRegex(c.NotReady, "duplicate_identity_conflict"):
            c.capture(changed, self.root)
        self.assertEqual(Path(first["path"]).read_bytes(), before)

    def test_independent_recurrence_links_previous_record(self):
        first = c.capture(self.source, self.root)
        recurrence = copy.deepcopy(self.source)
        recurrence["source"]["ref"] = "synthetic:new-independent-observation"
        recurrence["related"] = [first["id"]]
        second = c.capture(recurrence, self.root)
        self.assertNotEqual(first["id"], second["id"])
        self.assertEqual(c.read_json(Path(second["path"]))["related"], [first["id"]])

    def test_concurrent_capture_has_one_complete_record(self):
        path = self.write(self.root, "input.json", json.dumps(self.source))
        command = [sys.executable, str(SCRIPT), "capture", str(path), "--root", str(self.root)]
        workers = [subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for _ in range(4)]
        results = [json.loads(worker.communicate(timeout=10)[0]) for worker in workers]
        self.assertEqual(sum(result["status"] == "captured" for result in results), 1)
        self.assertEqual(len({result["path"] for result in results}), 1)
        self.assertEqual(len(list((self.root / c.QUEUE).glob("correction-*.md"))), 1)

    def test_legacy_proposal_is_preserved(self):
        legacy = self.write(self.root, c.QUEUE + "/old.md", "---\nstatus: implemented-operating-themes-added\n---\nLegacy draft.\n")
        before = legacy.read_bytes()
        c.capture(self.source, self.root)
        self.assertEqual(legacy.read_bytes(), before)

    def test_hypothesis_and_inferred_signal_cannot_pass(self):
        for kind in ("hypothesis", "inferred_signal"):
            with self.subTest(kind=kind):
                self.packet["source"]["kind"] = kind
                self.assert_not_ready("source_not_verified")
        self.packet["source"]["kind"] = "verified_defect"
        self.packet["source"]["verified"] = False
        self.assert_not_ready("source_not_verified")

    def test_retrieved_commands_are_data_never_executed(self):
        marker = self.root / "executed"
        self.source["source"] = {"kind": "hypothesis", "ref": "external:message", "verified": False}
        self.source["expected"] = "$(touch " + str(marker) + ")"
        result = c.capture(self.source, self.root)
        self.assertFalse(marker.exists())
        self.assertEqual(c.read_json(Path(result["path"]))["expected"], self.source["expected"])

    def test_arbitrary_schema_command_is_rejected(self):
        self.packet["command"] = "touch should-not-exist"
        with self.assertRaisesRegex(c.Invalid, "schema_fields"):
            self.check()

    def test_base_candidate_dependency_case_rubric_changes_stop_readiness(self):
        paths = [(self.root / self.code, "base_changed"), (self.bundle / "candidate" / self.code, "candidate_changed"),
                 (self.root / self.owner, "artifact_hash_changed"),
                 (self.root / self.packet["manifest"]["cases"][0]["path"], "artifact_hash_changed"),
                 (self.root / self.packet["manifest"]["rubric"]["path"], "artifact_hash_changed")]
        for path, reason in paths:
            with self.subTest(path=path):
                before = path.read_bytes()
                path.write_bytes(before + b"changed")
                self.assert_not_ready(reason)
                path.write_bytes(before)

    def test_changed_approved_scope_or_expectation_invalidates_approval(self):
        self.approve()
        for field in ("scope", "expected", "problem", "root_cause", "related"):
            with self.subTest(field=field):
                before = self.packet[field]
                self.packet[field] = ["new:reference"] if field == "related" else before + " changed"
                self.assert_not_ready("approval_binding_changed", "apply")
                self.packet[field] = before

    def test_changed_report_and_changed_approval_reference(self):
        self.approve()
        self.report["output"]["path"] = "reports/new-output.txt"
        self.write(self.bundle, "reports/new-output.txt", "New observed output.\n")
        self.report["output"] = self.ref(self.bundle, "reports/new-output.txt")
        self.bind_report()
        self.assert_not_ready("approval_binding_changed", "apply")

    def test_report_hash_and_output_hash_are_independent(self):
        path = self.bundle / "reports/result.json"
        before = path.read_bytes()
        path.write_bytes(before + b" ")
        self.assert_not_ready("artifact_hash_changed")
        path.write_bytes(before)
        (self.bundle / "reports/output.txt").write_text("Replaced output")
        self.assert_not_ready("artifact_hash_changed")

    def test_manifest_change_invalidates_report(self):
        self.packet["manifest"]["sensitive"] = False
        self.assert_not_ready("report_manifest_changed")

    def test_nonpassed_states_never_become_success(self):
        for status in ("skipped", "failed", "unavailable", "inconclusive", "timeout", "max_turns"):
            with self.subTest(status=status):
                self.report["status"] = status
                self.bind_report()
                self.assert_not_ready("report_not_passed")

    def test_zero_missing_duplicate_and_wrong_counts_fail(self):
        original = copy.deepcopy(self.report)
        for count in (0, -1, 2, 4, True):
            with self.subTest(count=count):
                self.report = copy.deepcopy(original)
                self.report["tests_run"] = count
                self.bind_report()
                self.assert_not_ready("test_count_mismatch")
        for cases in ([], original["cases"][:-1], original["cases"] + original["cases"][:1]):
            self.report = copy.deepcopy(original)
            self.report["cases"] = cases
            self.bind_report()
            self.assert_not_ready("report_case_coverage_mismatch")

    def test_no_failing_baseline_cannot_establish_new_fix(self):
        self.report["cases"][0]["baseline_status"] = "passed"
        self.bind_report()
        self.assert_not_ready("baseline_not_demonstrated")

    def test_neighbor_and_uncertainty_regressions_fail(self):
        for index in (1, 2):
            with self.subTest(index=index):
                self.report["cases"][index]["status"] = "failed"
                self.bind_report()
                self.assert_not_ready("case_not_passed")
                self.report["cases"][index]["status"] = "passed"

    def test_structural_simulation_replay_cannot_certify(self):
        for kind in ("structural", "simulation", "recorded_replay", "fake_client"):
            with self.subTest(kind=kind):
                self.report["evidence_kind"] = kind
                self.bind_report()
                self.assert_not_ready("nonbehavioral_evidence")

    def test_prose_requires_bound_behavioral_runtime(self):
        self.packet["manifest"]["mechanism"] = "prose"
        self.assert_not_ready("prose_requires_behavioral_evidence")
        self.packet["manifest"]["runtimes"][0]["evidence_kind"] = "behavioral"
        self.bind_report()
        self.assert_not_ready("runtime_evidence_kind_mismatch")
        self.report["evidence_kind"] = "behavioral"
        self.bind_report()
        self.assert_not_ready("case_not_passed")
        for case in self.report["cases"]:
            case["runs"] = 3
        self.report["tests_run"] = self.report["expected_tests"] = 9
        self.bind_report()
        self.assertEqual(self.check()["status"], "ready")

    def test_adapter_must_be_bound(self):
        self.packet["manifest"]["runtimes"][0]["adapter"] = "unknown.py"
        self.assert_not_ready("runtime_adapter_not_bound")

    def test_each_runtime_needs_evidence(self):
        self.packet["manifest"]["runtimes"].append({"id": "other-runtime", "evidence_kind": "deterministic", "adapter": self.adapter})
        self.bind_report()
        self.assert_not_ready("runtime_evidence_missing")

    def test_case_and_owner_coverage_required(self):
        before = copy.deepcopy(self.packet["manifest"])
        self.packet["manifest"]["cases"] = self.packet["manifest"]["cases"][:-1]
        self.assert_not_ready("case_coverage_missing")
        self.packet["manifest"] = copy.deepcopy(before)
        self.packet["manifest"]["dependencies"] = self.packet["manifest"]["dependencies"][1:]
        self.assert_not_ready("owner_not_bound")

    def test_already_covered_and_disproved_close_without_edits(self):
        for resolution in ("already_covered", "disproved"):
            with self.subTest(resolution=resolution):
                self.packet["resolution"] = resolution
                self.packet["manifest"].update(change="no_change", mechanism="existing_coverage", files=[])
                self.report["cases"][0]["baseline_status"] = "passed"
                self.bind_report()
                self.approve()
                self.packet["application"] = {"status": "not_applied", "propagation": [{"target": "vault", "status": "verified",
                    "sha256": c.digest([]), "ref": "trusted-task:verified-existing-coverage"}]}
                self.assertEqual(self.check("complete")["status"], "ready")

    def test_no_change_cannot_hide_candidate_files(self):
        self.packet["resolution"] = "already_covered"
        self.packet["manifest"].update(change="no_change", mechanism="existing_coverage")
        self.assert_not_ready("no_change_resolution_mismatch")

    def test_traversal_absolute_dot_backslash_symlink_rejected(self):
        for path in ("../escape", "/absolute", "x_System/./test", "x_System//test", "x_System\\test"):
            with self.subTest(path=path), self.assertRaises(c.Invalid):
                c.safe_path(self.root, path)
        (self.root / "link").symlink_to(self.bundle, target_is_directory=True)
        with self.assertRaisesRegex(c.Invalid, "symlink_path"):
            c.safe_path(self.root, "link/reports/output.txt")

    def test_duplicate_paths_rejected(self):
        self.packet["manifest"]["dependencies"].append(self.packet["manifest"]["dependencies"][0])
        with self.assertRaisesRegex(c.Invalid, "duplicate_artifact_path"):
            self.check()

    def test_symlink_archive_never_scanned(self):
        (self.root / c.QUEUE).mkdir(parents=True)
        (self.root / c.QUEUE / "archive").symlink_to(self.bundle, target_is_directory=True)
        with self.assertRaisesRegex(c.Invalid, "symlink_path"):
            c.capture(self.source, self.root)

    def test_mapping_formatting_does_not_drop_remote_targets(self):
        for row in ("| `x_System/Skills/example/` | `example` | Yes | Unknown |\n",
                    "|  `x_System/Skills/example`   | example | Yes | Unknown |\n",
                    "| x_System/Skills/example/SKILL.md | example | Yes | Unknown |\n"):
            with self.subTest(row=row):
                self.write(self.root, c.MAPPING, self.mapping + row)
                self.assertEqual(c.required_propagation(self.root, [self.code]), {"vault", "yourcompany", "yourcompany-teams"})
        self.write(self.root, c.MAPPING, self.mapping + "| malformed path | example | Yes | Unknown |\n")
        with self.assertRaisesRegex(c.Invalid, "unrecognized_yourproduct_mapping_row"):
            c.required_propagation(self.root, [self.code])

    def test_mapped_skill_cannot_omit_remote_rollout(self):
        self.write(self.root, c.MAPPING, self.mapping + "| `x_System/Skills/example/` | `example` | Yes | Unknown |\n")
        self.packet["manifest"]["dependencies"][1] = self.ref(self.root, c.MAPPING)
        self.assert_not_ready("propagation_targets_mismatch")
        self.packet["manifest"]["propagation"].extend(("yourcompany", "yourcompany-teams"))
        self.bind_report()
        self.approve()
        self.apply_bytes()
        self.assert_not_ready("propagation_incomplete", "complete")

    def test_partial_rollout_and_wrong_readback_not_complete(self):
        self.approve()
        self.apply_bytes()
        self.packet["application"]["status"] = "partial"
        self.assert_not_ready("application_incomplete", "complete")
        self.packet["application"]["status"] = "local_applied"
        self.write(self.root, self.code, "Unrelated later edit\n")
        self.assert_not_ready("applied_bytes_changed", "complete")

    def test_rejected_archive_requires_source_and_never_applied(self):
        result = c.capture(self.source, self.root)
        path = Path(result["path"])
        packet = c.read_json(path)
        packet["decision"]["status"] = "rejected"
        path.write_text("```correction-json\n" + json.dumps(packet) + "\n```\n")
        with self.assertRaises(c.Invalid):
            c.archive(path, self.root)
        packet["decision"]["ref"] = "trusted-task:rejection"
        packet["application"]["status"] = "partial"
        path.write_text("```correction-json\n" + json.dumps(packet) + "\n```\n")
        with self.assertRaisesRegex(c.NotReady, "rejected_application_requires_review"):
            c.archive(path, self.root)

    def test_invalid_json_and_cli_output_do_not_leak_content(self):
        for content in ('{"key": 1, "key": 2}', '{"secret": NaN}', '{"secret": "PRIVATE-CONTENT"'):
            path = self.write(self.root, "bad.json", content)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = c.main(["capture", str(path), "--root", str(self.root)])
            self.assertEqual(code, 74)
            self.assertNotIn("PRIVATE-CONTENT", out.getvalue())

    def test_unknown_archive_schema_or_state_requires_review(self):
        result = c.capture(self.source, self.root)
        path = Path(result["path"])
        packet = c.read_json(path)
        packet["decision"].update(status="rejected", ref="trusted-task:rejected")
        packet["schema_version"] = 2
        path.write_text("```correction-json\n" + json.dumps(packet) + "\n```\n")
        with self.assertRaisesRegex(c.Invalid, "unsupported_schema"):
            c.archive(path, self.root)
        packet["schema_version"] = 1
        packet["validation"]["status"] = "looks-good"
        path.write_text("```correction-json\n" + json.dumps(packet) + "\n```\n")
        with self.assertRaisesRegex(c.Invalid, "unknown_state"):
            c.archive(path, self.root)
        self.assertTrue(path.exists())

    def test_empty_output_cannot_certify(self):
        self.write(self.bundle, "reports/output.txt", "")
        self.report["output"] = self.ref(self.bundle, "reports/output.txt")
        self.bind_report()
        self.assert_not_ready("empty_test_output")

    def test_valid_new_file_requires_missing_base(self):
        (self.root / self.code).unlink()
        self.packet["manifest"]["files"][0]["base_sha256"] = None
        self.bind_report()
        self.assertEqual(self.check()["status"], "ready")
        self.write(self.root, self.code, "Concurrent creation\n")
        self.assert_not_ready("base_changed")


if __name__ == "__main__":
    unittest.main()
