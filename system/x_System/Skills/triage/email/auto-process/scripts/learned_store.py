"""Versioned learned-store writes and offline, pre-activation regression gates.

Only reviewed Python gates execute. Mailbox observations are not approval. This
module never calls Gmail, a model, or a credential helper.
"""
from __future__ import annotations

import copy
import fcntl
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import types
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path

SCHEMA = 1
CODE_FILES = (
    "scripts/run-auto-process.py", "scripts/learn-from-archives.py",
    "scripts/learned_store.py", "scripts/deception_signals.py",
    "scripts/external_obligation_state.py", "scripts/obligation_reconciliation.py",
    "scripts/reply_owed.py", "scripts/google_route.py",
    "tests/test_classifier.py", "tests/test_named_regression.py",
)
FIXTURE_FILES = (
    "tests/fixtures/golden_inbox_2026-06-20.json",
    "tests/fixtures/golden_regression_named.json",
)
GATES = ("test_classifier.py", "test_named_regression.py")


class StoreConflict(RuntimeError):
    """The caller must reload and, for a promotion, repeat validation."""


class ValidationUnavailable(RuntimeError):
    pass


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def json_bytes(value) -> bytes:
    return (json.dumps(value, sort_keys=True, ensure_ascii=True, indent=2,
                       allow_nan=False) + "\n").encode("utf-8")


def value_hash(value) -> str:
    return digest(json_bytes(value))


def _canonical(value):
    if isinstance(value, types.CodeType):
        return {name: _canonical(getattr(value, name, b"")) for name in (
            "co_code", "co_consts", "co_names", "co_varnames", "co_freevars",
            "co_cellvars", "co_argcount", "co_posonlyargcount", "co_kwonlyargcount",
            "co_flags", "co_exceptiontable")}
    if isinstance(value, bytes):
        return ["bytes", value.hex()]
    if isinstance(value, slice):
        return ["slice", _canonical(value.start), _canonical(value.stop), _canonical(value.step)]
    if isinstance(value, complex):
        return ["complex", value.real, value.imag]
    if isinstance(value, types.BuiltinFunctionType):
        return ["builtin", value.__module__, value.__qualname__]
    if value is Ellipsis:
        return ["ellipsis"]
    if isinstance(value, dict):
        return {str(k): _canonical(v) for k, v in sorted(value.items(), key=lambda x: str(x[0]))}
    if isinstance(value, (set, frozenset)):
        return sorted((_canonical(v) for v in value), key=lambda x: json.dumps(x, sort_keys=True))
    if isinstance(value, (tuple, list)):
        return [_canonical(v) for v in value]
    if isinstance(value, re.Pattern):
        return ["regex", value.pattern, value.flags]
    if value is None or isinstance(value, (str, bool, int, float)):
        return value
    raise TypeError("unsupported fingerprint input")


def input_hash(compiled, eyes_on) -> str:
    return value_hash({"compiled": _canonical(compiled), "eyes_on": _canonical(eyes_on)})


@lru_cache(maxsize=512)
def _code_hash(code):
    # Code objects are immutable. Replacing a function's code gets a fresh key;
    # mutable defaults, constants and actual call inputs remain freshly checked.
    return value_hash(_canonical(code))


def _class_shape(cls):
    """Loaded field order/defaults and method bodies are part of the contract."""
    methods = {}
    for name, member in sorted(vars(cls).items()):
        functions = []
        if isinstance(member, (staticmethod, classmethod)):
            functions = [member.__func__]
        elif isinstance(member, property):
            functions = [f for f in (member.fget, member.fset, member.fdel) if f]
        elif isinstance(member, types.FunctionType):
            functions = [member]
        if functions:
            methods[name] = [{"code": _code_hash(fn.__code__),
                              "defaults": _canonical(fn.__defaults__),
                              "kwdefaults": _canonical(fn.__kwdefaults__)} for fn in functions]
    return {"fields": list(getattr(cls, "_fields", ())),
            "defaults": _canonical(getattr(cls, "_field_defaults", {})),
            "new_defaults": _canonical(getattr(cls.__new__, "__defaults__", None)),
            "annotations": {k: str(v) for k, v in sorted(getattr(cls, "__annotations__", {}).items())},
            "bases": [base.__module__ + "." + base.__qualname__ for base in cls.__bases__],
            "methods": methods}


def runtime_hash(namespace) -> str:
    """Fingerprint loaded functions and policy constants, not a later disk read.

    This binds an old running consumer to the same immutable code/rules/allowlist
    inputs that passed evaluation even if files are replaced during that run.
    """
    result = {"python": list(sys.version_info[:3]), "implementation": sys.implementation.name}
    spaces = [("runner", namespace)]
    for name in ("deception_signals", "external_obligation_state", "obligation_reconciliation"):
        module = namespace.get(name)
        if isinstance(module, types.ModuleType):
            spaces.append((name, vars(module)))
    for label, space in spaces:
        # Runtime I/O caches and the test adapter are not classifier policy.
        # Follow global references from the two pure decision entry points.
        reachable = set()
        pending = [space[name].__code__ for name in ("classify_record", "phase2_tier")
                   if isinstance(space.get(name), types.FunctionType)]
        if label != "runner":
            pending = [v.__code__ for v in space.values() if isinstance(v, types.FunctionType)
                       and v.__globals__ is space]
        while pending:
            code = pending.pop()
            pending.extend(c for c in code.co_consts if isinstance(c, types.CodeType))
            for name in code.co_names:
                if name in reachable:
                    continue
                reachable.add(name)
                value = space.get(name)
                if isinstance(value, types.FunctionType) and value.__globals__ is space:
                    pending.append(value.__code__)
        values = {}
        for name, value in sorted(space.items()):
            if isinstance(value, types.FunctionType) and value.__globals__ is space:
                values[name] = {"code": _code_hash(value.__code__),
                                "defaults": _canonical(value.__defaults__),
                                "kwdefaults": _canonical(value.__kwdefaults__)}
            elif isinstance(value, type) and value.__module__ == space.get("__name__"):
                values[name] = _class_shape(value)
            elif name.isupper() and name in reachable:
                try:
                    values[name] = _canonical(value)
                except TypeError:
                    pass  # Paths and runtime modules are not classifier policy.
        result[label] = values
    return value_hash(result)


class StoreSnapshot(dict):
    """Plain JSON content with a nonserialized compare-and-swap revision."""
    def __init__(self, content, path, base_hash):
        super().__init__(content)
        self.path = Path(path)
        self.base_hash = base_hash
        self.base_content = copy.deepcopy(content)


def read_store(path: Path) -> StoreSnapshot:
    path = Path(path)
    try:
        data = path.read_bytes()
    except FileNotFoundError:
        data = None
    content = json.loads(data) if data is not None else {
        "archive": {}, "proposed": {}, "demoted": {}, "last_scan": None}
    if not isinstance(content, dict):
        raise ValueError("invalid learned store")
    for pool in ("archive", "proposed", "demoted", "gate_blocked"):
        if not isinstance(content.setdefault(pool, {}), dict):
            raise ValueError("invalid learned store pool")
    return StoreSnapshot(content, path, digest(data) if data is not None else None)


@contextmanager
def writer_lock(path: Path, timeout: float = 2.0):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(str(path.with_suffix(path.suffix + ".lock")), os.O_CREAT | os.O_RDWR, 0o600)
    deadline = time.monotonic() + timeout
    try:
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    raise StoreConflict("learned store writer busy")
                time.sleep(0.02)
        yield
    finally:
        os.close(fd)


def atomic_write(path: Path, data: bytes):
    """Unique same-directory temporary, fsync content, rename, fsync directory."""
    fd, name = tempfile.mkstemp(prefix="." + path.name + ".", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
        directory = os.open(str(path.parent), os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        try:
            os.unlink(name)
        except FileNotFoundError:
            pass


def save_store(store: StoreSnapshot, *, validated=None):
    if not isinstance(store, StoreSnapshot):
        raise StoreConflict("save requires a freshly loaded store revision")
    with writer_lock(store.path):
        current = read_store(store.path)
        if current.base_hash != store.base_hash:
            raise StoreConflict("learned store changed; reload and retest")
        changed = {key for key, meta in store.get("archive", {}).items()
                   if current.get("archive", {}).get(key) != meta}
        if changed:
            if not isinstance(validated, Evaluation) or not validated.passed:
                raise StoreConflict("archive additions require staged validation")
            if validated.content_hash != value_hash(_without_validation(store)):
                raise StoreConflict("candidate changed after validation")
            for key in changed:
                meta = store["archive"][key]
                if not isinstance(meta, dict) or meta.get("validation") != validated.binding(key, meta.get("section")):
                    raise StoreConflict("new archive entry is missing its exact validation binding")
            if not validated.dependencies_current():
                raise StoreConflict("gate dependency changed; retest")
        data = json_bytes(dict(store))
        atomic_write(store.path, data)
        store.base_hash = digest(data)
        store.base_content = copy.deepcopy(dict(store))


def _without_validation(store):
    content = copy.deepcopy(dict(store))
    for meta in content.get("archive", {}).values():
        if isinstance(meta, dict):
            meta.pop("validation", None)
    return content


def dependency_bytes(skill: Path, rules: Path, state: Path) -> dict:
    """Freeze only the state projection consulted by these deterministic gates."""
    data = {name: (skill / name).read_bytes() for name in CODE_FILES + FIXTURE_FILES}
    data["rules.md"] = Path(rules).read_bytes()
    state_value = json.loads(Path(state).read_bytes())
    eyes = state_value.get("auto_process_allowlist_eyes_on")
    if not isinstance(eyes, list) or not all(isinstance(x, str) for x in eyes):
        raise ValidationUnavailable("eyes-on input unavailable")
    data["state.json"] = json_bytes({"auto_process_allowlist_eyes_on": eyes})
    return data


def expected_counts(data):
    golden = json.loads(data[FIXTURE_FILES[0]])["fixtures"]
    named = json.loads(data[FIXTURE_FILES[1]])["fixtures"]
    counts = {
        "golden_total": len(golden),
        "golden_protected": sum(f["expected_section"] in {"Important", "Personal", "Awaiting Signature"}
                                for f in golden),
        "named_total": len(named),
        "leave_total": sum(f["expected_disposition"] == "LEAVE" for f in named),
        "keep_protect_total": sum(f["expected_disposition"] == "KEEP" and bool(f.get("floor_protectable")) for f in named),
        "keep_judge_total": sum(f["expected_disposition"] == "KEEP" and not f.get("floor_protectable") for f in named),
    }
    if not all(isinstance(n, int) and n > 0 for n in counts.values()):
        raise ValidationUnavailable("empty required regression category")
    for fixtures in (golden, named):
        ids = [str(f["id"]) for f in fixtures]
        if len(ids) != len(set(ids)):
            raise ValidationUnavailable("duplicate regression case")
    if any(f["expected_disposition"] not in {"KEEP", "LEAVE"} for f in named):
        raise ValidationUnavailable("invalid regression expectation")
    return counts


class GateSnapshot:
    """Explicit adapter. Gate loaders read verified snapshot bytes, never live data."""
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.manifest = json.loads((self.root / "manifest.json").read_bytes())
        self.loaded = {}
        required = set(CODE_FILES + FIXTURE_FILES) | {"rules.md", "state.json", "store.json"}
        if self.manifest.get("schema") != SCHEMA or set(self.manifest.get("hashes", {})) != required:
            raise ValidationUnavailable("invalid snapshot manifest")
        self.data = {name: (self.root / name).read_bytes() for name in required}
        if any(digest(data) != self.manifest["hashes"][name] for name, data in self.data.items()):
            raise ValidationUnavailable("snapshot changed")
        if expected_counts(self.data) != self.manifest.get("expected"):
            raise ValidationUnavailable("snapshot expectation changed")

    def read(self, name):
        data = self.data[name]
        self.loaded[name] = digest(data)
        return data

    def proof(self, namespace, compiled, eyes_on):
        required = {"rules.md", "state.json", "store.json"}
        if not required <= self.loaded.keys():
            raise ValidationUnavailable("production loader did not read every candidate input")
        return {"schema": SCHEMA, "hashes": self.manifest["hashes"],
                "loaded": dict(self.loaded), "runtime": runtime_hash(namespace),
                "inputs": input_hash(compiled, eyes_on),
                "store": self.manifest["hashes"]["store.json"]}


def guard_offline(root):
    """Python API guard for reviewed fixed gates, not an OS sandbox.

    Called in a disposable gate subprocess before importing the runner. Never
    execute arbitrary correction-supplied code through this adapter.
    """
    root = Path(root).resolve()
    libraries = [Path(sys.base_prefix).resolve(), Path(sys.prefix).resolve()]
    def inside(path, directory):
        return path == directory or directory in path.parents
    def deny_external(event, args):
        if event.startswith("socket.") or event in {"subprocess.Popen", "os.system", "os.posix_spawn"}:
            raise ValidationUnavailable("offline gate attempted external operation")
        if event == "open" and args and isinstance(args[0], (str, bytes, os.PathLike)):
            path = Path(os.fsdecode(args[0])).resolve()
            mode = args[1] if len(args) > 1 else None
            flags = args[2] if len(args) > 2 else 0
            writes = (isinstance(mode, str) and any(m in mode for m in "wax+")) or (
                isinstance(flags, int) and flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC))
            if not inside(path, root) and (writes or not any(inside(path, p) for p in libraries)):
                raise ValidationUnavailable("offline gate attempted access outside snapshot")
        if event in {"os.remove", "os.rmdir", "os.mkdir", "os.rename", "os.link", "os.symlink",
                     "os.chmod", "os.chown", "os.truncate", "os.utime", "os.chdir"}:
            paths = args[:2] if event in {"os.rename", "os.link", "os.symlink"} else args[:1]
            for value in paths:
                if isinstance(value, (str, bytes, os.PathLike)) and not inside(Path(os.fsdecode(value)).resolve(), root):
                    raise ValidationUnavailable("offline gate attempted mutation outside snapshot")
    sys.addaudithook(deny_external)


def install_gate_snapshot(module, root):
    snapshot = GateSnapshot(root)
    if Path(module.__file__).resolve() != snapshot.root / "scripts/run-auto-process.py":
        raise ValidationUnavailable("gate loaded the live runner instead of snapshot")
    module._LEARNING_SNAPSHOT = snapshot
    return snapshot


class Evaluation:
    def __init__(self, skill, rules, state, candidate):
        self.skill, self.rules, self.state = Path(skill), Path(rules), Path(state)
        self.content_hash = value_hash(_without_validation(candidate))
        self.passed = False
        self.status = "unavailable"
        self.reason = "gate unavailable"
        self.hashes = {}
        self.results = {}
        self.proof = None

    def dependencies_current(self):
        try:
            return {name: digest(data) for name, data in dependency_bytes(
                self.skill, self.rules, self.state).items()} == self.hashes
        except Exception:
            return False

    def binding(self, key, section):
        if not self.passed:
            raise ValidationUnavailable("candidate has no passing proof")
        return {"schema": SCHEMA, "status": "passed", "evidence": "deterministic_routing",
                "entry": value_hash({"key": key, "section": section}),
                "dependencies": self.hashes, "runtime": self.proof["runtime"],
                "inputs": self.proof["inputs"], "candidate": self.proof["store"],
                "gates": self.results}


def evaluate(candidate, *, skill: Path, rules: Path, state: Path, scratch: Path,
             run=subprocess.run, timeout=120) -> Evaluation:
    evaluation = Evaluation(skill, rules, state, candidate)
    try:
        data = dependency_bytes(Path(skill), rules, state)
        counts = expected_counts(data)
        evaluation.hashes = {name: digest(value) for name, value in data.items()}
        data["store.json"] = json_bytes(_without_validation(candidate))
        hashes = {name: digest(value) for name, value in data.items()}
        scratch.mkdir(parents=True, exist_ok=True, mode=0o700)
        with tempfile.TemporaryDirectory(prefix="candidate-", dir=str(scratch)) as directory:
            root = Path(directory)
            for name, value in data.items():
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
                path.write_bytes(value)
                path.chmod(0o400)
            (root / "manifest.json").write_bytes(json_bytes({
                "schema": SCHEMA, "hashes": hashes, "expected": counts}))
            (root / "manifest.json").chmod(0o400)
            env = {"PATH": "", "HOME": str(root / "home"), "PYTHONDONTWRITEBYTECODE": "1",
                   "PYTHONNOUSERSITE": "1", "LC_ALL": "C", "LANG": "C"}
            (root / "home").mkdir(mode=0o700)
            for gate in GATES:
                proc = run([sys.executable, "-I", "-B", str(root / "tests" / gate),
                            "--snapshot", str(root), "--json"],
                           capture_output=True, text=True, timeout=timeout, env=env, cwd=str(root))
                try:
                    result = json.loads(proc.stdout)
                except (ValueError, TypeError):
                    raise ValidationUnavailable("gate result unavailable")
                if not isinstance(result, dict):
                    raise ValidationUnavailable("invalid gate result")
                proof = result.get("snapshot_proof")
                if not isinstance(proof, dict) or proof.get("hashes") != hashes:
                    raise ValidationUnavailable("gate load-hash proof missing")
                for required in ("rules.md", "state.json", "store.json"):
                    if proof.get("loaded", {}).get(required) != hashes[required]:
                        raise ValidationUnavailable("candidate input was not loaded")
                if not proof.get("runtime") or not proof.get("inputs") or proof.get("store") != hashes["store.json"]:
                    raise ValidationUnavailable("gate binding missing")
                if evaluation.proof and any(proof[k] != evaluation.proof[k] for k in ("runtime", "inputs", "store")):
                    raise ValidationUnavailable("gates evaluated different inputs")
                evaluation.proof = proof
                if gate == GATES[0]:
                    actual = {"golden_total": result.get("total"), "golden_protected": result.get("protected_total")}
                    passed = result.get("important_recall") == 1.0 and result.get("invariant_violations") == []
                else:
                    actual = {k: result.get(k) for k in ("leave_total", "keep_protect_total", "keep_judge_total")}
                    actual.update(named_total=len(result.get("results", [])), golden_total=result.get("golden_total"))
                    passed = result.get("passed") is True and result.get("judge_ran") is False
                if any(type(v) is not int or v != counts[k] for k, v in actual.items()):
                    raise ValidationUnavailable("gate case count mismatch")
                evaluation.results[gate] = {"status": "passed" if passed and proc.returncode == 0 else "failed",
                                            "counts": actual}
                if not passed or proc.returncode != 0:
                    evaluation.status, evaluation.reason = "failed", "deterministic regression gate failed"
                    return evaluation
            # Re-read the sealed snapshot, detecting accidental test-time writes.
            GateSnapshot(root)
            if not evaluation.dependencies_current():
                evaluation.reason = "gate dependency changed; retest"
                return evaluation
            evaluation.passed, evaluation.status, evaluation.reason = True, "passed", "both deterministic gates passed"
    except subprocess.TimeoutExpired:
        evaluation.reason = "gate timed out"
    except Exception:
        evaluation.reason = "gate unavailable or invalid evidence"
    return evaluation


class BoundArchive(dict):
    """Dict-compatible loaded data. Validation is checked against actual call inputs."""
    def __init__(self, store, allowed_sections, dependencies=None, staged=False):
        super().__init__()
        self.bindings = {}
        self.legacy_unverified = []
        self.unavailable = []
        for key, meta in store.get("archive", {}).items():
            if not isinstance(key, str) or not isinstance(meta, dict):
                continue
            section = meta.get("section")
            if section not in allowed_sections:
                continue
            binding = meta.get("validation")
            if staged:
                self[key.lower()] = section
            elif binding is None:
                self[key.lower()] = section
                self.legacy_unverified.append(key)
            elif (isinstance(binding, dict) and binding.get("schema") == SCHEMA
                  and binding.get("status") == "passed" and dependencies is not None
                  and binding.get("dependencies") == dependencies
                  and binding.get("entry") == value_hash({"key": key, "section": section})
                  and set(binding.get("gates", {})) == set(GATES)
                  and all(g.get("status") == "passed" for g in binding["gates"].values())):
                self[key.lower()] = section
                self.bindings[key.lower()] = binding
            else:
                self.unavailable.append(key)

    def for_inputs(self, compiled, eyes_on, namespace):
        # Pure in-memory checks preserve classify_record's I/O-free contract.
        if not self.bindings:
            return dict(self)
        try:
            inputs, runtime = input_hash(compiled, eyes_on), runtime_hash(namespace)
        except Exception:
            return {k: v for k, v in self.items() if k not in self.bindings}
        return {key: section for key, section in self.items()
                if key not in self.bindings or (
                    self.bindings[key].get("inputs") == inputs
                    and self.bindings[key].get("runtime") == runtime
                    and self.bindings[key].get("entry") == value_hash({"key": key, "section": section}))}


def load_archive(path, allowed_sections, *, skill, rules, state, snapshot=None):
    try:
        if snapshot is not None:
            return BoundArchive(json.loads(snapshot.read("store.json")), allowed_sections, staged=True)
        store = json.loads(Path(path).read_bytes())
        try:
            dependencies = {name: digest(data) for name, data in dependency_bytes(skill, rules, state).items()}
        except Exception:
            dependencies = None
        return BoundArchive(store, allowed_sections, dependencies)
    except Exception:
        return BoundArchive({}, allowed_sections)
