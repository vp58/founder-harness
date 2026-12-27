#!/usr/bin/env python3
"""Canonical fail-fast preflight runner with hard 3-round QA circuit breaker and scene-scoped rechecks.

Use a single preflight runner to replace ad-hoc
worker shell loops that can trigger excessive QA
rounds, redundant vision calls and unnecessary temporary image storage.

Features:
  1. Fail-fast tiered execution:
     - Tier 1 (fast deterministic, 0 to 10s): preflight, onscreen_url, ui_variety, tool_icon,
       opener, audio, vertical_layout (9:16 only), legibility, typography, text_clip,
       transitions, number_consistency, alignment. Stops immediately before spending Vision quota.
     - Tier 2 (medium deterministic): motion (10/s), choreography, polish (DOM).
     - Tier 3 (optional --with-vision): design_qa and polish_vision, ONLY when Tiers 1 & 2 pass.
  2. Hard QA circuit breaker (--max-rounds 3, --same-fail-limit 2):
     - Persists round history in --state-file JSON.
     - Refuses to run past max_rounds or after 2 consecutive identical failure signatures
       (exit code 4 = CIRCUIT_BREAKER_TRIPPED) so workers stop thrashing and escalate cleanly.
  3. Scene-scoped recheck (--scene <id> or --window <t0>:<t1>):
     - Captures targeted stills for ONLY the edited scene/window (via listicle-shared/stills.py)
       instead of extracting every frame sample across both aspect ratios.
  4. Scratch PNG cleanup (--clean-scratch <workdir>):
     - Removes bulky temporary PNG dump folders (sp*, rv*, st*, g*h, g*v, pre*) while keeping
       PLAN.md, RESULT.md, *.log, and *.json receipts.

Uses configured runner defaults and never hardcodes models or PIN_AGENT.

Exit codes:
  0 = PASS
  1 = QA findings (fix and retry within circuit breaker budget)
  2 = tool error
  4 = circuit breaker tripped (max rounds or repeated identical failure; stop and escalate)
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
VAULT = HERE.parents[6]
STILLS = VAULT / "videos" / "listicle-shared" / "stills.py"

SCRATCH_DIR_PATTERNS = (
    re.compile(r"^sp\d+[hv]$"),
    re.compile(r"^rv\d+[hv]$"),
    re.compile(r"^st\d+$"),
    re.compile(r"^g\d+[hv]$"),
    re.compile(r"^pre\d+$"),
)


def is_vertical(project: Path) -> bool:
    idx = project / "index.html"
    if not idx.exists():
        return project.name.endswith("-vertical")
    html = idx.read_text(encoding="utf-8", errors="replace")
    mw = re.search(r'data-width="(\d+)"', html)
    mh = re.search(r'data-height="(\d+)"', html)
    if mw and mh:
        return int(mh.group(1)) > int(mw.group(1))
    return project.name.endswith("-vertical")


def scene_window(project: Path, scene_id: str):
    """Resolve (t0, t1) seconds for scene_id from STORYBOARD.md or index.html CUES JSON."""
    sb = project / "STORYBOARD.md"
    if sb.exists():
        rows = []
        for line in sb.read_text(encoding="utf-8", errors="replace").splitlines():
            m = re.match(r"^\|\s*([A-Za-z0-9_-]+)\s*\|\s*([0-9.]+)s\s*\|", line.strip())
            if m:
                rows.append((m.group(1), float(m.group(2))))
        for i, (sid, t0) in enumerate(rows):
            if sid.lower() == scene_id.lower():
                t1 = rows[i + 1][1] if i + 1 < len(rows) else t0 + 18.0
                return round(t0, 2), round(t1, 2)
    idx = project / "index.html"
    if idx.exists():
        html = idx.read_text(encoding="utf-8", errors="replace")
        m = re.search(r'"scenes"\s*:\s*(\[[^\]]+\])', html)
        if m:
            try:
                scenes = json.loads(m.group(1))
                for sc in scenes:
                    if str(sc.get("id", "")).lower() == scene_id.lower():
                        return round(float(sc["t0"]), 2), round(float(sc.get("t1", float(sc["t0"]) + 15.0)), 2)
            except Exception:
                pass
    raise ValueError(f"scene {scene_id!r} not found in {project}")


def parse_window(spec: str):
    parts = spec.split(":")
    if len(parts) != 2:
        raise ValueError(f"window must be t0:t1, got {spec!r}")
    t0, t1 = float(parts[0]), float(parts[1])
    if t1 <= t0:
        raise ValueError(f"window end {t1} must be > start {t0}")
    return round(t0, 2), round(t1, 2)


def load_state(path: Path) -> dict:
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"rounds": [], "tripped": False, "trip_reason": None}


def save_state(path: Path, state: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(state, indent=1) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def failure_signature(failed_gates: list) -> str:
    """Stable hash of which gates failed and their primary defect lines."""
    norm = []
    for g in sorted(failed_gates, key=lambda x: x["gate"]):
        tail = " | ".join(g.get("tail") or [])
        tail = re.sub(r"\d+\.\d+s", "<t>", tail)
        norm.append(f"{g['gate']}:{g['rc']}:{tail[:160]}")
    raw = "\n".join(norm)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:12]


def check_circuit_breaker(state: dict, max_rounds: int, same_fail_limit: int):
    """Return (allowed: bool, reason: str | None) BEFORE starting a new round."""
    rounds = state.get("rounds") or []
    if len(rounds) >= max_rounds:
        return False, f"max QA rounds reached ({len(rounds)}/{max_rounds}); stop thrashing and escalate"
    if same_fail_limit >= 2 and len(rounds) >= same_fail_limit:
        recent = rounds[-same_fail_limit:]
        sigs = [r.get("fail_sig") for r in recent]
        if sigs[0] and all(s == sigs[0] for s in sigs):
            gates = ", ".join(recent[-1].get("failed_gates") or [])
            return False, (
                f"same QA failure signature ({sigs[0]} on {gates}) repeated {same_fail_limit} "
                f"consecutive rounds; stop retrying and escalate"
            )
    return True, None


def cleanup_scratch_dir(workdir: Path) -> dict:
    """List the frame folders a check left in workdir, ask, and remove them after a typed yes. A folder with anything
    but numbered PNG frames in it may be yours, so it is never on the list."""
    found = []
    for child in sorted(workdir.iterdir()) if workdir.is_dir() else []:
        if child.is_symlink() or not child.is_dir() or not any(pat.match(child.name) for pat in SCRATCH_DIR_PATTERNS):
            continue
        inside = list(child.iterdir())
        if inside and all(f.is_file() and not f.is_symlink() and re.fullmatch(r"\D{0,12}\d+\.png", f.name) for f in inside):
            found.append((child, sum(f.stat().st_size for f in inside), inside))
    none = {"removed_dirs": [], "freed_bytes": 0, "listed": [str(d) for d, _, _ in found]}
    if not found:
        return none
    for d, size, n in found:
        print(f"  {d}  ({len(n)} frames, {size / 1e6:.1f} MB)", file=sys.stderr)
    if not sys.stdin.isatty():
        print("Nothing was deleted: run this in a terminal, so you can answer.", file=sys.stderr)
        return none
    print("Delete these frame folders? Type yes to delete, anything else keeps them: ", end="", file=sys.stderr, flush=True)
    if input().strip().lower() != "yes":
        return none
    for d, _, frames in found:
        for f in frames:
            f.unlink(missing_ok=True)
        try:
            d.rmdir()
        except OSError:
            print(f"  {d} holds something new, so the folder stays", file=sys.stderr)
    return {**none, "removed_dirs": [d.name for d, _, _ in found if not d.exists()], "freed_bytes": sum(s for d, s, _ in found if not d.exists())}


def build_tiers(project: Path, tmpdir: Path, run_id: str, with_vision: bool = False):
    py = sys.executable
    p = str(project)
    t = str(tmpdir)
    tier1 = [
        ("preflight", [py, str(HERE / "source_preflight_qa.py"), p, "--json-out", f"{t}/pf-preflight-{run_id}.json"]),
        ("onscreen_url", [py, str(HERE / "onscreen_url_qa.py"), p, "--quiet"]),
        ("ui_variety", [py, str(HERE / "ui_variety_qa.py"), p]),
        ("tool_icon", [py, str(HERE / "tool_icon_qa.py"), p]),
        ("opener", [py, str(HERE / "vo_opener_qa.py"), p]),
        ("audio", [py, str(HERE / "audio_qa.py"), p, "--json-out", f"{t}/pf-audio-{run_id}.json"]),
        ("legibility", [py, str(HERE / "legibility_qa.py"), p, "--json-out", f"{t}/pf-legibility-{run_id}.json"]),
        ("typography", [py, str(HERE / "typography_qa.py"), p, "--json-out", f"{t}/pf-typography-{run_id}.json"]),
        ("text_clip", [py, str(HERE / "text_clip_qa.py"), p, "--json-out", f"{t}/pf-textclip-{run_id}.json"]),
        ("transitions", [py, str(HERE / "transition_qa.py"), p, "--json-out", f"{t}/pf-transitions-{run_id}.json"]),
        ("number_consistency", [py, str(HERE / "number_consistency_qa.py"), p, "--json-out", f"{t}/pf-numbers-{run_id}.json"]),
        ("alignment", [py, str(HERE / "alignment_qa.py"), p, "--json-out", f"{t}/pf-alignment-{run_id}.json"]),
    ]
    if is_vertical(project):
        tier1.insert(0, ("vertical_layout", [py, str(HERE / "vertical_layout_lint.py"), p, "--json-out", f"{t}/pf-vlayout-{run_id}.json"]))

    polish_json = f"{t}/pf-polish-{run_id}.json"
    tier2 = [
        ("motion", [py, str(HERE / "motion_qa_gate.py"), p, "--rate", "10", "--json-out", f"{t}/pf-motion-{run_id}.json", "--quiet"]),
        ("choreography", [py, str(HERE / "choreography_qa.py"), p, "--json-out", f"{t}/pf-choreo-{run_id}.json", "--quiet"]),
        ("polish", [py, str(HERE / "polish_qa.py"), p, "--out-dir", f"{t}/pf-polish-{run_id}", "--json-out", polish_json, "--quiet"]),
    ]

    tier3 = []
    if with_vision:
        tier3 = [
            ("design", [py, str(HERE / "design_qa.py"), p, "--json-out", f"{t}/pf-design-{run_id}.json", "--out-dir", f"{t}/pf-design-{run_id}"]),
            ("vision", [py, str(HERE / "polish_vision.py"), p, "--polish-json", polish_json, "--out-dir", f"{t}/pf-vision-{run_id}", "--json-out", f"{t}/pf-vision-{run_id}.json"]),
        ]
    return [("tier1_fast", tier1), ("tier2_dom", tier2), ("tier3_vision", tier3)]


def run_one(name: str, cmd: list, runner=None):
    t0 = time.time()
    if runner is not None:
        rc, out, err = runner(name, cmd)
    else:
        r = subprocess.run(cmd, capture_output=True, text=True)
        rc, out, err = r.returncode, r.stdout, r.stderr
    lines = (out + "\n" + err).strip().splitlines()
    return {"gate": name, "rc": rc, "secs": round(time.time() - t0, 1), "tail": lines[-5:]}


def capture_window_stills(project: Path, t0: float, t1: float, out_dir: Path, count: int = 6):
    out_dir.mkdir(parents=True, exist_ok=True)
    span = max(0.2, t1 - t0)
    step = span / max(1, count)
    times = [f"{t0 + (i + 0.5) * step:.2f}" for i in range(count)]
    r = subprocess.run([sys.executable, str(STILLS), str(project), str(out_dir)] + times,
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout)[-300:])
    return sorted(str(p) for p in out_dir.glob("*.png"))


def run_preflight(
    project: Path,
    state_file: Path,
    max_rounds: int = 3,
    same_fail_limit: int = 2,
    with_vision: bool = False,
    scene: str = None,
    window: str = None,
    out_dir: Path = None,
    runner=None,
):
    state = load_state(state_file)
    allowed, reason = check_circuit_breaker(state, max_rounds=max_rounds, same_fail_limit=same_fail_limit)
    if not allowed:
        state["tripped"] = True
        state["trip_reason"] = reason
        save_state(state_file, state)
        return 4, {"status": "CIRCUIT_BREAKER_TRIPPED", "reason": reason, "rounds_used": len(state["rounds"])}

    round_num = len(state["rounds"]) + 1
    run_id = f"r{round_num}-{int(time.time())}"
    tmpdir = out_dir or Path(tempfile.mkdtemp(prefix=f"preflight-{project.name}-"))
    tmpdir.mkdir(parents=True, exist_ok=True)

    # Scene-scoped quick recheck: extract only targeted stills for the modified window
    if scene or window:
        t0, t1 = scene_window(project, scene) if scene else parse_window(window)
        stills_dir = tmpdir / f"scene-r{round_num}-{scene or 'win'}"
        stills = capture_window_stills(project, t0, t1, stills_dir)
        # Also run fast Tier 1 deterministic checks to ensure no regressions
        tier1 = build_tiers(project, tmpdir, run_id, with_vision=False)[0][1]
        results = [run_one(name, cmd, runner=runner) for name, cmd in tier1]
        failed = [r for r in results if r["rc"] != 0]
        rec = {
            "round": round_num,
            "at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "mode": f"scene:{scene}" if scene else f"window:{t0}-{t1}",
            "pass": not failed,
            "failed_gates": [r["gate"] for r in failed],
            "fail_sig": failure_signature(failed) if failed else None,
            "stills": stills,
            "results": results,
        }
        state["rounds"].append(rec)
        save_state(state_file, state)
        return (0 if not failed else 1), rec

    tiers = build_tiers(project, tmpdir, run_id, with_vision=with_vision)
    all_results = []
    failed = []
    stopped_after = None
    for tier_name, gates in tiers:
        if not gates:
            continue
        tier_failed = []
        for name, cmd in gates:
            res = run_one(name, cmd, runner=runner)
            all_results.append(res)
            if res["rc"] != 0:
                tier_failed.append(res)
        if tier_failed:
            failed.extend(tier_failed)
            stopped_after = tier_name
            break  # fail-fast: never burn Vision quota when deterministic gates failed

    rec = {
        "round": round_num,
        "at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "mode": "full_vision" if with_vision else "deterministic",
        "pass": not failed,
        "stopped_after": stopped_after,
        "failed_gates": [r["gate"] for r in failed],
        "fail_sig": failure_signature(failed) if failed else None,
        "total_secs": round(sum(r["secs"] for r in all_results), 1),
        "results": all_results,
    }
    state["rounds"].append(rec)
    save_state(state_file, state)
    return (0 if not failed else 1), rec


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project", nargs="?", help="HyperFrames project directory")
    ap.add_argument("--state-file", help="Path to JSON file tracking QA round count and failure signatures")
    ap.add_argument("--max-rounds", type=int, default=3, help="Hard cap on pre-render QA rounds (default 3)")
    ap.add_argument("--same-fail-limit", type=int, default=2, help="Trip circuit breaker after N identical consecutive failures (default 2)")
    ap.add_argument("--with-vision", action="store_true", help="Also run design_qa and polish_vision after deterministic tiers pass")
    ap.add_argument("--scene", help="Scene-scoped recheck (scene id from STORYBOARD.md, e.g. e3 or explainer)")
    ap.add_argument("--window", help="Time-window scoped recheck (start:end seconds, e.g. 42.0:58.0)")
    ap.add_argument("--out-dir", help="Scratch output directory for gate JSON/stills")
    ap.add_argument("--reset", action="store_true", help="Clear circuit breaker state before running")
    ap.add_argument("--clean-scratch", help="List the frame folders in the given job workdir, ask, and delete them after a typed yes")
    a = ap.parse_args()

    if a.clean_scratch:
        res = cleanup_scratch_dir(Path(a.clean_scratch))
        print(json.dumps(res, indent=1))
        return 0

    if not a.project:
        ap.error("project is required unless --clean-scratch is given")
    project = Path(a.project).resolve()
    state_file = Path(a.state_file) if a.state_file else (project / ".preflight-state.json")
    if a.reset and state_file.exists():
        state_file.unlink()

    rc, report = run_preflight(
        project=project,
        state_file=state_file,
        max_rounds=a.max_rounds,
        same_fail_limit=a.same_fail_limit,
        with_vision=a.with_vision,
        scene=a.scene,
        window=a.window,
        out_dir=Path(a.out_dir) if a.out_dir else None,
    )
    print(json.dumps(report, indent=1))
    return rc


if __name__ == "__main__":
    sys.exit(main())
