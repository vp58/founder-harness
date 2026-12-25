#!/usr/bin/env python3
"""
AI-search citation assets for a video, built locally before upload.

Covers the three metadata surfaces the publish pipeline was NOT filling, all of
which feed whether an AI search engine can read and cite the video:

  1. keyword file name   the .mp4 is renamed to a keyword slug BEFORE upload.
                         Neither YouTube nor Google documents this field, it
                         costs nothing, and the pipeline was shipping
                         "12009-final.mp4".
  2. real chapters       derived from the spoken transcript, so the first stamp
                         is 0:00, there are at least 3, and each is at least 10s
                         apart. Never invented: if the transcript cannot support
                         valid chapters, none are emitted.
Caption uploads are off until the owner approves uploading a custom
caption track. Uploading requires a broader YouTube scope and a deliberate per-channel
re-auth, and he chose not to do that. YouTube's own auto-captions stay in place
and are unaffected. Nothing here may attempt a caption upload or prompt for a
re-auth. The whisper SRT is a LOCAL INTERMEDIATE only: it exists so chapters can
be derived from real timestamps, and it never leaves the machine.

Transcription is ALWAYS local whisper.cpp per utilities/transcribe/SKILL.md.
No cloud speech API, no spend, nothing leaves the machine.

Subcommands:

  assets --video PATH --keyword "..." [--outdir DIR] [--max-chapters N]
      Transcribe the video once and emit everything derived from it. Prints JSON
      {transcript, chapters, chapter_count, chapters_reason, slug_name,
       duration_sec}. `chapters` is the semicolon string description.py takes.

  slug --keyword "..." [--suffix editable-templates]
      Just the keyword file name, no transcription. Prints JSON {slug_name}.

  rename --video PATH --keyword "..."
      Copy the video to its keyword file name next to itself and print the new
      path. The original is kept (renders are expensive; never destroy one).
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

WHISPER = "/opt/homebrew/bin/whisper-cli"
MODEL = str(Path.home() / ".cache/hyperframes/whisper/models/ggml-large-v3-turbo.bin")
FALLBACK_MODEL = str(Path.home() / ".cache/hyperframes/whisper/models/ggml-small.en.bin")
FFMPEG = "/opt/homebrew/bin/ffmpeg"
FFPROBE = "/opt/homebrew/bin/ffprobe"

MIN_CHAPTERS = 3
MIN_GAP_SEC = 10


def slugify(text, maxlen=70):
    s = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    while len(s) > maxlen and "-" in s:
        s = s.rsplit("-", 1)[0]
    return s or "video"


def slug_name(keyword, suffix=""):
    """Keyword-first .mp4 file name. Keyword leads, no ids, no dates in front."""
    base = slugify(keyword)
    if suffix:
        base = f"{base}-{slugify(suffix, 30)}"
    return f"{base}.mp4"


def duration_sec(path):
    p = subprocess.run([FFPROBE, "-v", "error", "-show_entries", "format=duration",
                        "-of", "default=nw=1:nk=1", str(path)],
                       capture_output=True, text=True, timeout=120)
    try:
        return float(p.stdout.strip())
    except Exception:  # noqa: BLE001
        return 0.0


def transcribe(video, outdir):
    """Local whisper.cpp. Returns (srt_path, segments, plain_text).

    segments is [{start, end, text}] in seconds. Raises on empty output, because
    whisper.cpp exits zero with no text on a bad WAV, which is a real failure.
    """
    video = str(video)
    if not os.path.isfile(video) or os.path.getsize(video) == 0:
        raise SystemExit(f"video missing or zero bytes: {video}")
    if not os.path.isfile(MODEL) and not os.path.isfile(FALLBACK_MODEL):
        raise SystemExit("no whisper model installed; see utilities/transcribe/SKILL.md")
    model = MODEL if os.path.isfile(MODEL) else FALLBACK_MODEL

    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    stem = outdir / (Path(video).stem + "-captions")
    wav = Path(tempfile.mkdtemp(prefix="videoseo-")) / "audio.wav"

    ff = subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-i", video,
                         "-vn", "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", str(wav)],
                        capture_output=True, text=True, timeout=1800)
    if ff.returncode != 0 or not wav.exists() or wav.stat().st_size == 0:
        raise SystemExit(f"audio extraction failed: {ff.stderr.strip()[:300]}")

    w = subprocess.run([WHISPER, "-m", model, "-f", str(wav),
                        "-osrt", "-oj", "-of", str(stem)],
                       capture_output=True, text=True, timeout=7200)
    srt = Path(str(stem) + ".srt")
    js = Path(str(stem) + ".json")
    if w.returncode != 0 or not srt.exists() or srt.stat().st_size == 0:
        raise SystemExit(f"whisper produced no captions: {w.stderr.strip()[:300]}")

    segments = []
    if js.exists():
        try:
            data = json.loads(js.read_text())
            for seg in data.get("transcription", []):
                off = seg.get("offsets") or {}
                segments.append({
                    "start": float(off.get("from", 0)) / 1000.0,
                    "end": float(off.get("to", 0)) / 1000.0,
                    "text": (seg.get("text") or "").strip(),
                })
        except Exception:  # noqa: BLE001
            segments = []
    if not segments:
        segments = parse_srt(srt)
    text = " ".join(s["text"] for s in segments).strip()
    if not text:
        raise SystemExit("transcript is empty; refusing to proceed")
    shutil.rmtree(wav.parent, ignore_errors=True)
    return str(srt), segments, text


def parse_srt(path):
    segs = []
    blocks = re.split(r"\n\s*\n", Path(path).read_text(errors="replace"))
    for b in blocks:
        m = re.search(r"(\d\d):(\d\d):(\d\d)[,.](\d+)\s*-->\s*(\d\d):(\d\d):(\d\d)[,.](\d+)", b)
        if not m:
            continue
        g = [int(x) for x in m.groups()]
        start = g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 1000.0
        end = g[4] * 3600 + g[5] * 60 + g[6] + g[7] / 1000.0
        txt = " ".join(ln.strip() for ln in b.strip().splitlines()[2:]).strip()
        if txt:
            segs.append({"start": start, "end": end, "text": txt})
    return segs


def _stamp(sec):
    sec = int(sec)
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def _label(text, words=7):
    t = re.sub(r"\s+", " ", (text or "").strip())
    t = re.sub(r"^(so|and|but|now|okay|ok|well|right|uh|um)[,\s]+", "", t, flags=re.I)
    parts = t.split(" ")[:words]
    lab = " ".join(parts).strip(" ,.;:-")
    lab = lab[:1].upper() + lab[1:] if lab else ""
    return lab.replace(chr(0x2014), ",")


def build_chapters(segments, total, max_chapters=8):
    """Real chapters from the transcript, or none at all.

    YouTube only renders chapters when the first stamp is 00:00, there are at
    least 3, and each is at least 10 seconds after the previous. Anything that
    cannot satisfy that returns ("", reason) rather than a fabricated list.
    """
    if not segments:
        return "", "no transcript segments"
    if total < MIN_GAP_SEC * MIN_CHAPTERS:
        return "", f"video too short for {MIN_CHAPTERS} chapters {MIN_GAP_SEC}s apart"

    target = max(MIN_CHAPTERS, min(max_chapters, int(total // 60) or MIN_CHAPTERS))
    step = total / target

    # Prefer a chapter to start where a SENTENCE starts, so the label reads as a
    # heading rather than a fragment cut out of the middle of a thought.
    # whisper.cpp often returns unpunctuated text, so sentence detection alone is
    # not enough. A segment also qualifies if it does not OPEN on a word that can
    # only continue a previous thought ("because", "it", "rather", "and").
    CONTINUERS = {
        "because", "but", "and", "so", "or", "if", "rather", "which", "that",
        "it", "its", "it's", "they", "them", "this", "these", "those", "he",
        "she", "we", "you", "i", "then", "also", "while", "when", "where",
        "though", "although", "however", "plus", "just", "there",
    }
    starts_sentence = set()
    for i, seg in enumerate(segments):
        prev = segments[i - 1]["text"].strip() if i else ""
        first = re.sub(r"[^a-z']", "", seg["text"].strip().lower().split(" ")[0] if seg["text"].strip() else "")
        if i == 0 or prev.endswith((".", "?", "!")) or (first and first not in CONTINUERS):
            starts_sentence.add(i)

    picks = []
    for i in range(target):
        want = i * step
        cand = None
        for idx, seg in enumerate(segments):
            if seg["start"] >= want and idx in starts_sentence and len(_label(seg["text"])) >= 12:
                cand = seg
                break
        if cand is None:
            for seg in segments:
                if seg["start"] >= want and len(_label(seg["text"])) >= 12:
                    cand = seg
                    break
        if cand is None:
            continue
        if picks and cand["start"] - picks[-1]["start"] < MIN_GAP_SEC:
            continue
        picks.append(cand)
    if not picks:
        return "", "no usable segment text for chapter labels"

    picks[0] = dict(picks[0], start=0.0)
    if len(picks) < MIN_CHAPTERS:
        return "", f"only {len(picks)} valid chapter markers, YouTube needs {MIN_CHAPTERS}"

    seen, out = set(), []
    for p in picks:
        lab = _label(p["text"])
        if not lab or lab.lower() in seen:
            continue
        seen.add(lab.lower())
        out.append(f"{_stamp(p['start'])} {lab}")
    if len(out) < MIN_CHAPTERS:
        return "", f"only {len(out)} distinct chapter labels, YouTube needs {MIN_CHAPTERS}"
    return ";".join(out), "ok"


def cmd_assets(args):
    outdir = args.outdir or str(Path(args.video).parent)
    total = duration_sec(args.video)
    _srt, segments, text = transcribe(args.video, outdir)
    chapters, reason = build_chapters(segments, total, args.max_chapters)
    tpath = Path(outdir) / (Path(args.video).stem + "-transcript.txt")
    tpath.write_text(text)
    print(json.dumps({
        "transcript": str(tpath),
        "chapters": chapters,
        "chapter_count": len(chapters.split(";")) if chapters else 0,
        "chapters_reason": reason,
        "slug_name": slug_name(args.keyword, args.suffix),
        "duration_sec": round(total, 1),
        "transcript_words": len(text.split()),
    }, indent=2))
    return 0


def cmd_rename(args):
    src = Path(args.video)
    dst = src.parent / slug_name(args.keyword, args.suffix)
    if dst.resolve() != src.resolve():
        shutil.copy2(src, dst)
    print(json.dumps({"path": str(dst), "slug_name": dst.name,
                      "original_kept": str(src)}, indent=2))
    return 0


def main():
    ap = argparse.ArgumentParser(description="AI-search citation assets for a video")
    sub = ap.add_subparsers(dest="cmd", required=True)

    a = sub.add_parser("assets")
    a.add_argument("--video", required=True)
    a.add_argument("--keyword", required=True)
    a.add_argument("--outdir", default="")
    a.add_argument("--suffix", default="")
    a.add_argument("--max-chapters", type=int, default=8)

    s = sub.add_parser("slug")
    s.add_argument("--keyword", required=True)
    s.add_argument("--suffix", default="")

    r = sub.add_parser("rename")
    r.add_argument("--video", required=True)
    r.add_argument("--keyword", required=True)
    r.add_argument("--suffix", default="")

    args = ap.parse_args()
    if args.cmd == "assets":
        sys.exit(cmd_assets(args))
    if args.cmd == "slug":
        print(json.dumps({"slug_name": slug_name(args.keyword, args.suffix)}, indent=2))
        sys.exit(0)
    if args.cmd == "rename":
        sys.exit(cmd_rename(args))


if __name__ == "__main__":
    main()
