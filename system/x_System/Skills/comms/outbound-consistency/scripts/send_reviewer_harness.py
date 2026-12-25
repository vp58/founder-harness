#!/usr/bin/env python3
"""Run one test file of any style with no pytest installed (used by send_reviewer.py).

Runs unittest TestCase classes and bare module-level test_* functions that take no
arguments. Script-style files that only test under __main__ are run as __main__.
Exit 0 = all pass, 1 = a failure, 5 = nothing runnable found.
"""
import inspect
import runpy
import sys
import traceback
import unittest
from pathlib import Path


JUDGE_CACHE = Path.home() / ".cache/harness"


def ignore_saved_verdicts() -> None:
    """Every AI judge saves its passes and reuses them for the same text. A golden test that
    reads a saved pass never evaluates the current judge.
    Tests here neither read nor write saved passes."""
    exists, write = Path.exists, Path.write_text

    def saved(p) -> bool:
        return p.suffix == ".json" and JUDGE_CACHE in p.parents and p.parent.name.endswith(("_check", "_judge"))

    Path.exists = lambda p, *a, **k: False if saved(p) else exists(p, *a, **k)
    Path.write_text = lambda p, *a, **k: 0 if saved(p) else write(p, *a, **k)


def main() -> int:
    path = Path(sys.argv[1]).resolve()
    ignore_saved_verdicts()
    sys.path.insert(0, str(path.parent))
    src = path.read_text(errors="replace")
    has_funcs = "\ndef test_" in src
    has_cases = "unittest.TestCase" in src or "TestCase)" in src
    if not has_funcs and not has_cases:
        try:
            runpy.run_path(str(path), run_name="__main__")
        except SystemExit as e:
            return 0 if e.code in (0, None) else 1
        except Exception:  # noqa: BLE001
            traceback.print_exc()
            return 1
        print("ran as script")
        return 0
    try:
        ns = runpy.run_path(str(path), run_name="send_reviewer_harness_target")
    except SystemExit as e:
        return 0 if e.code in (0, None) else 1
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        return 1
    failures, ran, skipped = 0, 0, 0
    loader = unittest.TestLoader()
    suite = unittest.TestSuite()
    for obj in ns.values():
        if inspect.isclass(obj) and issubclass(obj, unittest.TestCase) and obj is not unittest.TestCase:
            suite.addTests(loader.loadTestsFromTestCase(obj))
    if suite.countTestCases():
        res = unittest.TextTestRunner(verbosity=1, stream=sys.stdout).run(suite)
        ran += res.testsRun
        failures += len(res.failures) + len(res.errors)
    for name, fn in list(ns.items()):
        if name.startswith("test_") and inspect.isfunction(fn):
            params = [p for p in inspect.signature(fn).parameters.values() if p.default is p.empty]
            if params:
                skipped += 1
                print(f"SKIP {name}: needs pytest fixtures {[p.name for p in params]}")
                continue
            ran += 1
            try:
                fn()
            except unittest.SkipTest as e:
                print(f"SKIP {name}: {e}")
            except Exception:  # noqa: BLE001
                failures += 1
                print(f"FAIL {name}")
                traceback.print_exc(file=sys.stdout)
    print(f"ran {ran}, failed {failures}, skipped {skipped}")
    if ran == 0:
        return 5
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
