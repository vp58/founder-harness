#!/usr/bin/env python3
"""
Just Press Record (JPR) recordings reader for macOS.

JPR (Apple Watch + iPhone) saves .m4a audio (and, IF on-device transcription is
enabled in the app, a sibling .txt transcript) into the iCloud Drive folder:

    ~/Library/Mobile Documents/iCloud~com~openplanetsoftware~just-press-record/Documents/<YYYY-MM-DD>/<HH-MM-SS>.m4a

On macOS those files can arrive as DATALESS iCloud placeholders (the byte
size shows in `ls` but the content is not on local disk yet, so a read fails
with "Resource deadlock avoided"). This script forces iCloud to materialize
each file (`brctl download`), then reads the .txt transcript if present, or
transcribes the .m4a locally with whisper-cli (whisper.cpp, fully on-device,
no cloud, no API key).

It is IDEMPOTENT: every processed recording is recorded in a state file keyed on
its relative path, so re-runs (e.g. Morning Pulse every day) never reprocess or
duplicate. `--new-only` (default) emits only recordings not seen before.
Normal list runs persist successful transcripts as versioned vault notes before
marking them seen. `peek`, `--no-mark` and `--all` do not persist or mark.

Usage:
    python3 jpr_recordings.py list                 # JSON of NEW recordings + transcripts (marks them seen)
    python3 jpr_recordings.py list --no-mark        # same but do NOT mark seen (dry run / preview)
    python3 jpr_recordings.py list --all            # every recording on disk, ignore state
    python3 jpr_recordings.py peek                   # alias for: list --no-mark --new-only
    python3 jpr_recordings.py mirror                 # copy live recordings to the local mirror (LaunchAgent, every 20 min)
                                                     # then spend the leftover time on long recordings
    python3 jpr_recordings.py backlog --budget-sec N # only the long-recording work, for N seconds

Long recordings (over JPR_INLINE_MAX_SEC, 30 minutes by default) are never
transcribed inside `list` or `peek`: a very long file can block every later note
during a sweep. They are transcribed in 15 minute parts by the 20
minute `mirror` job, each part saved as it finishes, and appear in `list` as a
normal transcript once every part is done. Until then they are in "pending"
with their progress, which is not an error and not an access failure.

Output: JSON to stdout: {"count": N, "recordings": [ {ts, path, rel, duration_sec,
transcript, transcript_source, probable_test}, ... ], "errors": [...] }

probable_test is a heuristic flag (short + "testing 1 2 3" style) so the caller
can avoid turning throwaway test recordings into junk tasks. It is advisory only.
"""
import argparse
import datetime as dt
import fcntl
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

SCAN_TIMEOUT_SEC = int(os.environ.get("JPR_SCAN_TIMEOUT_SEC", "45"))
SCAN_GRACE_SEC = int(os.environ.get("JPR_SCAN_GRACE_SEC", "180"))

JPR_ROOT = Path.home() / "Library/Mobile Documents/iCloud~com~openplanetsoftware~just-press-record/Documents"
STATE_DIR = Path(__file__).resolve().parent / "state"
STATE_FILE = STATE_DIR / "jpr_processed.json"
WHISPER_CLI = "/opt/homebrew/bin/whisper-cli"
WHISPER_MODEL = str(Path.home() / ".cache/hyperframes/whisper/models/ggml-large-v3-turbo.bin")
TRANSCRIPT_DIR = Path(__file__).resolve().parents[5] / "Efforts/Personal/Voice Notes"

# Local, non-iCloud copy of every recording, refreshed every 20 minutes by the
# jpr-mirror LaunchAgent whenever iCloud Drive happens to be readable. When the
# live iCloud folder stalls during a scheduled sweep, the
# reader falls back to this copy instead of failing. No restart needed.
MIRROR_ROOT = Path(os.environ.get(
    "JPR_MIRROR_ROOT",
    str(Path.home() / "Library/Application Support/harness/jpr-mirror"),
))
MIRROR_STAMP = MIRROR_ROOT / ".last_mirror.json"

# Long recordings: transcribed in resumable parts outside `list`.
INLINE_MAX_SEC = int(os.environ.get("JPR_INLINE_MAX_SEC", "1800"))
PART_SEC = 900
PART_TIMEOUT_SEC = 300
BACKLOG_BUDGET_SEC = 540  # the mirror LaunchAgent is killed at 900 s
LONG_ROOT = Path(os.environ.get(
    "JPR_LONG_ROOT",
    str(Path.home() / "Library/Application Support/harness/jpr-long"),
))
# Playable copies of recordings whose container was never finalized, stored at
# the same relative path. The original audio is never modified.
REPAIRED_ROOT = LONG_ROOT / "repaired"
# https://github.com/anthwlock/untrunc, reference build (commit 80844ce).
UNTRUNC = LONG_ROOT / "bin/untrunc"
REPAIR_AFTER_DAYS = 2  # a newer file may simply still be syncing

# Other machines whose iCloud Drive also syncs Just Press Record.
# The mirror pulls from these remote sources
# FIRST and then from the local iCloud folder, merging by recording path, so one
# machine's iCloud stall no longer hides a note. Direction is always local to
# remote over SSH: the remote never gets access to the local machine. Format:
# "name=user@host[,name=user@host]". Empty string disables remote sources.
REMOTE_SOURCES = [
    tuple(item.split("=", 1)) for item in os.environ.get(
        "JPR_REMOTE_SOURCES", ""
    ).split(",") if "=" in item
]
REMOTE_JPR_DIR = "Library/Mobile Documents/iCloud~com~openplanetsoftware~just-press-record/Documents"
REMOTE_LIST_TIMEOUT_SEC = int(os.environ.get("JPR_REMOTE_LIST_TIMEOUT_SEC", "90"))
REMOTE_COPY_TIMEOUT_SEC = int(os.environ.get("JPR_REMOTE_COPY_TIMEOUT_SEC", "600"))
SSH_OPTS = ["-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes", "-o", "ConnectTimeout=10"]
ALERT_STATE = Path(__file__).resolve().parent / "state" / "jpr_source_alerts.json"
ALERT_EVERY_SEC = 24 * 3600
SEND_MESSAGE = Path(__file__).resolve().parents[2] / "api/discord-api/scripts/send_message.py"

# Runs ON the remote host via `ssh host python3 -`. Lists recordings with
# sizes, materializing nothing; a stalled directory read is reported, never
# waited on forever (the ssh call itself is also wall-clock bounded).
REMOTE_LISTER = r"""
import json, os, sys
root = os.path.expanduser("~/" + sys.argv[1])
out, errs = [], []
if not os.path.isdir(root):
    print(json.dumps({"error": "JPR folder not found: " + root})); sys.exit()
for d, _s, names in os.walk(root, onerror=errs.append):
    for n in names:
        if n.endswith((".m4a", ".txt")):
            p = os.path.join(d, n)
            try:
                out.append([os.path.relpath(p, root), os.stat(p).st_size])
            except OSError as e:
                errs.append(e)
print(json.dumps({"files": out, "error": ("%d read error(s); first: %r" % (len(errs), errs[0])) if errs else None}))
"""

TEST_PAT = re.compile(
    r"\b(testing|test|one two three|1 2 3|blah|check check|mic check|can you hear)\b",
    re.I,
)


def load_state():
    if STATE_FILE.exists():
        try:
            return json.load(open(STATE_FILE))
        except Exception:
            return {"processed": {}}
    return {"processed": {}}


def save_state(state):
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    tmp = STATE_FILE.with_suffix(".tmp")
    json.dump(state, open(tmp, "w"), indent=2)
    os.replace(tmp, STATE_FILE)


def materialize(path: Path, tries=12, delay=2):
    """Force iCloud to download a dataless placeholder. Returns True when the
    bytes are readable locally."""
    subprocess.run(["brctl", "download", str(path)], capture_output=True)
    for _ in range(tries):
        try:
            with open(path, "rb") as f:
                f.read(16)
            return True
        except OSError:
            import time
            time.sleep(delay)
    # last attempt
    try:
        with open(path, "rb") as f:
            f.read(16)
        return True
    except OSError:
        return False


def probe_duration(m4a: Path):
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=nw=1:nk=1", str(m4a)],
            capture_output=True, text=True,
        )
        if out.returncode != 0 or not out.stdout.strip():
            return None
        return round(float(out.stdout.strip()), 2)
    except Exception:
        return None


def transcribe(m4a: Path, start=None, length=None, timeout=1200, allow_empty=False):
    """Transcribe an .m4a (or one part of it) locally with whisper.cpp.

    Returns text or raises. Every subprocess is bounded by `timeout`, so one
    recording can never hang the caller.
    """
    if not Path(WHISPER_MODEL).is_file():
        raise RuntimeError(f"Local transcription model missing: {WHISPER_MODEL}")
    with tempfile.TemporaryDirectory() as td:
        wav = Path(td) / "audio.wav"
        local = m4a
        window = []
        if start is None:
            # copy the (now materialized) file to a plain temp path
            local = Path(td) / "audio.m4a"
            shutil.copyfile(m4a, local)
        else:
            window = ["-ss", str(start), "-t", str(length)]
        converted = subprocess.run(
            ["ffmpeg", "-nostdin", "-y", *window, "-i", str(local),
             "-ar", "16000", "-ac", "1", str(wav)],
            capture_output=True, timeout=timeout,
        )
        if converted.returncode != 0 or not wav.exists() or wav.stat().st_size == 0:
            raise RuntimeError("ffmpeg could not decode the recording container")
        out = subprocess.run(
            # -mc 0: no text context carried between windows. Without it, long recordings
            # can fall into a repeated-phrase loop and lose
            # the back half. -et 2.8 drops high-entropy (looping) segments.
            [WHISPER_CLI, "-m", WHISPER_MODEL, "-f", str(wav), "-nt", "-mc", "0", "-et", "2.8"],
            capture_output=True, text=True, errors="replace", timeout=timeout,
        )
        transcript = out.stdout.strip()
        if out.returncode != 0 or (not transcript and not allow_empty):
            raise RuntimeError("local transcription returned no text")
        return transcript


def local_audio(rel: str, source: Path):
    """Best readable file for a recording: repaired copy, complete mirror, source.

    The mirror is plain local disk, so preferring it avoids waiting on an
    iCloud placeholder that is already held here in full.
    """
    repaired = REPAIRED_ROOT / rel
    if repaired.is_file():
        return repaired
    mirrored = MIRROR_ROOT / rel
    try:
        if mirrored.is_file() and mirrored.stat().st_size == source.stat().st_size:
            return mirrored
    except OSError:
        pass
    return source


def _parts(rel: str, audio: Path, duration: float):
    """Part text files for a long recording, keyed on size so a re-synced or
    repaired file never mixes with parts of an older version."""
    folder = LONG_ROOT / "parts" / f"{rel[:-len('.m4a')]}-{audio.stat().st_size}"
    return folder, [folder / f"part_{i:04d}.txt"
                    for i in range(max(1, math.ceil(duration / PART_SEC)))]


def long_status(rel, audio, duration):
    """(parts done, parts total, joined transcript once complete, last error)."""
    folder, parts = _parts(rel, audio, duration)
    done = [p for p in parts if p.is_file()]
    failed = folder / "last_error.txt"
    error = failed.read_text() if failed.is_file() else None
    text = None
    if len(done) == len(parts):
        blocks = []
        for i, part in enumerate(parts):
            stamp = str(dt.timedelta(seconds=i * PART_SEC))
            blocks.append(f"[from {stamp}]\n{part.read_text().strip() or '(no speech)'}")
        text = "\n\n".join(blocks)
    return len(done), len(parts), text, error


def repair(rel: str, broken: Path, reference: Path, timeout=PART_TIMEOUT_SEC):
    """Rebuild the missing media index into REPAIRED_ROOT; original untouched.

    Just Press Record leaves files without an index when a recording is cut off
    before finalization. Raises when no playable copy results.
    """
    if not UNTRUNC.is_file():
        raise RuntimeError(f"repair tool missing: {UNTRUNC}")
    target = REPAIRED_ROOT / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name("repairing-" + target.name)
    try:
        out = subprocess.run([str(UNTRUNC), "-n", "-dst", str(tmp), str(reference), str(broken)],
                             capture_output=True, timeout=timeout, stdin=subprocess.DEVNULL)
        if not tmp.is_file() or not probe_duration(tmp):
            raise RuntimeError(f"no playable copy (exit {out.returncode})")
        os.replace(tmp, target)
    finally:
        tmp.unlink(missing_ok=True)
    return target


def transcribe_backlog(budget_sec=BACKLOG_BUDGET_SEC):
    """Transcribe unprocessed long recordings part by part until the budget ends.

    Reads only local copies (mirror or repaired). Every finished part is saved,
    so a timeout, reboot or kill costs at most one part. One run at a time.
    """
    deadline = time.monotonic() + budget_sec
    result = {"parts_done": 0, "remaining": {}, "errors": []}
    LONG_ROOT.mkdir(parents=True, exist_ok=True)
    with open(LONG_ROOT / ".lock", "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            result["skipped"] = "another run is already transcribing"
            return result
        processed = load_state().get("processed", {})
        queue = []
        mirrored = _list_mirror()
        settled = (dt.date.today() - dt.timedelta(days=REPAIR_AFTER_DAYS)).isoformat()
        for m4a in mirrored:
            rel = str(m4a.relative_to(MIRROR_ROOT))
            if rel in processed:
                continue
            audio = local_audio(rel, m4a)
            duration = probe_duration(audio)
            if duration is None and rel.split("/")[0] <= settled:
                healthy = [m for m in mirrored if m != m4a and (probe_duration(m) or 0) > 60]
                try:
                    if not healthy:
                        raise RuntimeError("no healthy recording to use as a reference")
                    audio = repair(rel, m4a, min(healthy, key=lambda m: m.stat().st_size))
                    duration = probe_duration(audio)
                    result.setdefault("repaired", []).append(rel)
                except Exception as e:
                    result["errors"].append(f"Repair failed {rel}: {e}")
            if duration and duration > INLINE_MAX_SEC:
                queue.append((duration, rel, audio))
        for duration, rel, audio in sorted(queue):  # shortest first
            folder, parts = _parts(rel, audio, duration)
            folder.mkdir(parents=True, exist_ok=True)
            failed = folder / "last_error.txt"
            for i, part in enumerate(parts):
                if part.is_file():
                    continue
                if time.monotonic() >= deadline:
                    break
                try:
                    text = transcribe(audio, start=i * PART_SEC, length=PART_SEC,
                                      timeout=PART_TIMEOUT_SEC, allow_empty=True)
                except Exception as e:
                    message = f"Long recording {rel} part {i + 1} of {len(parts)} failed: {e}"
                    failed.write_text(message)
                    result["errors"].append(message)
                    break  # later recordings still get their turn
                tmp = part.with_suffix(".tmp")
                tmp.write_text(text + "\n")
                os.replace(tmp, part)
                failed.unlink(missing_ok=True)
                result["parts_done"] += 1
            left = sum(1 for p in parts if not p.is_file())
            if left:
                result["remaining"][rel] = f"{left} of {len(parts)} parts left"
    return result


def _list_m4as(root):
    """Return sorted .m4a paths under root, raising on ANY directory read error.

    Path.rglob silently swallows OSError from directory reads, so an iCloud
    stall (EINTR on every scandir) can look like an empty folder: count 0,
    errors [] (a false clean result). os.walk with onerror
    surfaces every failed read instead.
    """
    read_errors, files = [], []
    for dirpath, _dirs, names in os.walk(root, onerror=read_errors.append):
        files.extend(Path(dirpath) / n for n in names if n.endswith(".m4a"))
    if read_errors:
        first = read_errors[0]
        raise OSError(
            f"{len(read_errors)} directory read error(s); first: {first!r} on "
            f"{getattr(first, 'filename', root)}. Recordings are unverified, not absent."
        )
    return sorted(files)


def scan_m4as(timeout=SCAN_TIMEOUT_SEC, root=None):
    """List the JPR tree under a hard wall-clock bound.

    When the iCloud container stalls, the underlying directory read blocks
    indefinitely and takes the whole sweep down with it. Run the walk on a
    daemon thread and give up on it rather than hanging the caller. Returns
    (files, error) where error is non-None if the scan did not finish in time.
    """
    result = {}

    def walk():
        try:
            result["files"] = _list_m4as(root or JPR_ROOT)
        except Exception as e:  # unreadable container, permissions, etc.
            result["error"] = f"JPR folder could not be read: {e}"

    t = threading.Thread(target=walk, daemon=True)
    t.start()
    t.join(timeout)
    # iCloud (bird) sync bursts routinely block this read for one to three
    # minutes and then clear on their own. Such delays can be
    # transient. Keep waiting on the SAME walk for a bounded grace window
    # before reporting a stall, so a routine burst is not escalated as a
    # critical source outage. Still bounded: never an unbounded hang.
    waited = timeout
    while t.is_alive() and waited < timeout + SCAN_GRACE_SEC:
        t.join(15)
        waited += 15
    if t.is_alive():
        timeout = waited
        return [], (
            f"JPR folder scan did not respond within {timeout}s: {JPR_ROOT}. "
            "iCloud sync/materialization appears stalled, so new recordings "
            "cannot be listed. The stalled scan was abandoned, not waited on."
        )
    if "error" in result:
        return [], result["error"]
    return result.get("files", []), None


def scan_diagnostics():
    """Return lightweight host facts that make a future iCloud stall diagnosable.

    The JPR container can block directory reads, so measure free space from the
    normal home volume rather than traversing the container again. The result is
    emitted with every reader result and is therefore captured by the existing
    Morning Pulse/error handling path without making ``peek`` write state.
    """
    result = {"observed_at": dt.datetime.now(dt.timezone.utc).isoformat()}
    try:
        usage = shutil.disk_usage(Path.home())
        result.update({
            "home_total_bytes": usage.total,
            "home_used_bytes": usage.used,
            "home_free_bytes": usage.free,
        })
    except OSError as exc:
        result["home_disk_error"] = str(exc)
    return result


def collect(new_only=True):
    state = load_state()
    processed = state.get("processed", {})
    recordings, errors, pending = [], [], []
    diagnostics = scan_diagnostics()

    if not JPR_ROOT.exists():
        return {
            "count": 0, "recordings": [], "errors": [
                f"JPR folder not found on this host: {JPR_ROOT}. iCloud Drive may "
                "not be signed in or the Just Press Record container is not syncing."
            ], "jpr_root": str(JPR_ROOT), "diagnostics": diagnostics,
        }

    m4as, scan_error = scan_m4as()
    root = JPR_ROOT
    pairs = None
    if not scan_error:
        # Healthy live read: also add any recording that only another machine
        # had (pulled into the mirror), deduped by recording path.
        live_rels = {str(m.relative_to(JPR_ROOT)) for m in m4as}
        extra = [m for m in _list_mirror()
                 if str(m.relative_to(MIRROR_ROOT)) not in live_rels]
        pairs = [(JPR_ROOT, m) for m in m4as] + [(MIRROR_ROOT, m) for m in extra]
        if extra:
            diagnostics["mirror_only"] = len(extra)
    if scan_error:
        mirrored = _list_mirror()
        if not mirrored:
            return {
                "count": 0, "recordings": [], "errors": [scan_error],
                "jpr_root": str(JPR_ROOT), "diagnostics": diagnostics,
            }
        # Live folder stalled: read the local copy and say exactly how fresh it is.
        m4as, root = mirrored, MIRROR_ROOT
        errors.append(
            f"{scan_error} Fell back to the local mirror (last refreshed "
            f"{_mirror_stamp() or 'unknown'}); recordings made after that are "
            "unverified, not absent."
        )
        diagnostics["read_path"] = "local_mirror"
    else:
        diagnostics["read_path"] = "icloud_live"

    if pairs is None:
        pairs = [(root, m) for m in m4as]
    for root, m4a in sorted(pairs, key=lambda p: str(p[1].relative_to(p[0]))):
        rel = str(m4a.relative_to(root))
        if new_only and rel in processed:
            continue
        rec = {"rel": rel, "path": str(m4a), "ts": rel.split("/")[0] + " " +
               m4a.stem.replace("-", ":"), "duration_sec": None,
               "transcript": None, "transcript_source": None, "probable_test": None}
        audio = local_audio(rel, m4a)
        if not materialize(audio):
            errors.append(f"Could not materialize (iCloud not downloaded): {rel}")
            rec["transcript_source"] = "unmaterialized"
            recordings.append(rec)
            continue
        rec["duration_sec"] = probe_duration(audio)
        if rec["duration_sec"] is None:
            errors.append(
                f"Invalid or incomplete media container, duration unreadable: {rel}"
            )
            rec["transcript_source"] = "invalid_container"
            recordings.append(rec)
            continue
        # prefer a sibling .txt transcript from JPR's own on-device transcription
        txt = m4a.with_suffix(".txt")
        if txt.exists():
            materialize(txt)
            try:
                rec["transcript"] = txt.read_text(errors="ignore").strip()
                rec["transcript_source"] = "jpr_txt"
            except Exception as e:
                errors.append(f"JPR .txt unreadable {rel}: {e}")
        if not rec["transcript"] and rec["duration_sec"] > INLINE_MAX_SEC:
            done, total, text, failure = long_status(rel, audio, rec["duration_sec"])
            if failure:
                errors.append(failure)
            if text is None:
                pending.append({"rel": rel, "hours": round(rec["duration_sec"] / 3600, 1),
                                "parts_done": done, "parts_total": total})
                rec["transcript_source"] = "in_progress"
                rec["probable_test"] = False
                recordings.append(rec)
                continue
            rec["transcript"], rec["transcript_source"] = text, "whisper_local"
        if not rec["transcript"]:
            try:
                rec["transcript"] = transcribe(audio)
                rec["transcript_source"] = "whisper_local"
            except Exception as e:
                errors.append(f"Transcription failed {rel}: {e}")
                rec["transcript_source"] = "failed"
        t = rec["transcript"] or ""
        rec["probable_test"] = bool(
            (rec["duration_sec"] or 99) < 20 and TEST_PAT.search(t)
        ) or (len(t.split()) <= 8 and bool(TEST_PAT.search(t)))
        recordings.append(rec)

    return {"count": len(recordings), "recordings": recordings, "errors": errors,
            "pending": pending, "jpr_root": str(JPR_ROOT), "diagnostics": diagnostics}


def _list_mirror():
    try:
        return _list_m4as(MIRROR_ROOT) if MIRROR_ROOT.is_dir() else []
    except OSError:
        return []


def _mirror_stamp():
    try:
        return json.loads(MIRROR_STAMP.read_text()).get("finished_at")
    except (OSError, ValueError):
        return None


def _mirror_local():
    """Copy every live local recording (and its .txt) into MIRROR_ROOT.

    Runs from a LaunchAgent every 20 minutes. Never marks state, never
    transcribes, never fails the job: a stalled iCloud read is reported in
    JSON and simply retried on the next run.
    """
    copied, errors = [], []
    m4as, scan_error = scan_m4as()
    if scan_error:
        return {"copied": [], "errors": [scan_error], "mirror_root": str(MIRROR_ROOT)}
    for m4a in m4as:
        for src in (m4a, m4a.with_suffix(".txt")):
            if src.suffix == ".txt" and not os.path.lexists(src):
                continue
            rel = src.relative_to(JPR_ROOT)
            dst = MIRROR_ROOT / rel
            try:
                size = src.stat().st_size
                if dst.exists() and dst.stat().st_size == size:
                    continue
                if not materialize(src):
                    errors.append(f"Could not materialize (iCloud not downloaded): {rel}")
                    continue
                dst.parent.mkdir(parents=True, exist_ok=True)
                tmp = dst.with_name(dst.name + ".part")
                shutil.copyfile(src, tmp)
                if tmp.stat().st_size != size:
                    tmp.unlink()
                    errors.append(f"Short copy, will retry: {rel}")
                    continue
                os.replace(tmp, dst)
                copied.append(str(rel))
            except OSError as e:
                errors.append(f"Mirror copy failed {rel}: {e}")
    return {"copied": copied, "errors": errors, "live_count": len(m4as),
            "mirror_root": str(MIRROR_ROOT)}


def _ssh(host, args, timeout, **kw):
    return subprocess.run(["ssh", *SSH_OPTS, host, *args], timeout=timeout,
                          capture_output=True, **kw)


def _mirror_remote(name, host):
    """Pull recordings the mirror lacks from another machine's iCloud copy."""
    import shlex
    copied, errors = [], []
    try:
        res = _ssh(host, ["python3", "-", shlex.quote(REMOTE_JPR_DIR)],
                   REMOTE_LIST_TIMEOUT_SEC, input=REMOTE_LISTER.encode())
        listing = json.loads(res.stdout.decode() or "{}")
    except subprocess.TimeoutExpired:
        return {"source": name, "copied": [], "errors": [
            f"{name}: listing did not finish within {REMOTE_LIST_TIMEOUT_SEC}s "
            "(host asleep, offline, or its iCloud stalled)"], "remote_count": None}
    except ValueError:
        err = (res.stderr.decode().strip() or f"ssh exit {res.returncode}")[-300:]
        return {"source": name, "copied": [], "errors": [f"{name}: unreachable: {err}"],
                "remote_count": None}
    if listing.get("error"):
        errors.append(f"{name}: {listing['error']}")
    files = listing.get("files") or []
    for rel, size in files:
        dst = MIRROR_ROOT / rel
        try:
            if dst.exists() and dst.stat().st_size >= size:
                continue  # dedupe: same recording already held, complete
            dst.parent.mkdir(parents=True, exist_ok=True)
            tmp = dst.with_name(dst.name + ".part")
            remote = shlex.quote(f"{REMOTE_JPR_DIR}/{rel}")
            with open(tmp, "wb") as f:
                r = subprocess.run(["ssh", *SSH_OPTS, host, f"cat -- {remote}"],
                                   stdout=f, stderr=subprocess.PIPE,
                                   timeout=REMOTE_COPY_TIMEOUT_SEC)
            if r.returncode != 0 or tmp.stat().st_size != size:
                tmp.unlink()
                errors.append(f"{name}: copy failed or short, will retry: {rel}")
                continue
            os.replace(tmp, dst)
            copied.append(rel)
        except (OSError, subprocess.TimeoutExpired) as e:
            Path(str(dst) + ".part").unlink(missing_ok=True)
            errors.append(f"{name}: copy failed {rel}: {e}")
    return {"source": name, "copied": copied, "errors": errors,
            "remote_count": sum(1 for r, _ in files if r.endswith(".m4a")),
            "remote_rels": {r for r, _ in files if r.endswith(".m4a")}}


def _alert_source_failures(results):
    """Post a failing source to #errors, at most once a day per source."""
    try:
        sent = json.loads(ALERT_STATE.read_text())
    except (OSError, ValueError):
        sent = {}
    now = dt.datetime.now().timestamp()
    posted = []
    for res in results:
        name = res["source"]
        if not res["errors"]:
            sent.pop(name, None)
            continue
        if now - sent.get(name, 0) < ALERT_EVERY_SEC:
            continue
        where = name
        text = (
            f"**Voice notes (Just Press Record): {where} could not supply recordings.**\n"
            f"The 20 minute copy job still read the other machines, so notes keep flowing "
            f"while any one source works.\nFirst problem: {res['errors'][0][:400]}\n"
            f"Problems this run: {len(res['errors'])}. Nothing for Owner unless this repeats "
            "for days; the job retries every 20 minutes."
        )
        try:
            subprocess.run([sys.executable, str(SEND_MESSAGE), "--channel-id", "errors",
                            "--message", text], timeout=60, capture_output=True)
            sent[name] = now
            posted.append(name)
        except Exception:
            pass
    ALERT_STATE.parent.mkdir(parents=True, exist_ok=True)
    ALERT_STATE.write_text(json.dumps(sent))
    return posted


def _behind(res, merged_rels):
    """A reachable remote that lacks settled recordings is also failing.

    Only recordings at least two days old count, so a note still syncing
    from the phone is never reported as a gap.
    """
    have = res.get("remote_rels")
    if have is None:
        return
    cutoff = (dt.date.today() - dt.timedelta(days=2)).isoformat()
    missing = sorted(r for r in merged_rels - have if r.split("/")[0] <= cutoff)
    if missing:
        res["errors"].append(
            f"{res['source']}: missing {len(missing)} recordings the other machines "
            f"have (latest {missing[-1]}); its iCloud Drive is not syncing Just Press Record")


def mirror(alert=True):
    """Merge recordings from every source into MIRROR_ROOT.

    Remote machines first, then the local iCloud folder (the fallback), deduped
    by recording path. Any one working source keeps notes flowing.
    """
    results = [_mirror_remote(n, h) for n, h in REMOTE_SOURCES]
    local = _mirror_local()
    local["source"] = "this computer"
    results.append(local)
    merged_rels = {str(m.relative_to(MIRROR_ROOT)) for m in _list_mirror()}
    merged = len(merged_rels)
    for res in results[:-1]:
        _behind(res, merged_rels)
        res.pop("remote_rels", None)
    MIRROR_ROOT.mkdir(parents=True, exist_ok=True)
    MIRROR_STAMP.write_text(json.dumps({
        "finished_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "merged_count": merged,
        "sources": {r["source"]: {"copied": len(r["copied"]), "errors": len(r["errors"])}
                    for r in results},
    }))
    posted = _alert_source_failures(results) if alert else []
    return {
        "copied": [c for r in results for c in r["copied"]],
        "errors": [e for r in results for e in r["errors"]],
        "live_count": local.get("live_count"), "merged_count": merged,
        "sources": results, "alerted": posted, "mirror_root": str(MIRROR_ROOT),
    }


def persist_transcript(rec):
    """Save verbatim text before marking seen; preserve existing note versions."""
    import hashlib
    text = (rec.get("transcript") or "").strip()
    if not text or rec.get("transcript_source") not in ("jpr_txt", "whisper_local"):
        raise ValueError("Only a successful, nonempty transcript can be persisted")
    source = Path(rec["rel"])
    date = source.parent.name
    stamp = source.stem.replace("-", "")
    digest = hashlib.sha256(text.encode()).hexdigest()[:16]
    # Content addressing makes retries idempotent and model revisions additive.
    target = TRANSCRIPT_DIR / f"JPR Voice Note {date} {stamp} - Transcript {digest}.md"
    TRANSCRIPT_DIR.mkdir(parents=True, exist_ok=True)
    body = (
        "---\n"
        f"date: {json.dumps(date)}\n"
        "type: voice-note\nsource: just-press-record\ntags: [voice-note, jpr]\n"
        f"recording: {json.dumps(rec['rel'])}\n"
        f"transcript_source: {rec['transcript_source']}\n"
        f"transcription_model: {json.dumps(Path(WHISPER_MODEL).name if rec['transcript_source'] == 'whisper_local' else 'JPR on-device')}\n"
        "created_from: jpr_recordings.py\n---\n\n"
        f"# JPR Voice Note {date} {stamp}\n\n"
        "## Transcript, verbatim\n\n" + text + "\n"
    )
    if target.exists():
        if target.read_text().split("## Transcript, verbatim\n\n", 1)[-1].strip() != text:
            raise RuntimeError("Existing transcript differs; refusing to overwrite")
    else:
        # Publish a fully written file atomically, without replacing any note.
        with tempfile.NamedTemporaryFile(mode="w", dir=TRANSCRIPT_DIR, suffix=".tmp", delete=False) as f:
            temp = Path(f.name)
            f.write(body)
        try:
            os.link(temp, target)
        except FileExistsError:
            if target.read_text().split("## Transcript, verbatim\n\n", 1)[-1].strip() != text:
                raise RuntimeError("Concurrent transcript differs; refusing to overwrite")
        finally:
            temp.unlink()
    return str(target)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["list", "peek", "mirror", "backlog"], nargs="?", default="list")
    ap.add_argument("--all", action="store_true", help="ignore state, emit every recording")
    ap.add_argument("--no-mark", action="store_true", help="do not mark emitted recordings as seen")
    ap.add_argument("--budget-sec", type=int, default=BACKLOG_BUDGET_SEC,
                    help="seconds of long-recording work for backlog")
    args = ap.parse_args()

    if args.cmd == "mirror":
        started = time.monotonic()
        result = mirror()
        left = BACKLOG_BUDGET_SEC - (time.monotonic() - started)
        if left > 0:
            result["long_recordings"] = transcribe_backlog(left)
        print(json.dumps(result, indent=2))
        return
    if args.cmd == "backlog":
        print(json.dumps(transcribe_backlog(args.budget_sec), indent=2))
        return

    new_only = not args.all
    if args.cmd == "peek":
        args.no_mark = True

    result = collect(new_only=new_only)

    if not args.no_mark and not args.all:
        state = load_state()
        for rec in result["recordings"]:
            if rec.get("transcript_source") in ("jpr_txt", "whisper_local") and rec.get("transcript"):
                try:
                    rec["transcript_path"] = persist_transcript(rec)
                except Exception as e:
                    result["errors"].append(f"Transcript persistence failed {rec['rel']}: {e}")
                    continue
                state["processed"][rec["rel"]] = {
                    "ts": rec["ts"],
                    "transcript_source": rec["transcript_source"],
                    "probable_test": rec["probable_test"],
                    "transcript_path": rec["transcript_path"],
                }
        save_state(state)

    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
