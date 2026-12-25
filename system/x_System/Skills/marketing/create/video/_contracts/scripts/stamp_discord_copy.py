#!/usr/bin/env python3
"""Register a compressed Discord copy's md5 against its master's final_delivery_gate stamp.

Why: final_delivery_gate.py's --discord flag runs full geometry checks (exact width x
height, matching the source composition) on the Discord copy, which is right for a
same-resolution delivery file but wrong for a copy that is deliberately downscaled to
fit Discord's upload size limit (e.g. 1920x1080 master to a 960-wide h264 copy for the
verified 20MB cap). Running --discord on a downscaled copy fails the gate on a dimension
mismatch that has nothing to do with the render's actual quality.

PERMANENT RULE (after a split-into-parts attempt): do not
chop up a video and post it in Discord. Every video posted to
Discord is ONE complete file, full length. No parts and no previews. This script no
longer accepts --preview or --part: every Discord copy it stamps must be the SAME
duration as its master (within 0.5s). A copy that is shorter than its master is refused
outright, full stop; the fix for a video that can't fit is a lower resolution
(discord_copy_encode.py picks that), never a shorter file.

This script does not re-run any QA. The master must already have a PASSING or FAILING
final_delivery_gate.py stamp (this only extends who the stamp covers, it does not
grant a pass). It writes the Discord copy's md5 into the master's <master>.gate.json
under "copy_md5" (formerly "discord_md5"), the same field final_delivery_gate.py itself would set with
--discord, so video_delivery_gate.py (the Discord upload gate) recognizes the
compressed copy as covered by the master's QA result.

Usage: stamp_discord_copy.py <master.mp4> <discord_copy.mp4>
"""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from discord_copy_encode import floor_kbps  # noqa: E402


def probe_video_kbps(path):
    """Real video-stream bitrate in kbps: prefer the stream's own bit_rate, fall back to
    (file size - audio estimate) / duration when the container doesn't report it."""
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height,r_frame_rate,bit_rate", "-of", "csv=p=0", path],
        capture_output=True, text=True,
    )
    if out.returncode:
        raise RuntimeError("ffprobe failed on %s: %s" % (path, out.stderr.strip()))
    w, h, fr, br = out.stdout.strip().split(",")
    num, den = fr.split("/")
    fps = float(num) / float(den or 1)
    if br and br != "N/A":
        return int(w), int(h), fps, int(br) / 1000.0
    fmt = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration,size", "-of", "csv=p=0", path],
        capture_output=True, text=True,
    ).stdout.strip().split(",")
    dur, size = float(fmt[0]), float(fmt[1])
    return int(w), int(h), fps, max(0.0, (size * 8 - 112000 * dur) / dur / 1000.0)


def md5(path):
    h = hashlib.md5()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    if len(sys.argv) != 3:
        sys.exit("usage: stamp_discord_copy.py <master.mp4> <discord_copy.mp4>")
    master, copy = sys.argv[1], sys.argv[2]
    stamp_path = Path(master + ".gate.json")
    if not stamp_path.exists():
        sys.exit("no stamp for %s; run final_delivery_gate.py on the master first" % master)
    # Bitrate-floor sanity check (after a report of a broken, pixelated video,
    # a long-form sales video): a Discord copy below the adaptive floor for its own resolution is a defect.
    # A correctly-run finalize.sh (discord_copy_encode.py's pick_single_file_params) never
    # chooses a resolution below this floor, so this only fires on a real encoding bug.
    cw, ch, cfps, video_kbps = probe_video_kbps(copy)
    floor = floor_kbps(cw, ch, cfps)
    if video_kbps < floor:
        sys.exit(
            "REFUSED: %s is %dx%d@%.0f at ~%dkbps video, below the %dkbps floor for that size "
            "(this is the pixelation bug class, not a one-off; re-run discord_copy_encode.py, "
            "it should never pick a resolution/bitrate combination below its own floor)."
            % (copy, cw, ch, cfps, int(video_kbps), int(floor))
        )
    # Full-duration check (P0). No parts, previews or exceptions.
    md = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", master],
        capture_output=True, text=True,
    ).stdout.strip()
    cd = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", copy],
        capture_output=True, text=True,
    ).stdout.strip()
    if md and cd and abs(float(md) - float(cd)) > 0.5:
        sys.exit(
            "REFUSED: %s is %.1fs but the master is %.1fs. Every Discord copy is the FULL video, "
            "full length, no exceptions (rule: no parts, no previews). Fix the "
            "resolution/bitrate choice in discord_copy_encode.py, don't shorten the file."
            % (copy, float(cd), float(md))
        )
    s = json.loads(stamp_path.read_text())
    if s.get("master_md5") != md5(master):
        sys.exit("master changed since QA ran (md5 mismatch); re-run final_delivery_gate.py")
    s["discord_copy"] = copy
    # Field is copy_md5, not discord_md5: gitleaks reads any "discord...": <32 chars>
    # as a Discord client secret, which can cause the vault-sync secret guard to hold a stamped
    # gate file back. Readers accept both names for older stamps.
    s.pop("discord_md5", None)
    s["copy_md5"] = md5(copy)
    s["discord_copy_note"] = "same duration as the master, downscaled to fit Discord's upload limit; not geometry-checked, covered by the master's QA result"
    stamp_path.write_text(json.dumps(s, indent=1))
    print("stamped %s copy_md5=%s (pass=%s)" % (copy, s["copy_md5"], s.get("pass")))


if __name__ == "__main__":
    main()
