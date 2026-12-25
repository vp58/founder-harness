#!/usr/bin/env python3
"""Keep this computer's disk from filling up, and say so when it does.

Run it on every computer you use, each on its own schedule. It looks after the computer it runs on and never
reaches another one, so it works the same with one computer or ten. Steps for tools you do not have
(iCloud, uv, the vault search index) are skipped.

What it does on each run. Nothing it removes is the only copy:
  1. iCloud attachments (Mac): above --threshold it hands back downloaded files at or above --evict-min-mb that
     have not changed for --evict-min-age-hours. The file stays in iCloud and downloads again when opened.
     --small-disk does this on every run, for a Mac with little space.
  2. iCloud transfer cache (Mac): removes leftover copies older than --clone-min-age-minutes. Handing a file back
     frees nothing until its copy in this cache is gone too.
  3. Render scratch: removes ~/VideoWork/scratch/<job> folders untouched for --scratch-days. These are working
     files; finished videos live elsewhere. Put a .keep file in a folder to keep it.
  4. Tool caches above --threshold, and the search index's write-ahead log once it passes 1 GB.
  5. Codex chat logs: only if you ask, with --codex-session-days N. Older logs are deleted for good.
  6. Lists large video and audio files saved into the iCloud attachments folder in the last day.
  7. If the disk is still at or above --threshold percent full, sends one alert, at most once per --alert-every-hours.

Usage:
  disk_watchdog.py [--dry-run] [--no-alert] [--threshold 85] [--small-disk] [--codex-session-days 60]
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import network  # noqa: E402

HOME = Path.home()
ICLOUD_ATTACH = HOME / "Library/Mobile Documents/com~apple~CloudDocs/Harness-Attachments"
BIRD_CACHE = HOME / "Library/Caches/CloudKit/com.apple.bird"
VIDEO_WORK = HOME / "VideoWork"
STATE = HOME / ".local/state/harness/disk-watchdog.json"
VAULT = Path(__file__).resolve().parents[2]
SEND = VAULT / "x_System/Scripts/notify.py"
MEDIA_EXT = {".mp4", ".mov", ".m4v", ".webm", ".mkv", ".wav", ".m4a", ".mp3", ".aac", ".prores"}
GB = 1024 ** 3


WALK_ERRORS: list[str] = []


def _walk(top: Path):
    return os.walk(top, onerror=lambda e: WALK_ERRORS.append(f"{type(e).__name__}: {e.filename}"))


def icloud_access(timeout_s: float = 20.0) -> str:
    """'ok', 'missing', 'denied' or 'unreadable'. Scheduled jobs can be blocked by macOS
    privacy controls. A read can hang and then fail with EINTR, so
    the probe runs in a daemon thread with a time limit and any OSError counts."""
    if not ICLOUD_ATTACH.exists():
        return "missing"
    import threading
    box: dict = {}

    def probe():
        try:
            next(iter(os.scandir(ICLOUD_ATTACH)), None)
            box["r"] = "ok"
        except PermissionError:
            box["r"] = "denied"
        except OSError as e:  # InterruptedError, TimeoutError, ...
            box["r"] = "unreadable"
            WALK_ERRORS.append(f"{type(e).__name__}: {e.filename}")

    th = threading.Thread(target=probe, daemon=True)
    th.start()
    th.join(timeout_s)
    if th.is_alive():
        WALK_ERRORS.append(f"TimeoutError: {ICLOUD_ATTACH} did not list within {timeout_s:.0f}s")
        return "unreadable"
    return box.get("r", "unreadable")


def usage() -> dict:
    st = os.statvfs(str(HOME))
    total = st.f_blocks * st.f_frsize
    free = st.f_bavail * st.f_frsize
    # APFS shares the container: report used as (total - available).
    used_pct = round(100.0 * (total - free) / total, 1) if total else 0.0
    return {"free_gb": round(free / GB, 1), "total_gb": round(total / GB, 1), "used_pct": used_pct}


def allocated(p: Path) -> int:
    try:
        return p.stat().st_blocks * 512
    except OSError:
        return 0


def evict_icloud(min_mb: int, min_age_h: float, dry: bool, budget_min: float = 35.0) -> dict:
    out = {"files": 0, "bytes": 0, "errors": 0, "timeouts": 0, "skipped_time_budget": 0}
    if not ICLOUD_ATTACH.exists():
        out["gb"] = 0.0
        return out
    cutoff = time.time() - min_age_h * 3600
    deadline = time.monotonic() + budget_min * 60
    cands = []
    for root, _dirs, files in _walk(ICLOUD_ATTACH):
        for name in files:
            p = Path(root) / name
            try:
                st = p.stat()
            except OSError:
                continue
            on_disk = st.st_blocks * 512
            if on_disk >= min_mb * 1024 * 1024 and st.st_mtime <= cutoff:
                cands.append((on_disk, p))
    cands.sort(reverse=True)  # biggest first, so the time budget goes to the big wins
    streak = 0
    for on_disk, p in cands:
        if dry:
            out["files"] += 1
            out["bytes"] += on_disk
            continue
        if time.monotonic() > deadline:
            out["skipped_time_budget"] += 1
            continue
        try:
            # A single evict can hang while bird is busy. The request can still
            # land in bird's queue after the client times out,
            # so queue the request and move on.
            r = subprocess.run(["/usr/bin/brctl", "evict", str(p)], capture_output=True, text=True, timeout=3)
        except subprocess.TimeoutExpired:
            out["timeouts"] += 1
            streak += 1
            if streak >= 300:
                # bird is badly backed up; stop queueing, purge the cache, and let the
                # next hourly run pick up the rest.
                out["stopped_bird_busy"] = True
                break
            continue
        streak = 0
        if r.returncode == 0:
            out["files"] += 1
            out["bytes"] += on_disk
        else:
            out["errors"] += 1
    out["gb"] = round(out.pop("bytes") / GB, 2)
    return out


def purge_clone_cache(min_age_min: float, dry: bool) -> dict:
    out = {"files": 0, "bytes": 0}
    cutoff = time.time() - min_age_min * 60
    for clone_dir in BIRD_CACHE.glob("*/MMCS/ClonedFiles"):
        for p in clone_dir.iterdir():
            try:
                st = p.stat()
            except OSError:
                continue
            if not p.is_file() or st.st_mtime > cutoff:
                continue
            out["files"] += 1
            out["bytes"] += st.st_blocks * 512
            if not dry:
                try:
                    p.unlink()
                except OSError:
                    out["files"] -= 1
                    out["bytes"] -= st.st_blocks * 512
    out["gb"] = round(out.pop("bytes") / GB, 2)
    return out


def newest_mtime(d: Path) -> float:
    newest = d.stat().st_mtime
    for root, _dirs, files in os.walk(d):
        for name in files:
            try:
                newest = max(newest, (Path(root) / name).stat().st_mtime)
            except OSError:
                pass
    return newest


def prune_scratch(days: float, dry: bool) -> dict:
    out = {"dirs": 0, "bytes": 0, "removed": []}
    scratch = VIDEO_WORK / "scratch"
    if not scratch.is_dir():
        out["gb"] = 0.0
        return out
    cutoff = time.time() - days * 86400
    for d in sorted(scratch.iterdir()):
        if not d.is_dir() or d.is_symlink():
            continue
        if newest_mtime(d) > cutoff or (d / ".keep").exists():
            continue
        size = sum(allocated(Path(r) / f) for r, _, fs in os.walk(d) for f in fs)
        out["dirs"] += 1
        out["bytes"] += size
        out["removed"].append(d.name)
        if not dry:
            shutil.rmtree(d, ignore_errors=True)
    out["gb"] = round(out.pop("bytes") / GB, 2)
    return out


def prune_tool_caches(dry: bool) -> dict:
    """Regenerable tool caches only.

    ~/.cache/python-pycache is bytecode Python rebuilds on import. `uv cache prune`
    drops only cache entries no environment uses. Nothing here is user work.
    """
    out = {"bytes": 0, "steps": []}
    pyc = HOME / ".cache/python-pycache"
    if pyc.is_dir():
        size = sum(allocated(Path(r) / f) for r, _, fs in os.walk(pyc) for f in fs)
        out["bytes"] += size
        out["steps"].append("python-pycache")
        if not dry:
            for child in pyc.iterdir():
                if child.is_dir() and not child.is_symlink():
                    shutil.rmtree(child, ignore_errors=True)
                else:
                    try:
                        child.unlink()
                    except OSError:
                        pass
    uv = shutil.which("uv") or str(HOME / ".local/bin/uv")
    if Path(uv).exists() and (HOME / ".cache/uv").is_dir():
        out["steps"].append("uv cache prune")
        if not dry:
            try:
                subprocess.run([uv, "cache", "prune"], capture_output=True, text=True, timeout=300)
            except (OSError, subprocess.TimeoutExpired) as exc:
                out["steps"].append(f"uv prune failed: {exc}")
    out["gb"] = round(out.pop("bytes") / GB, 2)
    return out


CODEX_SESSIONS = HOME / ".codex/sessions"
QMD_WAL = HOME / ".cache/qmd/index.sqlite-wal"


def prune_codex_sessions(days: float, dry: bool) -> dict:
    """Runs only when --codex-session-days is given. Deletes chat logs in ~/.codex/sessions older than that."""
    out = {"files": 0, "bytes": 0}
    if not CODEX_SESSIONS.is_dir():
        out["gb"] = 0.0
        return out
    cutoff = time.time() - days * 86400
    for root, _dirs, files in os.walk(CODEX_SESSIONS):
        for name in files:
            if ".jsonl" not in name:
                continue
            p = Path(root) / name
            try:
                st = p.stat()
            except OSError:
                continue
            if st.st_mtime > cutoff:
                continue
            out["files"] += 1
            out["bytes"] += st.st_blocks * 512
            if not dry:
                try:
                    p.unlink()
                except OSError:
                    out["files"] -= 1
                    out["bytes"] -= st.st_blocks * 512
    if not dry:
        for root, dirs, files in sorted(os.walk(CODEX_SESSIONS), reverse=True):
            if root != str(CODEX_SESSIONS) and not dirs and not files:
                try:
                    os.rmdir(root)
                except OSError:
                    pass
    out["gb"] = round(out.pop("bytes") / GB, 2)
    return out


def checkpoint_qmd_wal(min_gb: float, dry: bool) -> dict:
    """The vault search index write-ahead log can grow very large.
    A TRUNCATE checkpoint folds it into the index and empties it; the index is kept."""
    out = {"wal_gb_before": 0.0}
    try:
        size = QMD_WAL.stat().st_size
    except OSError:
        return out
    out["wal_gb_before"] = round(size / GB, 2)
    if size < min_gb * GB or dry:
        return out
    import sqlite3
    try:
        con = sqlite3.connect(str(QMD_WAL.with_name("index.sqlite")), timeout=30)
        con.execute("PRAGMA busy_timeout=30000")
        out["checkpoint"] = list(con.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone())
        con.close()
    except sqlite3.Error as exc:
        out["error"] = str(exc)
    try:
        out["wal_gb_after"] = round(QMD_WAL.stat().st_size / GB, 2)
    except OSError:
        pass
    return out


def policy_violations() -> list[str]:
    """Video/audio written into iCloud Attachments in the last 24h on this computer."""
    hits = []
    if not ICLOUD_ATTACH.exists():
        return hits
    cutoff = time.time() - 86400
    for root, _dirs, files in _walk(ICLOUD_ATTACH):
        for name in files:
            p = Path(root) / name
            if p.suffix.lower() not in MEDIA_EXT:
                continue
            try:
                st = p.stat()
            except OSError:
                continue
            if getattr(st, "st_birthtime", st.st_mtime) > cutoff and st.st_size > 20 * 1024 * 1024:
                hits.append(str(p.relative_to(ICLOUD_ATTACH / "Attachments")) if "Attachments" in p.parts else p.name)
    return hits[:20]


def load_state() -> dict:
    try:
        return json.loads(STATE.read_text())
    except (OSError, ValueError):
        return {}


def save_state(s: dict) -> None:
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(s, indent=2))


def alert(text: str) -> str:
    if not SEND.exists():
        return "notify.py missing"
    r = subprocess.run(
        [sys.executable, str(SEND), "--channel-id", "errors", "--message", text],
        capture_output=True, text=True, timeout=60,
    )
    return "sent" if r.returncode == 0 else f"failed rc={r.returncode}: {r.stderr.strip()[-300:]}"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--no-alert", action="store_true")
    ap.add_argument("--threshold", type=float, default=85.0)
    ap.add_argument("--evict-min-mb", type=int, default=1)
    ap.add_argument("--evict-min-age-hours", type=float, default=None,
                    help="default: 72, or 1 with --small-disk")
    ap.add_argument("--small-disk", action="store_true", help="hand iCloud downloads back on every run, not only above the threshold")
    ap.add_argument("--clone-min-age-minutes", type=float, default=30.0)
    ap.add_argument("--scratch-days", type=float, default=14.0)
    ap.add_argument("--alert-every-hours", type=float, default=6.0)
    ap.add_argument("--codex-session-days", type=float, default=0.0,
                    help="delete Codex chat logs older than this many days; 0 keeps them all (default)")
    a = ap.parse_args()

    before = usage()
    access = icloud_access()
    report: dict = {"computer": network.this(), "dry_run": a.dry_run, "icloud_access": access, "before": before}

    evict_age = a.evict_min_age_hours if a.evict_min_age_hours is not None else (1.0 if a.small_disk else 72.0)
    icloud_ok = access == "ok"
    if a.small_disk or before["used_pct"] >= a.threshold:
        if icloud_ok:
            report["icloud_evict"] = evict_icloud(a.evict_min_mb, evict_age, a.dry_run)
        report["clone_cache"] = purge_clone_cache(a.clone_min_age_minutes, a.dry_run)
    report["render_scratch"] = prune_scratch(a.scratch_days, a.dry_run)
    if a.codex_session_days > 0:
        report["codex_sessions"] = prune_codex_sessions(a.codex_session_days, a.dry_run)
    report["qmd_wal"] = checkpoint_qmd_wal(1.0, a.dry_run)
    if before["used_pct"] >= a.threshold:
        report["tool_caches"] = prune_tool_caches(a.dry_run)
    # Walking an unreadable iCloud folder only hangs; skip it and report the access state.
    report["policy_violations"] = policy_violations() if icloud_ok else []

    time.sleep(0 if a.dry_run else 3)
    after = usage()
    report["after"] = after
    if WALK_ERRORS:
        report["walk_errors"] = WALK_ERRORS[:5] + ([f"... {len(WALK_ERRORS)} total"] if len(WALK_ERRORS) > 5 else [])
    report["freed_gb"] = round(after["free_gb"] - before["free_gb"], 1)

    maybe_alert(report, a)
    print(json.dumps(report, indent=2))
    # With --small-disk the iCloud step is what keeps the disk clear, so a folder that cannot be read is a failure.
    if a.small_disk and access != "missing" and (access != "ok" or WALK_ERRORS):
        print("disk_watchdog: cannot read the iCloud attachments folder from this job", file=sys.stderr)
        return 3
    return 0


def maybe_alert(report: dict, a) -> None:
    state, key = load_state(), "local"
    state.setdefault(key, {})
    state[key].update({"last_run": int(time.time()), "last_report": report})
    after = report["after"]
    if after["used_pct"] >= a.threshold and not a.no_alert and not a.dry_run:
        if time.time() - state[key].get("last_alert", 0) >= a.alert_every_hours * 3600:
            lines = [
                f"**The disk on {network.this()} is {after['used_pct']:.0f}% full** ({after['free_gb']} GB free) after cleanup.",
                "",
                f"**Cleanup this run:** freed {report.get('freed_gb', 0)} GB (iCloud downloads handed back, iCloud cache cleared, old render scratch and tool caches removed).",
            ]
            if report.get("policy_violations"):
                lines.append(f"**Videos saved into the iCloud attachments folder today:** {len(report['policy_violations'])}, they belong in ~/VideoWork and your cloud storage.")
            lines.append(f"**Next step:** look at the biggest folders on {network.this()}.")
            report["alert"] = alert("\n".join(lines))
            state[key]["last_alert"] = int(time.time())
    save_state(state)


if __name__ == "__main__":
    sys.exit(main())
