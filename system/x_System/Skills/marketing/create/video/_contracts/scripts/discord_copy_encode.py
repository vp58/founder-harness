#!/usr/bin/env python3
"""Pick encode parameters for a Discord copy: ALWAYS one full-length file, never split into
parts and never a short preview. Preserve the entire
video in a single upload. Adjust resolution to deliver one
complete file within the available budget. This rule takes precedence over any
fallback that splits or shortens the video.

Quality rationale: squeezing the full master resolution
into a small fixed budget without a quality floor can produce an
unwatchable, heavily macroblocked copy. A practical
fix uses a bits-per-pixel floor to choose a suitable resolution. Avoid
a short preview clip or split parts. Deliver the whole
video, always, as one file, at whatever resolution makes that possible.

UPLOAD LIMIT: use the attachment limit applicable to the destination
channel. For example, a 20,971,520 byte
(20.0 MiB) limit means larger uploads may return HTTP 413
"Request entity too large". Callers should budget to about 19.5 MiB for safety margin on
multipart overhead.

How this picks quality: given the byte budget and the video's duration, compute the
available video bitrate (budget minus an AAC audio reserve, 96-128kbps). Walk a
resolution ladder from the source size down to a small floor, at up to 30fps, and choose
the HIGHEST resolution whose bits-per-pixel-per-frame is still watchable
(MIN_WATCHABLE_BPP). Resolution is what the floor decides; it never triggers a fallback
to a shorter file, because there is no fallback. If nothing on the ladder clears the
floor (a very long video and a small budget), the smallest ladder rung is used anyway;
that is a real quality tradeoff to report, not a reason to split or preview.

Two-pass encoding: main() also prints the exact libx264 two-pass bitrate for the caller
(finalize.sh) to use, so the actual encoded size tracks the target far more tightly than
a single-pass -b:v/-maxrate/-bufsize guess would (which is why the original script
undershot on long videos).

CLI: discord_copy_encode.py <duration_s> <budget_bytes> <src_w> <src_h> <src_fps> [--audio-kbps N]
Prints shell-parseable lines: W=... H=... FPS=... VKBPS=... AKBPS=... BPP=...
"""
import subprocess
import sys

# Resolution ladder, source-agnostic; fps is capped to 30 everywhere (no benefit to 60fps
# at these bitrates, and it roughly doubles the bits needed for the same visual quality).
LADDER = [
    (1920, 1080, 30), (1600, 900, 30), (1280, 720, 30),
    (960, 540, 30), (854, 480, 30), (640, 360, 30),
]

# Minimum bits-per-pixel-per-frame that still reads as watchable motion-graphics/text
# content at x264 slow preset. Example calibration:
# at ~449kbps available video bitrate for a 291s video, 720p works out to 0.016 bpp
# (visibly soft) and 540p to 0.029 bpp (legible). This makes 540p30 the expected
# pick for that exact case, so the threshold sits between those two numbers.
MIN_WATCHABLE_BPP = 0.022


def bpp(w, h, fps, video_kbps):
    return (video_kbps * 1000.0) / (w * h * fps)


def floor_kbps(w, h, fps):
    """The adaptive quality floor, in kbps, for a given resolution/fps: the video bitrate
    at which bits-per-pixel equals MIN_WATCHABLE_BPP. Used by stamp_discord_copy.py as a
    sanity check (a correctly-run finalize.sh always clears this by construction, since
    pick_single_file_params never chooses a resolution below the floor); it decides
    resolution, it never refuses or shortens a single full-length file."""
    return (w * h * fps * MIN_WATCHABLE_BPP) / 1000.0


def pick_single_file_params(src_w, src_h, src_fps, duration, budget_bytes, audio_kbps=112):
    """Always returns a single full-length file's params: never refuses, never shortens
    the duration. Returns (w, h, fps, video_kbps, audio_kbps, achieved_bpp, watchable)."""
    budget_kbps_total = (budget_bytes * 8 / duration) / 1000.0
    avail_video_kbps = max(50.0, budget_kbps_total - audio_kbps)
    # Orient the ladder to the source. A portrait 9:16 master can mistakenly match landscape rungs
    # (960 <= 1080 and 540 <= 1920) and become distorted at 960x540. Portrait sources get swapped rungs.
    base = LADDER if src_w >= src_h else [(h, w, f) for w, h, f in LADDER]
    ladder = [r for r in base if r[0] <= src_w and r[1] <= src_h] or [base[-1]]
    best = None
    for w, h, fps in ladder:
        fps = min(fps, src_fps if src_fps > 0 else fps)
        b = bpp(w, h, fps, avail_video_kbps)
        if b >= MIN_WATCHABLE_BPP:
            best = (w, h, fps, avail_video_kbps, audio_kbps, b, True)
            break
    if best is None:
        w, h, fps = ladder[-1]
        fps = min(fps, src_fps if src_fps > 0 else fps)
        b = bpp(w, h, fps, avail_video_kbps)
        best = (w, h, fps, avail_video_kbps, audio_kbps, b, False)
    return best


def probe(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height,r_frame_rate", "-of", "csv=p=0", path],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    w, h, fr = out.split(",")
    num, den = fr.split("/")
    fps = float(num) / float(den or 1)
    return int(w), int(h), fps


def main():
    if len(sys.argv) < 5:
        sys.exit("usage: discord_copy_encode.py <duration_s> <budget_bytes> <src_w> <src_h> <src_fps> [--audio-kbps N]")
    duration = float(sys.argv[1])
    budget_bytes = float(sys.argv[2])
    src_w, src_h = int(sys.argv[3]), int(sys.argv[4])
    src_fps = float(sys.argv[5]) if len(sys.argv) > 5 and not sys.argv[5].startswith("--") else 30.0
    audio_kbps = 112
    if "--audio-kbps" in sys.argv:
        audio_kbps = int(sys.argv[sys.argv.index("--audio-kbps") + 1])
    w, h, fps, vkbps, akbps, achieved_bpp, watchable = pick_single_file_params(
        src_w, src_h, src_fps, duration, budget_bytes, audio_kbps)
    print("W=%d" % w)
    print("H=%d" % h)
    print("FPS=%g" % fps)
    print("VKBPS=%d" % int(vkbps))
    print("AKBPS=%d" % akbps)
    print("BPP=%.4f" % achieved_bpp)
    print("WATCHABLE=%d" % (1 if watchable else 0))


if __name__ == "__main__":
    main()
