#!/usr/bin/env python3
"""YourCompany daily video system, end-to-end entrypoint (SELF-HEALING).

ONE runnable command that drives the whole daily loop UP TO the approval gate and
is designed to ALWAYS ship a real video, never a raw FAILED line. The invariants
(never emit a raw failure; retry transient errors and fall back to
known-good assets):

  * FAIL-SAFE: every stage is wrapped so a recoverable error is caught and routed,
    never re-thrown as a red "FAILED" post into the approval thread.
  * FALL-BACK: the sheet queue is the primary source of work, but when it has no
    eligible/buildable row, OR the picked row's composition fails validation / QA /
    render, the runner falls back to an EVERGREEN rotation of registered,
    QA-known-good compositions (production.json -> evergreen_pool, least-recently-
    used first) so a real, proven feature video still ships that day.
  * RETRY: transient stage errors (render hiccup, ffmpeg derive, Drive upload,
    Discord post) retry with exponential backoff before the fall-back engages.
  * NO RAW FAILED: the run posts EITHER a real approval card (queue video or a
    rotation re-share) OR, only when even the whole evergreen pool cannot render,
    ONE deduped, human-readable soft notice (not a red FAILED, deduped so it does
    not repeat daily).

The pipeline still STOPS before YouTube and never posts to any social channel;
publishing is a separate, later, human-approved step. QA is fail-closed: a video
that fails QA is never saved or posted; instead the runner marks that composition
as needing a rebuild (so it is not re-picked daily) and rotates in an evergreen one.

Idempotent per day via a sentinel so an intra-day rerun does not double-produce.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import random
import re
import subprocess
import sys
import time
from pathlib import Path

VAULT = next((p for p in Path(__file__).resolve().parents if (p / "x_System").is_dir()), Path("__HARNESS_HOME__"))      # this folder, wherever it is
SKILL_DIR = VAULT / "x_System/Skills/marketing/channels/youtube/automation/yourco-daily"
PROD_CFG = SKILL_DIR / "scripts/production.json"
QUEUE = SKILL_DIR / "scripts/queue_picker.py"
QA_GATE = SKILL_DIR / "modules/qa/visual-v1/qa_gate.py"
# DERIVE resolves from the production.json hard-swap pointer (see _resolve_derive
# below), so repointing stages.multi_format.production swaps the strategy without
# editing this runner.
DISCORD_SEND = VAULT / "x_System/Scripts/notify.py"
MANIFEST_DIR = SKILL_DIR / "qa/manifests"
RUN_ROOT = SKILL_DIR / "runs"               # per-day working dirs + sentinels
EVERGREEN_STATE = RUN_ROOT / ".evergreen_state.json"   # per-comp last-used date
FORMAT_STATE = RUN_ROOT / ".format_state.json"         # per-FORMAT last-used date
BUILD_REQUESTS = RUN_ROOT / ".build_requests.json"     # (format, feature) pairs still missing
SOFTNOTICE_STATE = RUN_ROOT / ".softnotice_state.json"  # dedupe the soft heads-up
DISCORD_LIMIT_BYTES = 9_500_000             # stay under the ~10MB direct-upload cap

_cfg = json.loads(PROD_CFG.read_text())
RENDER_REPO = Path(_cfg["render_repo"])

_MF = _cfg.get("stages", {}).get("multi_format", {})
_MF_PROD = _MF.get("production", "modules/derive/ffmpeg-reframe-v1")
DERIVE = SKILL_DIR / _MF_PROD
if DERIVE.is_dir():
    DERIVE = DERIVE / "derive_formats.py"
NATIVE_VERTICAL_COMPS = _MF.get("native_vertical_comps", {})
NATIVE_SQUARE_COMPS = _MF.get("native_square_comps", {})

# Video-gen engine, resolved from the hard-swap pointer. studio-kit-v1
# builds and renders YourCompany Studio Kit projects (recipe hf-studio-cut, videos/<project>)
# through remote_render.py and gates them with final_delivery_gate.py. remotion-v1
# is kept intact on disk; repointing production.json back restores the old path.
_VG_PROD = _cfg.get("stages", {}).get("video_generation", {}).get(
    "production", "modules/videogen/remotion-v1")
STUDIO = "studio-kit" in _VG_PROD
STUDIO_VIDEOGEN = SKILL_DIR / _VG_PROD / "studio_videogen.py"
STUDIO_PROJECTS = VAULT / "videos"
ERRORS_CHANNEL = "100000000007366903"   # Discord #errors
DRY_RUN = False                          # set by main(); suppresses #errors noise
DRIVE_SYSTEM_FOLDER = _cfg["drive_system_folder_id"]
DRIVE_SHARED_DRIVE = _cfg["drive_shared_drive_id"]
GWS_ENV = {"GOOGLE_WORKSPACE_CLI_CONFIG_DIR": str(Path.home() / ".config/gws-work")}

# Self-heal config (with safe defaults so an older production.json still works).
EVERGREEN_POOL = (_cfg.get("studio_evergreen_pool", []) if STUDIO
                  else _cfg.get("evergreen_pool", []))
EVERGREEN_FEATURES = (_cfg.get("studio_evergreen_features", {}) if STUDIO
                      else _cfg.get("evergreen_features", {}))
EVERGREEN_FORMATS = (_cfg.get("studio_evergreen_formats", {}) if STUDIO
                     else _cfg.get("evergreen_formats", {}))
FORMAT_SLATE = _cfg.get("format_slate", [])
_FB = _cfg.get("fallback", {})
RENDER_ATTEMPTS = int(_FB.get("render_attempts", 2))
TRANSIENT_ATTEMPTS = int(_FB.get("transient_attempts", 3))
BACKOFF_BASE_SEC = float(_FB.get("backoff_base_sec", 5))
MAX_EVERGREEN_ATTEMPTS = int(_FB.get("max_evergreen_attempts", 3))
SOFTNOTICE_COOLDOWN_DAYS = int(_FB.get("softnotice_cooldown_days", 7))
UPLOAD_EVERGREEN_TO_DRIVE = bool(_FB.get("upload_evergreen_to_drive", False))
COMP_COOLDOWN_DAYS = int(_FB.get("comp_cooldown_days", 6))
# No-repeat policy: A composition that has ALREADY
# shipped is never shipped again. If that empties the pool the run ships NOTHING
# and soft-notices with .build_requests.json, because a duplicate is worse than a
# gap. Set false in production.json fallback to restore the old repeat behaviour.
NEVER_RESHIP = bool(_FB.get("never_reship_evergreen", True))

# Default Discord destination for the daily approval card. This is the YourCompany-video
# conversation thread. See the report for the rationale + how to redirect it.
DEFAULT_DISCORD_CHANNEL = "100000000003886332"


def log(msg: str) -> None:
    print(f"[{dt.datetime.now():%H:%M:%S}] {msg}", flush=True)


class QueueUnavailable(RuntimeError):
    """The queue sheet could not be READ at all (credential, schema, network).

    Distinct from an empty queue. This lane deliberately swallows every other
    error and exits 0 so a no-work day never posts a red alert, but a blind
    lane must NOT look like a quiet day: it exits non-zero so the wrapper
    alarms. Added so that failing jobs never exit 0 and
    report success.
    """


def run(cmd: list[str], cwd: Path | None = None, env: dict | None = None,
        timeout: int | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=str(cwd) if cwd else None,
                          env={**os.environ, **(env or {})},
                          capture_output=True, text=True, timeout=timeout)


def with_retry(label: str, fn, attempts: int, base: float = BACKOFF_BASE_SEC):
    """Run fn(); on any Exception, retry with exponential backoff up to `attempts`
    total tries. Re-raises the last exception if all tries fail. This is the RETRY
    fail-safe for transient stage errors (render hiccup, network, Drive, Discord)."""
    attempts = max(1, attempts)
    last = None
    for i in range(attempts):
        try:
            return fn()
        except Exception as e:  # noqa: BLE001
            last = e
            if i < attempts - 1:
                delay = base * (2 ** i)
                log(f"{label}: attempt {i + 1}/{attempts} failed ({e}); "
                    f"retrying in {delay:.0f}s")
                time.sleep(delay)
            else:
                log(f"{label}: all {attempts} attempts failed ({e})")
    raise last if last else RuntimeError(f"{label} failed")


def gws(cmd: list[str], json_payload: str | None = None, params: str | None = None,
        upload: str | None = None) -> dict:
    args = ["__HARNESS_HOME__/x_System/Scripts/gws"] + cmd
    if params:
        args += ["--params", params]
    if json_payload is not None:
        args += ["--json", json_payload]
    if upload is not None:
        args += ["--upload", upload]
    proc = run(args, env=GWS_ENV)
    if proc.returncode != 0:
        # Important: stdout carries the real Google API error; stderr is
        # usually just the keyring banner (see queue_picker.py for details).
        _detail = (proc.stdout or "").strip()
        _noise = (proc.stderr or "").strip()
        if _noise.splitlines() == ["Using keyring backend: keyring"]:
            _noise = ""
        raise RuntimeError("gws failed rc=%d: %s" % (
            proc.returncode,
            (_detail + (" | stderr: " + _noise if _noise else "")) or "no error text"))
    m = re.search(r"(\{.*\})", proc.stdout, re.DOTALL)
    if not m:
        raise RuntimeError(f"could not parse gws output: {proc.stdout[:300]}")
    return json.loads(m.group(1))


def discord(channel: str, message: str, files: list[str] | None = None) -> None:
    cmd = ["python3", str(DISCORD_SEND), "--channel-id", channel, "--message", message]
    if files:
        cmd += ["--files", ",".join(files)]
    p = run(cmd)
    if p.returncode != 0:
        raise RuntimeError(f"discord send failed: {p.stderr or p.stdout}")
    log(f"discord -> {channel}: {p.stdout.strip()[:120]}")


def slug_for(row: dict) -> str:
    feat = re.sub(r"[^a-z0-9]+", "-", (row.get("feature") or "video").lower()).strip("-")
    return f"yourco-{feat}"


# ── Composition-ID validation ───────────
# A bad composition id (e.g. a typo in the composition name) used to die deep
# inside the Remotion render and strand the claimed queue row in-progress. We now
# validate the requested composition exists in the Remotion registry BEFORE claiming
# a render, and fail the row cleanly with a clear, actionable error if it does not.

_ROOT_TSX = RENDER_REPO / "src/Root.tsx"


def is_studio_project(name: str) -> bool:
    p = STUDIO_PROJECTS / name
    return bool(name) and "/" not in name and (p / "hyperframes.json").exists() and (
        (p / "src/template.html").exists() or (p / "index.html").exists())


def valid_compositions() -> list[str]:
    """Return the buildable composition ids for the current engine: YourCompany Studio Kit
    project dirs under videos/ (studio-kit), else the Remotion Root.tsx ids."""
    if STUDIO:
        return sorted(d.name for d in STUDIO_PROJECTS.iterdir()
                      if d.is_dir() and not d.name.endswith("-vertical")
                      and is_studio_project(d.name))
    try:
        text = _ROOT_TSX.read_text()
    except OSError:
        return []
    return re.findall(r'id="([^"]+)"', text)


def assert_composition(composition: str) -> None:
    if STUDIO:
        if not is_studio_project(composition):
            raise RuntimeError(
                f"composition {composition!r} is NOT a YourCompany Studio Kit project: expected "
                f"{STUDIO_PROJECTS / (composition or '<blank>')} with hyperframes.json and "
                f"src/template.html (and a {composition}-vertical sibling). Fix the "
                f"queue row's composition column (D) to a Studio Kit project name.")
        return
    comps = valid_compositions()
    if not comps:
        log(f"WARNING: could not read composition registry at {_ROOT_TSX}; "
            f"skipping comp-id validation")
        return
    if composition not in comps:
        raise RuntimeError(
            f"composition {composition!r} is NOT registered in Remotion "
            f"({_ROOT_TSX}). Fix the queue row's composition value. "
            f"Registered ids: {', '.join(comps)}")


# ── Stage 1: pick (queue) ───────────────────────────────────

def pick_next_or_none() -> dict | None:
    """Claim the next eligible queue row, or return None when the queue has no
    eligible/buildable row (the drained-queue case). Never raises for 'no eligible
    rows'; that is a normal fall-back trigger, not an error."""
    # Dry runs PEEK (read-only, no claim) so a test never changes a sheet status.
    p = run(["python3", str(QUEUE), "peek" if DRY_RUN else "next"])
    out = (p.stdout or "").strip()
    # FAIL-CLOSED: rc 3 is an empty queue, a normal outcome.
    # ANY other non-zero means the picker could not read the sheet at all.
    # Treating that as "drained" made the lane fall through to the evergreen
    # path and report novelty-exhausted while it was actually blind (a
    # failure mode that disguises broken sheet reads as an empty queue).
    if p.returncode not in (0, 3):
        detail = ((p.stderr or "") + " " + out).strip()
        raise QueueUnavailable(
            f"queue picker FAILED rc={p.returncode} (this is NOT an empty "
            f"queue; nothing was claimed): {detail[-600:]}")
    m = re.search(r"(\{.*\})", out, re.DOTALL)
    if not m:
        # Clean exit with no JSON: genuinely nothing to hand back.
        log(f"queue picker returned no JSON on a clean exit (rc={p.returncode}): "
            f"{(p.stderr or out)[:200]}")
        return None
    row = json.loads(m.group(1))
    if "error" in row:
        log(f"queue: {row['error']} (drained); falling back to evergreen rotation")
        return None
    return row


def queue_set(vid: str, col: str, val: str) -> None:
    if DRY_RUN:
        log(f"dry run: would set {vid} {col}={val!r} (sheet NOT written)")
        return
    run(["python3", str(QUEUE), "set", vid, col, val])


# ── Evergreen rotation (the FALL-BACK) ──────────────────────

def _load_json(path: Path, default):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return default


def _days_since(date_str: str, then: str | None, default: int = 999) -> int:
    if not then:
        return default
    try:
        return (dt.date.fromisoformat(date_str) - dt.date.fromisoformat(then)).days
    except ValueError:
        return default


def format_of(comp: str) -> str:
    """Slate format this composition is shot in. Untagged comps are assumed to be
    the copied skeleton, which is the honest default given how the pool was built."""
    return EVERGREEN_FORMATS.get(comp, "template-a")


def missing_pairs(limit: int = 5) -> list[dict]:
    """(format, feature) pairs the library does NOT have. This is what actually
    creates variety; picking can only ever recombine what already exists."""
    have = {(format_of(c), EVERGREEN_FEATURES.get(c, c)) for c in EVERGREEN_POOL}
    feats = sorted({EVERGREEN_FEATURES.get(c, c) for c in EVERGREEN_POOL})
    out = []
    for fmt in FORMAT_SLATE:
        for feat in feats:
            if (fmt, feat) not in have:
                out.append({"format": fmt, "feature": feat})
    return out[:limit]


def pick_variant(exclude: set[str], date_str: str,
                 rng: random.Random | None = None) -> str | None:
    """Choose the next evergreen composition.

    NOT an LRU rotation. A weighted random draw biased hard toward novelty of
    FORMAT first and composition second, so the sequence never settles into a
    fixed cycle. The previous run's format is hard-excluded whenever two or more
    formats are genuinely available; when the pool is format-starved (for example,
    when most comps share one skeleton) that exclusion is skipped and the
    starvation is recorded rather than silently ignored.
    """
    rng = rng or random.Random()
    registered = set(valid_compositions())
    state = _load_json(EVERGREEN_STATE, {})
    fstate = _load_json(FORMAT_STATE, {})
    last_format = fstate.get("_last")

    cands = [c for c in EVERGREEN_POOL
             if c not in exclude and (not registered or c in registered)]
    if not cands:
        return None

    # Guard 1: never re-run a composition seen in the last COMP_COOLDOWN_DAYS,
    # while any alternative exists. Without this the format rule below collapses
    # onto the single non-skeleton video every other day.
    fresh = [c for c in cands
             if _days_since(date_str, state.get(c)) > COMP_COOLDOWN_DAYS]
    if NEVER_RESHIP:
        # Hard novelty gate: anything already shipped is out, permanently.
        never_shipped = [c for c in cands if not state.get(c)]
        if not never_shipped:
            log("NOVELTY-EXHAUSTED: every evergreen composition has already "
                "shipped. Refusing to re-ship a duplicate. Build a new "
                "composition (see .build_requests.json).")
            try:
                BUILD_REQUESTS.write_text(json.dumps(
                    {"as_of": date_str, "novelty_exhausted": True,
                     "format_starved": True,
                     "formats_present": sorted({format_of(c) for c in EVERGREEN_POOL}),
                     "next_to_build": missing_pairs()}, indent=2))
            except OSError:
                pass
            return None
        cands = never_shipped
    elif fresh:
        cands = fresh

    # Guard 2: anti-repetition rule (format-slate.md P0 #2). Never two consecutive
    # videos in the same format, but only when the pool can actually honour it.
    diverse = [c for c in cands if format_of(c) != last_format]
    starved = not diverse
    pool = cands if starved else diverse

    weights = []
    for c in pool:
        comp_age = min(_days_since(date_str, state.get(c)), 30)
        fmt_age = min(_days_since(date_str, fstate.get(format_of(c))), 30)
        # format novelty dominates; composition novelty breaks ties; jitter keeps
        # the ordering from ever hardening into a cycle.
        weights.append((1.0 + comp_age + 4.0 * fmt_age) * rng.uniform(0.6, 1.4))

    chosen = rng.choices(pool, weights=weights, k=1)[0]

    state[chosen] = date_str
    fstate[format_of(chosen)] = date_str
    fstate["_last"] = format_of(chosen)
    fstate["_format_starved"] = starved
    for path, blob in ((EVERGREEN_STATE, state), (FORMAT_STATE, fstate)):
        if DRY_RUN:  # a test pick must not burn the never-reship novelty state
            break
        try:
            path.write_text(json.dumps(blob, indent=2))
        except OSError:
            pass
    try:
        BUILD_REQUESTS.write_text(json.dumps(
            {"as_of": date_str, "format_starved": starved,
             "formats_present": sorted({format_of(c) for c in EVERGREEN_POOL}),
             "next_to_build": missing_pairs()}, indent=2))
    except OSError:
        pass
    if starved:
        log(f"FORMAT-STARVED: every candidate is format '{last_format}'. "
            f"Selection cannot create variety; build a new format "
            f"(see .build_requests.json).")
    return chosen


# Back-compat alias; the old name meant LRU, the new behaviour is a novelty draw.
pick_evergreen = pick_variant


def evergreen_row(comp: str, date_str: str) -> dict:
    feat = EVERGREEN_FEATURES.get(comp, re.sub(r"(MCP60|API60|60)?Framed$", "", comp))
    return {
        "video_id": f"evg-{date_str}",
        "feature": feat,
        "composition": comp,
        "topic": f"{feat} in YourCompany",
        "embed_url": "",
        "_source": "evergreen",
        "_format": format_of(comp),
    }


# ── Stage 2: render master + derivatives ────────────────────

def render_master(composition: str, out_path: Path) -> None:
    log(f"rendering master {composition} -> {out_path.name} (foreground)")
    if out_path.exists():
        try:
            out_path.unlink()
        except OSError:
            pass
    p = run(["npx", "remotion", "render", "src/index.ts", composition,
             str(out_path), "--log=error"], cwd=RENDER_REPO, timeout=1800)
    if p.returncode != 0 or not out_path.exists() or out_path.stat().st_size == 0:
        raise RuntimeError(f"master render failed: {p.stderr[-400:] or p.stdout[-400:]}")
    log(f"master ok: {out_path.stat().st_size // 1024} KB")


def derive(master: Path, out_dir: Path, slug: str, composition: str = "") -> dict:
    """Build the vertical + square. With remotion-native-v2 the vertical is a
    NATIVE portrait Remotion render, not a padded 16:9 master; the module falls
    back to the blurred-fill reframe if no native portrait comp exists so the run
    still ships. Any fallback is reported to Discord #errors, never swallowed."""
    log("deriving social formats (vertical + square)")
    cmd = ["python3", str(DERIVE), "--master", str(master),
           "--out-dir", str(out_dir), "--slug", slug]
    if "remotion-native" in str(DERIVE):
        cmd += ["--composition", composition,
                "--render-repo", str(RENDER_REPO),
                "--native-vertical-comps", json.dumps(NATIVE_VERTICAL_COMPS),
                "--native-square-comps", json.dumps(NATIVE_SQUARE_COMPS)]
    p = run(cmd, timeout=2400)
    if p.returncode != 0:
        raise RuntimeError(f"derive failed: {p.stderr or p.stdout}")
    out = json.loads(re.search(r"(\{.*\})", p.stdout, re.DOTALL).group(1))
    log(f"vertical={out.get('vertical_mode', 'derived')} "
        f"square={out.get('square_mode', 'derived')}")
    for w in out.get("warnings", []):
        log(f"derive warning: {w}")
    if out.get("vertical_mode") == "derived-fallback" and not DRY_RUN:
        notify_errors(
            f":warning: YourCompany video-daily {composition or slug}: vertical shipped as a "
            f"blurred-fill reframe, not a native portrait render. "
            f"{'; '.join(out.get('warnings', []))[:600]}")
    return out


def notify_errors(text: str) -> None:
    """Best effort report to Discord #errors. Never fails the run."""
    try:
        run(["python3", str(DISCORD_SEND), "--channel-id", ERRORS_CHANNEL,
             "--message", text], timeout=120)
    except Exception as exc:  # noqa: BLE001
        log(f"could not notify #errors: {exc}")


# ── Stage 3: QA gate (fail-closed) ──────────────────────────

def qa_gate(master: Path, qa_dir: Path, composition: str, strict: bool) -> dict:
    manifest = MANIFEST_DIR / f"{composition}.json"
    cmd = ["python3", str(QA_GATE), "--video", str(master),
           "--out-dir", str(qa_dir), "--samples", "24"]
    if manifest.exists():
        cmd += ["--manifest", str(manifest)]
    if strict:
        cmd += ["--strict"]
    p = run(cmd, timeout=600)
    report = {}
    rp = qa_dir / "qa_report.json"
    if rp.exists():
        report = json.loads(rp.read_text())
    report["_exit"] = p.returncode
    report["_manifest_used"] = manifest.exists()
    return report


def qa_passed(report: dict) -> bool:
    return report.get("_exit", 1) == 0 and report.get("result") == "PASS"


# ── Stage 4: save to Drive (flat, cleanly-named, no dated subfolder) ─────────

def clean_drive_name(row: dict, date_str: str, fmt: str, ext: str = "mp4") -> str:
    feat = (row.get("feature") or "Video").strip()
    aspect = {"master": "16x9", "vertical": "9x16", "square": "1x1"}.get(fmt, fmt)
    return f"YourCompany {feat} - {aspect} - {date_str}.{ext}"


def drive_upload(local: Path, parent_id: str, mime: str, name: str | None = None) -> dict:
    return gws(["drive", "files", "create"],
               params=json.dumps({"supportsAllDrives": True,
                                  "fields": "id,name,webViewLink"}),
               json_payload=json.dumps({"name": name or local.name,
                                        "parents": [parent_id]}),
               upload=str(local))


# ── Stage 5: Discord approval card + social draft copy ──────

def compress_for_discord(src: Path, dst: Path) -> Path | None:
    if src.stat().st_size <= DISCORD_LIMIT_BYTES:
        return src
    log("master over Discord cap, compressing with ffmpeg")
    p = run(["ffmpeg", "-nostats", "-hide_banner", "-loglevel", "error", "-y",
             "-i", str(src), "-vf", "scale=1280:720", "-c:v", "libx264",
             "-crf", "30", "-preset", "fast", "-c:a", "aac", "-b:a", "96k", str(dst)])
    if p.returncode == 0 and dst.exists() and 0 < dst.stat().st_size <= DISCORD_LIMIT_BYTES:
        return dst
    return None


def draft_social_copy(row: dict, drive_link: str, out_file: Path) -> dict:
    feat = row.get("feature", "this feature")
    topic = row.get("topic", feat)
    base = f"See how YourCompany handles {feat}. {topic}".strip()
    drafts = {
        "youtube_title": f"YourCompany: {feat}",
        "youtube_description": f"{base}\n\nLearn more at company.example",
        "linkedin": f"{base} A quick look at how teams run {feat} in YourCompany. company.example",
        "tiktok": f"{base} #YourCompany #workflow #automation",
        "x": f"{base} company.example",  # NO leading thread-position number (e.g. no '1/').
        "instagram": f"{base} Link in bio. #YourCompany",
        "facebook": base,
        "_note": "DRAFTS ONLY. Nothing is posted by this script. Any X/Twitter post "
                 "must go through the gated blotato post.py, never the ungated MCP tool. "
                 "No leading thread-position numbers on X.",
        "_drive": drive_link,
    }
    out_file.write_text(json.dumps(drafts, indent=2))
    return drafts


# ── Deduped soft notice (only for a truly unrecoverable day) ─

def soft_notice(channel: str, signature: str, message: str, date_str: str,
                dry_run: bool) -> bool:
    """Post ONE human-readable heads-up, deduped so it does not repeat daily. Posts
    only if the signature changed since last time OR the cooldown has elapsed.
    Returns True if it posted. This is NEVER a red FAILED line."""
    state = _load_json(SOFTNOTICE_STATE, {})
    last_sig = state.get("signature")
    last_date = state.get("date", "")
    within_cooldown = False
    if last_date:
        try:
            days = (dt.date.fromisoformat(date_str) - dt.date.fromisoformat(last_date)).days
            within_cooldown = days < SOFTNOTICE_COOLDOWN_DAYS
        except ValueError:
            within_cooldown = False
    if dry_run:
        log("dry run: soft notice NOT posted and dedupe state NOT written. Text:\n" + message)
        return True
    if last_sig == signature and within_cooldown:
        log(f"soft notice suppressed (deduped; same signature within "
            f"{SOFTNOTICE_COOLDOWN_DAYS}d): {signature}")
        return False
    try:
        with_retry("softnotice", lambda: discord(channel, message[:1800]),
                   TRANSIENT_ATTEMPTS)
    except Exception as e:  # noqa: BLE001
        log(f"soft notice send failed after retries: {e}")
        return False
    state.update({"signature": signature, "date": date_str})
    try:
        SOFTNOTICE_STATE.write_text(json.dumps(state, indent=2))
    except OSError:
        pass
    log(f"soft notice posted: {signature}")
    return True


# ── Produce one candidate (render -> derive -> QA) ──────────

def produce_and_qa(comp: str, slug: str, run_dir: Path, strict: bool) -> tuple:
    """Render + derive + QA one composition, with retry on the transient stages.
    Returns (ok: bool, master: Path, derivatives: dict, report: dict). ok is False
    only for a clean QA fail; transient render/derive errors raise after retries."""
    if STUDIO:
        return produce_and_qa_studio(comp, slug, run_dir)
    master = run_dir / f"{slug}.mp4"
    with_retry(f"render {comp}", lambda: render_master(comp, master), RENDER_ATTEMPTS)
    derivatives = with_retry(f"derive {comp}",
                             lambda: derive(master, run_dir, slug, comp),
                             TRANSIENT_ATTEMPTS)
    qa_dir = run_dir / "qa"
    report = qa_gate(master, qa_dir, comp, strict)
    return qa_passed(report), master, derivatives, report


def produce_and_qa_studio(comp: str, slug: str, run_dir: Path) -> tuple:
    """YourCompany Studio Kit path: build, render native 16:9 + 9:16, run
    final_delivery_gate on both, derive the square. The module is fail-closed; a
    gate failure comes back as ok=False (clean QA fail, row -> needs-rebuild), a
    build/render failure raises after retries (row -> needs-rebuild with the error)."""
    # Renders live under ~/VideoWork (create/video SKILL.md storage rule), not in the vault.
    render_dir = Path.home() / "VideoWork/yourco-daily" / run_dir.name
    render_dir.mkdir(parents=True, exist_ok=True)

    def once():
        p = run(["python3", str(STUDIO_VIDEOGEN), "--project", comp,
                 "--out-dir", str(render_dir), "--slug", slug], timeout=4 * 5400)
        m = re.search(r"(\{.*\})", p.stdout or "", re.DOTALL)
        if not m:
            raise RuntimeError(f"studio videogen gave no JSON rc={p.returncode}: "
                               f"{(p.stderr or p.stdout)[-600:]}")
        out = json.loads(m.group(1))
        err = out.get("error") or ""
        if not out.get("ok") and "final_delivery_gate FAILED" not in err:
            raise RuntimeError(err or f"studio videogen rc={p.returncode}")
        return out
    out = with_retry(f"studio render {comp}", once, RENDER_ATTEMPTS)
    (run_dir / "studio_videogen.json").write_text(json.dumps(out, indent=2))
    ok = bool(out.get("ok"))
    report = {"result": "PASS" if ok else "FAIL", "_exit": 0 if ok else 1,
              "_manifest_used": False, "engine": "studio-kit-v1",
              "gates": {k: g.get("exit") for k, g in out.get("gates", {}).items()},
              "warnings": out.get("warnings", []), "error": out.get("error")}
    qa_dir = run_dir / "qa"
    qa_dir.mkdir(exist_ok=True)
    (qa_dir / "qa_report.json").write_text(json.dumps(report, indent=2))
    derivatives = {"vertical": out.get("vertical"), "square": out.get("square"),
                   "vertical_mode": out.get("vertical_mode"),
                   "square_mode": out.get("square_mode")}
    return ok, Path(out.get("master") or run_dir / f"{slug}.mp4"), derivatives, report


def finalize(row: dict, comp: str, source: str, master: Path, derivatives: dict,
             report: dict, run_dir: Path, date_str: str, channel: str,
             slug: str, qa_visual_ack: bool) -> dict:
    """QA passed. Save to Drive (queue rows, or evergreen if configured), post the
    approval card (with retry), and update queue status. Returns the summary dict."""
    qa_dir = run_dir / "qa"
    uploaded: dict = {}
    drive_link = _cfg.get("drive_system_folder_link") or (
        f"https://drive.google.com/drive/folders/{DRIVE_SYSTEM_FOLDER}")

    do_upload = source == "queue" or UPLOAD_EVERGREEN_TO_DRIVE
    if do_upload:
        for key, path in [("master", master),
                          ("vertical", Path(derivatives["vertical"])),
                          ("square", Path(derivatives["square"]))]:
            up = with_retry(
                f"drive upload {key}",
                lambda p=path, k=key: drive_upload(
                    p, DRIVE_SYSTEM_FOLDER, "video/mp4",
                    name=clean_drive_name(row, date_str, k)),
                TRANSIENT_ATTEMPTS)
            uploaded[key] = up.get("webViewLink")
        if source == "queue":
            vid = row["video_id"]
            for col, ok in [("master_status", "in-drive"),
                            ("derivatives_status", "in-drive")]:
                queue_set(vid, col, ok)
        log(f"saved to Drive (flat): {drive_link}")
    else:
        log("evergreen rotation: skipping Drive upload (already curated in Drive)")

    drafts_file = run_dir / "social_drafts.json"
    draft_social_copy(row, drive_link, drafts_file)

    send_master = compress_for_discord(master, run_dir / f"{slug}-discord.mp4")
    files = [str(send_master)] if send_master else None

    if source == "queue":
        header = f"YourCompany daily video ready for approval ({date_str})"
        tail = "NOT published to YouTube. Approve here to move to the publish step."
    else:
        header = (f"YourCompany daily video ready ({date_str}) - rotation re-share "
                  f"(fresh queue is empty; showing a proven feature video). "
                  f"Add buildable rows to the Content Queue to refresh the lineup.")
        tail = "NOT published to YouTube. Approve here to move to the publish step."

    lines = [header, "",
             f"Video: {row.get('video_id')} - {row.get('feature')}  (composition {comp})",
             f"QA: PASS (manifest_used={report.get('_manifest_used')}, "
             f"warnings={report.get('warnings')}). Visual spot-check frames: {qa_dir}"]
    if uploaded:
        lines += [f"Drive folder: {drive_link}",
                  f"Master: {uploaded.get('master')}",
                  f"Shorts/Reels/TikTok (vertical): {uploaded.get('vertical')}",
                  f"X (square): {uploaded.get('square')}"]
    else:
        lines += [f"Drive folder: {drive_link} (rotation re-share; not re-uploaded)"]
    lines += ["", f"Social copy drafted (NOT posted): {drafts_file}", tail]
    card = "\n".join(lines)
    if not files:
        card += ("\n\n(Master too large for direct Discord upload even after "
                 "compression; use the Drive link.)")

    with_retry("discord card", lambda: discord(channel, card, files=files),
               TRANSIENT_ATTEMPTS)

    if source == "queue":
        vid = row["video_id"]
        queue_set(vid, "status", "awaiting-approval")
        if qa_visual_ack:
            queue_set(vid, "notes", "visual spot-check acknowledged at production")

    return {"result": "AWAITING_APPROVAL", "source": source,
            "video_id": row.get("video_id"), "feature": row.get("feature"),
            "composition": comp, "slug": slug, "discord_channel": channel,
            "drive": {"folder": drive_link, "files": uploaded} if uploaded else
            {"folder": drive_link, "note": "rotation re-share, not re-uploaded"},
            "qa": {"result": report.get("result"), "warnings": report.get("warnings"),
                   "manifest_used": report.get("_manifest_used"),
                   "contact_sheet_dir": str(qa_dir)}}


# ── Orchestrator ────────────────────────────────────────────

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=dt.date.today().isoformat())
    ap.add_argument("--discord-channel", default=DEFAULT_DISCORD_CHANNEL)
    ap.add_argument("--strict-qa", action="store_true")
    ap.add_argument("--qa-visual-ack", action="store_true")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--dry-run", action="store_true",
                    help="pick + render + QA only; skip Drive upload and Discord post")
    ap.add_argument("--no-evergreen", action="store_true",
                    help="disable the evergreen fall-back (queue-only; for testing)")
    ap.add_argument("--composition", default="",
                    help="force this composition instead of picking (testing only)")
    args = ap.parse_args()

    global DRY_RUN
    DRY_RUN = args.dry_run

    date_str = args.date
    channel = args.discord_channel
    run_dir = RUN_ROOT / date_str
    run_dir.mkdir(parents=True, exist_ok=True)
    sentinel = run_dir / "DONE.json"
    if sentinel.exists() and not args.force:
        log(f"sentinel present for {date_str}; already produced. Use --force to rerun.")
        print(sentinel.read_text())
        return 0

    summary = {"date": date_str, "stopped_before_youtube": True, "attempts": []}
    tried_comps: set[str] = set()

    def record(comp, source, outcome, extra=""):
        summary["attempts"].append({"composition": comp, "source": source,
                                     "outcome": outcome, "detail": extra[:300]})

    # ---- 0) Forced composition (testing the render/derive contract only) ----
    if args.composition:
        comp = args.composition
        erow = evergreen_row(comp, date_str)
        slug = slug_for(erow)
        log(f"FORCED composition {comp}")
        ok, master, derivatives, report = produce_and_qa(
            comp, slug, run_dir, args.strict_qa)
        summary["result"] = "FORCED_QA_PASS" if ok else "FORCED_QA_FAIL"
        summary["composition"] = comp
        summary["derivatives"] = derivatives
        record(comp, "forced", summary["result"])
        print(json.dumps(summary, indent=2))
        return 0 if ok else 1

    # ---- 1) Try the sheet queue first (primary source of work) ----
    try:
        row = pick_next_or_none()
    except QueueUnavailable:
        raise  # blind lane, never disguised as a drained queue
    except Exception as e:  # noqa: BLE001
        log(f"queue pick raised unexpectedly ({e}); falling back to evergreen")
        row = None

    if row is not None:
        vid = row["video_id"]
        comp = row["composition"]
        slug = slug_for(row)
        tried_comps.add(comp)
        log(f"picked {vid} ({row.get('feature')}) comp={comp}")
        try:
            assert_composition(comp)
            ok, master, derivatives, report = produce_and_qa(
                comp, slug, run_dir, args.strict_qa)
            if ok:
                if args.dry_run:
                    record(comp, "queue", "DRY_RUN_QA_PASS")
                    summary["result"] = "DRY_RUN_OK"
                    print(json.dumps(summary, indent=2))
                    return 0
                fin = finalize(row, comp, "queue", master, derivatives, report,
                               run_dir, date_str, channel, slug, args.qa_visual_ack)
                summary.update(fin)
                record(comp, "queue", "AWAITING_APPROVAL")
                sentinel.write_text(json.dumps(summary, indent=2))
                log("done: queue video awaiting approval.")
                print(json.dumps(summary, indent=2))
                return 0
            # QA failed cleanly: do NOT groundhog. Mark the comp needs-rebuild so it
            # is not re-picked daily, then fall through to evergreen.
            record(comp, "queue", "QA_FAILED", str(report.get("error") or ""))
            queue_set(vid, "status", "needs-rebuild")
            queue_set(vid, "notes",
                      "QA gate FAILED; needs a composition rebuild before requeue. "
                      f"See run {date_str} qa_report.json")
            log(f"queue comp {comp} FAILED QA; marked needs-rebuild; rotating in "
                f"an evergreen video instead")
        except Exception as e:  # noqa: BLE001
            # Bad comp id or render/derive exhausted retries. Reset the row so it is
            # not stranded in-progress, mark it needs-rebuild, fall through.
            record(comp, "queue", "RENDER_OR_VALIDATION_FAILED", str(e))
            queue_set(vid, "status", "needs-rebuild")
            queue_set(vid, "master_status", "pending")
            queue_set(vid, "notes", f"render/validation failed: {e}"[:500])
            log(f"queue comp {comp} failed to render/validate ({e}); marked "
                f"needs-rebuild; rotating in an evergreen video instead")

    # ---- 2) FALL-BACK: evergreen rotation so a real video still ships ----
    if not args.no_evergreen:
        for _ in range(MAX_EVERGREEN_ATTEMPTS):
            comp = pick_evergreen(tried_comps, date_str)
            if not comp:
                break
            tried_comps.add(comp)
            erow = evergreen_row(comp, date_str)
            slug = slug_for(erow)
            log(f"evergreen fall-back: producing {comp} ({erow['feature']})")
            try:
                ok, master, derivatives, report = produce_and_qa(
                    comp, slug, run_dir, args.strict_qa)
            except Exception as e:  # noqa: BLE001
                record(comp, "evergreen", "RENDER_FAILED", str(e))
                log(f"evergreen {comp} render failed after retries ({e}); trying next")
                continue
            if not ok:
                record(comp, "evergreen", "QA_FAILED", str(report.get("error") or ""))
                log(f"evergreen {comp} unexpectedly failed QA; trying next")
                continue
            if args.dry_run:
                record(comp, "evergreen", "DRY_RUN_QA_PASS")
                summary["result"] = "DRY_RUN_OK"
                summary["composition"] = comp
                summary["source"] = "evergreen"
                summary["format"] = format_of(comp)
                print(json.dumps(summary, indent=2))
                return 0
            fin = finalize(erow, comp, "evergreen", master, derivatives, report,
                           run_dir, date_str, channel, slug, args.qa_visual_ack)
            summary.update(fin)
            summary["format"] = format_of(comp)
            summary["build_requests"] = missing_pairs(3)
            record(comp, "evergreen", "AWAITING_APPROVAL")
            sentinel.write_text(json.dumps(summary, indent=2))
            log("done: evergreen rotation video shipped (awaiting approval).")
            print(json.dumps(summary, indent=2))
            return 0

    # ---- 3) Truly unrecoverable: ONE deduped soft notice, never a red FAILED ----
    signature = "no-buildable-work" if row is None else "all-candidates-failed"
    # Errors must name the exact failure, link the source, and say exactly what is
    # missing (vault rules "Show visible errors" + "Blocking errors need unblock
    # steps"). Never a generic "could not render".
    sheet_url = (f"https://docs.google.com/spreadsheets/d/{_cfg['sheet_id']}"
                 f"/edit#gid={_cfg.get('sheet_tab_queue_gid', 0)}")
    attempts_txt = "; ".join(
        f"{a.get('composition')} ({a.get('source')}): {a.get('outcome')} {a.get('detail', '')}".strip()
        for a in summary.get("attempts", [])) or "none (nothing was eligible to try)"
    try:
        nxt = json.loads(BUILD_REQUESTS.read_text()).get("next_to_build", [])[:5]
    except Exception:
        nxt = []
    nxt_txt = ", ".join(f"{n.get('feature')} ({n.get('format')})" for n in nxt) or "n/a"
    msg = (
        f"YourCompany daily video run {date_str}: no video produced.\n"
        f"Queue sheet: {sheet_url}\n"
        f"Queue result: no row with status blank/ready/pending/failed AND a "
        f"composition. Rows waiting on you are status awaiting-approval; feature "
        f"rows marked backlog have no composition.\n"
        f"Evergreen: {'NOVELTY-EXHAUSTED, all ' + str(len(EVERGREEN_POOL)) + ' pool comps already shipped (runs/.evergreen_state.json)' if not summary.get('attempts') else 'every candidate failed'}.\n"
        f"Attempts: {attempts_txt}\n"
        f"Missing: a {'YourCompany Studio Kit project name in column D' if STUDIO else 'registered composition'} for a backlog row, or approval of an "
        f"awaiting-approval row. Next to build: {nxt_txt}.\n"
        f"Log: x_System/Assistant/logs/yourco-video-daily.log (deduped 7 days)."
    )
    posted = soft_notice(channel, signature, msg, date_str, args.dry_run)
    summary["result"] = "SOFT_NOTICE" if posted else "SOFT_NOTICE_SUPPRESSED"
    if not args.dry_run:
        sentinel.write_text(json.dumps(summary, indent=2))
    log(f"no video produced; soft notice {'posted' if posted else 'suppressed (deduped)'}")
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except QueueUnavailable as e:
        # FAIL CLOSED: the queue could not be read. A blind lane must alarm,
        # not exit 0 like a quiet day.
        log(f"QUEUE UNAVAILABLE, failing loudly: {e}")
        raise SystemExit(1)
    except Exception as e:  # noqa: BLE001
        # Absolute last resort: never crash out to the wrapper (which would post a
        # red rotating-light to #errors). Log and exit 0 so the day is handled.
        log(f"UNEXPECTED top-level error, handled without a FAILED post: {e}")
        raise SystemExit(0)
