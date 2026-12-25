#!/usr/bin/env python3
"""Offline correction packet consistency checks. No model, shell or network calls.

This is not an approval authenticator. The caller must verify source authority and
actual test execution in the trusted task before relying on an internally
consistent packet. Exit: 0 ready/captured, 3 not ready, 74 malformed/unreadable.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import tempfile
import time

ROOT = Path(__file__).resolve().parents[4]
QUEUE = "x_System/Skills/_drafts"
MAPPING = "Atlas/Reference/YourProduct Workspace Skill Sync.md"
MAX_BYTES = 2_000_000
SHA = re.compile(r"[0-9a-f]{64}\Z")
TOKEN = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,100}\Z")


class Invalid(ValueError):
    pass


class NotReady(ValueError):
    pass


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode()


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def file_hash(path):
    if not path.is_file() or path.stat().st_size > MAX_BYTES:
        raise Invalid("missing_or_oversize_file")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def object_only(value):
    if not isinstance(value, dict):
        raise Invalid("expected_object")
    return value


def keys(value, required, optional=()):
    object_only(value)
    if not set(required) <= value.keys() or value.keys() - set(required) - set(optional):
        raise Invalid("schema_fields")


def nonempty(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 8000 or "\x00" in value:
        raise Invalid("expected_nonempty_text")
    return value


def choice(value, options):
    if not isinstance(value, str) or value not in options:
        raise Invalid("unknown_state")


def sequence(value):
    if not isinstance(value, list) or len(value) > 200:
        raise Invalid("expected_bounded_list")
    return value


def hash_value(value):
    if not isinstance(value, str) or not SHA.fullmatch(value):
        raise Invalid("invalid_sha256")
    return value


def safe_path(root, value):
    nonempty(value)
    path = PurePosixPath(value)
    if path.is_absolute() or "\\" in value or any(p in (".", "..", "") for p in value.split("/")):
        raise Invalid("unsafe_path")
    result = root
    for part in path.parts:
        result = result / part
        if result.is_symlink():
            raise Invalid("symlink_path")
    if not result.resolve().is_relative_to(root.resolve()):
        raise Invalid("unsafe_path")
    return result


def read_json(path):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise Invalid("duplicate_json_key")
            result[key] = value
        return result

    if not path.is_file() or path.is_symlink() or path.stat().st_size > MAX_BYTES:
        raise Invalid("missing_or_oversize_input")
    value = path.read_text(encoding="utf-8")
    if path.suffix == ".md":
        blocks = re.findall(r"^```correction-json\s*\n(.*?)^```\s*$", value, re.M | re.S)
        if len(blocks) != 1:
            raise Invalid("expected_one_correction_block")
        value = blocks[0]
    return object_only(json.loads(value, object_pairs_hook=pairs,
                                  parse_constant=lambda _: (_ for _ in ()).throw(Invalid("nonfinite_json"))))


def identity(packet):
    return "correction-" + digest({"source": packet["source"]["ref"], "owner": packet["owner"]})[:24]


def core(packet, root):
    for field in ("owner", "problem", "expected", "scope", "root_cause"):
        nonempty(packet.get(field))
    owner = packet["owner"]
    if not owner.startswith("x_System/Skills/") or not owner.endswith("/SKILL.md"):
        raise Invalid("invalid_owner")
    if not safe_path(root, owner).is_file():
        raise Invalid("missing_owner")
    source = packet.get("source")
    keys(source, ("kind", "ref", "verified"))
    choice(source["kind"], ("direct_user", "verified_defect", "inferred_signal", "hypothesis"))
    nonempty(source["ref"])
    if type(source["verified"]) is not bool:
        raise Invalid("invalid_source_verification")


def reference(root, ref):
    keys(ref, ("path", "sha256"))
    hash_value(ref["sha256"])
    if file_hash(safe_path(root, ref["path"])) != ref["sha256"]:
        raise NotReady("artifact_hash_changed")


def approval_hash(packet):
    return digest({key: packet[key] for key in (
        "schema_version", "id", "kind", "owner", "source", "problem", "expected",
        "scope", "root_cause", "related", "resolution", "manifest"
    )} | {"reports": packet["validation"]["reports"]})


def unique_paths(items):
    paths = [item["path"] for item in items]
    if len(paths) != len(set(paths)):
        raise Invalid("duplicate_artifact_path")


def required_propagation(root, changed_paths):
    """Where else a changed skill has to be updated. With no list of copies, only here."""
    if not (Path(root) / MAPPING).is_file():      # only an owner who keeps copies of skills elsewhere has this list
        return {"vault"}
    mapping = safe_path(root, MAPPING)
    text = mapping.read_text(encoding="utf-8")
    targets = {"vault"}
    in_table, found = False, False
    for line in text.splitlines():
        cells = [cell.strip().strip("`").strip() for cell in line.strip().strip("|").split("|")]
        if cells[0] == "Vault skill":
            if found or len(cells) != 4 or not all(target in cells[i] for i, target in ((2, "yourcompany"), (3, "yourcompany-teams"))):
                raise Invalid("unrecognized_yourproduct_mapping")
            in_table, found = True, True
            continue
        if not in_table:
            continue
        if not line.strip().startswith("|"):
            in_table = False
            continue
        if all(re.fullmatch(r":?-+:?", cell) for cell in cells):
            continue
        if len(cells) != 4 or not cells[0].startswith("x_System/Skills/") or not cells[1]:
            raise Invalid("unrecognized_yourproduct_mapping_row")
        prefix = cells[0].removesuffix("/SKILL.md").rstrip("/")
        safe_path(root, prefix)
        if any(path.startswith(prefix + "/") for path in changed_paths):
            targets.update(("yourcompany", "yourcompany-teams"))
    if not found:
        raise Invalid("unrecognized_yourproduct_mapping")
    return targets


def check(packet, root, bundle, phase="review"):
    choice(phase, ("review", "apply", "complete"))
    keys(packet, ("schema_version", "id", "kind", "owner", "source", "problem", "expected",
                  "scope", "root_cause", "related", "resolution", "decision", "validation",
                  "application", "manifest"))
    if type(packet["schema_version"]) is not int or packet["schema_version"] != 1 or packet["kind"] != "correction":
        raise Invalid("unsupported_schema")
    core(packet, root)
    if packet["id"] != identity(packet):
        raise Invalid("identity_changed")
    for item in sequence(packet["related"]):
        nonempty(item)
    choice(packet["resolution"], ("fixed", "already_covered", "disproved", "superseded", "unresolved"))
    decision, validation, application = packet["decision"], packet["validation"], packet["application"]
    keys(decision, ("status", "ref", "approval_sha256"))
    keys(validation, ("status", "reports"))
    keys(application, ("status", "propagation"))
    choice(decision["status"], ("draft", "approved", "rejected"))
    choice(validation["status"], ("not_run", "passed", "failed", "unavailable", "inconclusive"))
    choice(application["status"], ("not_applied", "local_applied", "partial", "propagated", "rolled_back"))
    sequence(application["propagation"])
    manifest = packet["manifest"]
    if manifest is None:
        raise NotReady("manifest_missing")
    keys(manifest, ("change", "mechanism", "files", "dependencies", "cases", "rubric", "runtimes", "propagation", "sensitive"))
    choice(manifest["change"], ("behavior", "no_change"))
    choice(manifest["mechanism"], ("code", "prose", "existing_coverage"))
    if type(manifest["sensitive"]) is not bool:
        raise Invalid("invalid_sensitive_scope")
    files, deps, cases = (sequence(manifest[field]) for field in ("files", "dependencies", "cases"))
    for entry in files:
        object_only(entry)
    runtimes, propagation = (sequence(manifest[field]) for field in ("runtimes", "propagation"))
    runtime_ids = []
    for runtime in runtimes:
        keys(runtime, ("id", "evidence_kind", "adapter"))
        runtime_ids.append(runtime["id"])
        choice(runtime["evidence_kind"], ("deterministic", "behavioral"))
        nonempty(runtime["adapter"])
        if manifest["mechanism"] == "prose" and runtime["evidence_kind"] != "behavioral":
            raise NotReady("prose_requires_behavioral_evidence")
    for names in (runtime_ids, propagation):
        if not names or any(not isinstance(name, str) or not TOKEN.fullmatch(name) for name in names) or len(names) != len(set(names)):
            raise Invalid("invalid_targets")
    if manifest["change"] == "behavior":
        if not files or packet["resolution"] != "fixed" or manifest["mechanism"] == "existing_coverage":
            raise NotReady("change_resolution_mismatch")
        if manifest["mechanism"] == "code" and not any(Path(item.get("path", "")).suffix in (".py", ".sh", ".js", ".mjs", ".ts", ".tsx", ".go", ".rs") for item in files):
            raise NotReady("code_surface_missing")
    elif files or packet["resolution"] not in ("already_covered", "disproved") or manifest["mechanism"] != "existing_coverage":
        raise NotReady("no_change_resolution_mismatch")
    all_refs = []
    for entry in files:
        keys(entry, ("path", "base_sha256", "candidate_sha256"))
        target = safe_path(root, entry["path"])
        hash_value(entry["candidate_sha256"])
        if entry["base_sha256"] is not None:
            hash_value(entry["base_sha256"])
        if entry["base_sha256"] == entry["candidate_sha256"]:
            raise Invalid("unchanged_candidate")
        current = file_hash(target) if target.exists() else None
        expected = entry["candidate_sha256"] if phase == "complete" else entry["base_sha256"]
        if current != expected:
            raise NotReady("applied_bytes_changed" if phase == "complete" else "base_changed")
        if file_hash(safe_path(bundle, "candidate/" + entry["path"])) != entry["candidate_sha256"]:
            raise NotReady("candidate_changed")
        all_refs.append(entry)
    for ref in deps:
        reference(root, ref)
        all_refs.append(ref)
    if (Path(root) / MAPPING).is_file() and MAPPING not in [dep["path"] for dep in deps]:
        raise NotReady("yourproduct_mapping_not_bound")
    if any(runtime["adapter"] not in [dep["path"] for dep in deps] for runtime in runtimes):
        raise NotReady("runtime_adapter_not_bound")
    if packet["owner"] not in [entry["path"] for entry in all_refs]:
        raise NotReady("owner_not_bound")
    ids, roles = [], set()
    for case in cases:
        keys(case, ("id", "role", "path", "sha256"))
        if not isinstance(case["id"], str) or not TOKEN.fullmatch(case["id"]):
            raise Invalid("invalid_case_id")
        choice(case["role"], ("correction", "neighbor", "uncertainty"))
        reference(root, {key: case[key] for key in ("path", "sha256")})
        ids.append(case["id"])
        roles.add(case["role"])
        all_refs.append(case)
    if len(ids) != len(set(ids)):
        raise Invalid("duplicate_case_id")
    if not {"correction", "neighbor"} <= roles or (manifest["sensitive"] and "uncertainty" not in roles):
        raise NotReady("case_coverage_missing")
    reference(root, manifest["rubric"])
    all_refs.append(manifest["rubric"])
    unique_paths(all_refs)
    if set(propagation) != required_propagation(root, [entry["path"] for entry in files]):
        raise NotReady("propagation_targets_mismatch")
    manifest_hash = digest(manifest)
    refs = sequence(validation["reports"])
    report_runtimes, report_outputs = [], []
    for ref in refs:
        reference(bundle, ref)
        report = read_json(safe_path(bundle, ref["path"]))
        keys(report, ("schema_version", "manifest_sha256", "evidence_kind", "runtime", "status",
                      "tests_run", "expected_tests", "output", "cases"))
        if type(report["schema_version"]) is not int or report["schema_version"] != 1:
            raise Invalid("unsupported_report_schema")
        if report["manifest_sha256"] != manifest_hash:
            raise NotReady("report_manifest_changed")
        if report["evidence_kind"] not in ("deterministic", "behavioral"):
            raise NotReady("nonbehavioral_evidence")
        nonempty(report["runtime"])
        report_runtimes.append(report["runtime"])
        required = next((runtime for runtime in runtimes if runtime["id"] == report["runtime"]), None)
        if required is None or required["evidence_kind"] != report["evidence_kind"]:
            raise NotReady("runtime_evidence_kind_mismatch")
        if report["status"] != "passed":
            raise NotReady("report_not_passed")
        expected_tests, tests_run = report["expected_tests"], report["tests_run"]
        if type(tests_run) is not int or type(expected_tests) is not int or tests_run <= 0 or tests_run != expected_tests:
            raise NotReady("test_count_mismatch")
        reference(bundle, report["output"])
        if safe_path(bundle, report["output"]["path"]).stat().st_size == 0:
            raise NotReady("empty_test_output")
        report_outputs.append(report["output"])
        found, total_runs = [], 0
        for case in sequence(report["cases"]):
            keys(case, ("id", "status", "runs", "baseline_status"))
            nonempty(case["id"])
            found.append(case["id"])
            runs = 3 if report["evidence_kind"] == "behavioral" else 1
            if case["status"] != "passed" or type(case["runs"]) is not int or case["runs"] != runs:
                raise NotReady("case_not_passed")
            total_runs += runs
            choice(case["baseline_status"], ("passed", "failed", "unavailable", "inconclusive"))
            role = next((item["role"] for item in cases if item["id"] == case["id"]), None)
            baseline = "failed" if packet["resolution"] == "fixed" and role == "correction" else "passed"
            if case["baseline_status"] != baseline:
                raise NotReady("baseline_not_demonstrated")
        if len(found) != len(set(found)) or set(found) != set(ids) or total_runs != tests_run:
            raise NotReady("report_case_coverage_mismatch")
    unique_paths(refs + report_outputs)
    if len(report_runtimes) != len(set(report_runtimes)) or set(report_runtimes) != set(runtime_ids):
        raise NotReady("runtime_evidence_missing")
    if validation["status"] != "passed":
        raise NotReady("validation_not_passed")
    if packet["source"]["kind"] not in ("direct_user", "verified_defect") or not packet["source"]["verified"]:
        raise NotReady("source_not_verified")
    approval = approval_hash(packet)
    if decision["status"] == "rejected":
        raise NotReady("decision_rejected")
    if decision["status"] == "approved":
        nonempty(decision["ref"])
        if decision["approval_sha256"] != approval:
            raise NotReady("approval_binding_changed")
    elif phase != "review":
        raise NotReady("approval_missing")
    if phase in ("review", "apply") and application["status"] != "not_applied":
        raise NotReady("application_already_started")
    if phase == "complete":
        allowed = ("local_applied", "propagated") if manifest["change"] == "behavior" else ("not_applied", "propagated")
        if application["status"] not in allowed:
            raise NotReady("application_incomplete")
        observed = []
        for entry in application["propagation"]:
            keys(entry, ("target", "status", "sha256", "ref"))
            nonempty(entry["target"])
            nonempty(entry["ref"])
            hash_value(entry["sha256"])
            if entry["status"] != "verified":
                raise NotReady("propagation_unverified")
            if entry["target"] == "vault" and entry["sha256"] != digest(files):
                raise NotReady("vault_propagation_changed")
            observed.append(entry["target"])
        if len(observed) != len(set(observed)) or set(observed) != set(propagation):
            raise NotReady("propagation_incomplete")
        if len(propagation) > 1 and application["status"] != "propagated":
            raise NotReady("propagation_incomplete")
    return {"status": "ready", "phase": phase, "manifest_sha256": manifest_hash,
            "approval_sha256": approval, "candidate_bundle_sha256": digest(files)}


def normalize_draft(packet, root):
    keys(packet, ("owner", "source", "problem", "expected", "scope", "root_cause"), ("related",))
    core(packet, root)
    related = sequence(packet.get("related", []))
    for item in related:
        nonempty(item)
    return {"schema_version": 1, "id": identity(packet), "kind": "correction", **packet,
            "related": related, "resolution": "unresolved",
            "decision": {"status": "draft", "ref": None, "approval_sha256": None},
            "validation": {"status": "not_run", "reports": []},
            "application": {"status": "not_applied", "propagation": []}, "manifest": None}


@contextmanager
def queue_lock(root):
    queue = safe_path(root, QUEUE)
    queue.mkdir(parents=True, exist_ok=True)
    lock = safe_path(root, QUEUE + "/.correction.lock")
    fd = os.open(lock, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        deadline = time.monotonic() + 3
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    raise NotReady("queue_busy")
                time.sleep(0.03)
        yield queue
    finally:
        os.close(fd)


def atomic_new(path, content):
    fd, name = tempfile.mkstemp(prefix=".correction-tmp-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.link(name, path)  # exclusive, complete bytes visible in one operation
    finally:
        os.unlink(name)


def capture(packet, root):
    draft = normalize_draft(packet, root)
    with queue_lock(root) as queue:
        archive_dir = safe_path(root, QUEUE + "/archive")
        candidates = list(queue.glob("*.md")) + list(archive_dir.glob("*.md"))
        for path in candidates:
            if path.is_symlink():
                raise Invalid("symlink_queue_record")
            if path.stat().st_size > MAX_BYTES:
                raise Invalid("oversize_queue_record")
            text = path.read_text(encoding="utf-8")
            if "```correction-json" not in text:
                continue  # Legacy new-skill drafts are never normalized or approved.
            existing = read_json(path)
            if existing.get("id") == draft["id"]:
                fields = ("owner", "source", "problem", "expected", "scope", "root_cause", "related")
                if any(existing.get(key) != draft[key] for key in fields):
                    raise NotReady("duplicate_identity_conflict")
                return {"status": "existing", "id": draft["id"], "path": str(path)}
        path = queue / (draft["id"] + ".md")
        content = ("---\nkind: correction\nstatus: draft\n---\n\n# Correction proposal\n\n"
                   "This packet records independent decision, validation and application facts.\n\n"
                   "```correction-json\n" + json.dumps(draft, indent=2, ensure_ascii=False) + "\n```\n")
        atomic_new(path, content.encode())
        return {"status": "captured", "id": draft["id"], "path": str(path)}


def archive(path, root, bundle=None):
    with queue_lock(root) as queue:
        if path.is_symlink() or path.resolve().parent != queue.resolve() or path.suffix != ".md":
            raise Invalid("packet_not_pending")
        packet = read_json(path)
        core(packet, root)
        if type(packet.get("schema_version")) is not int or packet["schema_version"] != 1:
            raise Invalid("unsupported_schema")
        keys(packet.get("decision"), ("status", "ref", "approval_sha256"))
        keys(packet.get("application"), ("status", "propagation"))
        keys(packet.get("validation"), ("status", "reports"))
        choice(packet["validation"]["status"], ("not_run", "passed", "failed", "unavailable", "inconclusive"))
        choice(packet.get("resolution"), ("fixed", "already_covered", "disproved", "superseded", "unresolved"))
        if packet.get("id") != identity(packet) or packet.get("kind") != "correction":
            raise Invalid("invalid_packet_identity")
        if packet.get("decision", {}).get("status") == "rejected":
            nonempty(packet["decision"].get("ref"))
            if packet.get("application", {}).get("status") != "not_applied":
                raise NotReady("rejected_application_requires_review")
        elif bundle is None:
            raise NotReady("archive_evidence_missing")
        else:
            check(packet, root, bundle, "complete")
        target_dir = safe_path(root, QUEUE + "/archive")
        target_dir.mkdir(exist_ok=True)
        target = target_dir / path.name
        if target.exists():
            raise NotReady("archive_target_exists")
        os.link(path, target)
        path.unlink()
        return {"status": "archived", "id": packet["id"], "path": str(target)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("capture", "check", "archive"):
        child = commands.add_parser(name)
        child.add_argument("packet", type=Path)
        child.add_argument("--root", type=Path, default=ROOT)
        if name != "capture":
            child.add_argument("--artifacts", type=Path, required=name == "check")
        if name == "check":
            child.add_argument("--phase", choices=("review", "apply", "complete"), default="review")
    args = parser.parse_args(argv)
    try:
        if not args.root.is_dir() or args.root.is_symlink():
            raise Invalid("invalid_root")
        bundle = getattr(args, "artifacts", None)
        if bundle is not None and (not bundle.is_dir() or bundle.is_symlink()):
            raise Invalid("invalid_artifact_directory")
        if args.command == "capture":
            result = capture(read_json(args.packet), args.root)
        elif args.command == "archive":
            result = archive(args.packet, args.root, bundle)
        else:
            result = check(read_json(args.packet), args.root, bundle, args.phase)
        print(json.dumps(result, sort_keys=True))
        return 0
    except NotReady as exc:
        print(json.dumps({"status": "not_ready", "reason": str(exc)}))
        return 3
    except (Invalid, OSError, ValueError, TypeError, KeyError, RecursionError) as exc:
        print(json.dumps({"status": "invalid", "reason": str(exc) if isinstance(exc, Invalid) else "unreadable_or_malformed_input"}))
        return 74


if __name__ == "__main__":
    raise SystemExit(main())
