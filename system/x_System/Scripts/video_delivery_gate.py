#!/usr/bin/env python3
"""Refuse a Discord video attachment with no QA stamp for that exact file.

Every video goes through the full QA suite
(the six gates plus final_delivery_gate.py) BEFORE it is presented in Discord.
It is then always posted, with its QA result. A video that passes is posted as
final. A video that fails is shown only when useful, with its findings listed
in the post text. Nothing is posted with QA not yet run.

final_delivery_gate.py writes <master>.gate.json on EVERY run, pass or fail
(json.dump happens unconditionally). This gate checks that stamp:
  - No stamp, or the stamp's master_md5 does not match the attached file
    (QA ran on a different render, or never ran on this one): REFUSED.
  - Stamp says pass: allowed.
  - Stamp says fail: allowed only if the message text names at least one
    failing gate from the stamp (e.g. "vision", "motion"), so a failing cut
    is never posted as a bare, undescribed attachment.

Apply the same checks to voice tests and previews before sharing them
through any delivery channel.
Every generated video must pass the QA pipeline
before it is posted to Discord. This
closes the gap on the Discord attachment path.

HARD RULE: every rendered video must be registered in the Video Lab
and uploaded to Google Drive before posting. This gate now also
refuses a post with no add_video_lab_entry.py registration marker
(<file>.videolab.json) for that exact file, pass or fail. add_video_lab_entry.py
no longer requires a passing stamp to add an entry: every video gets a Drive
upload and a catalog card, with its real QA status shown (Passed, or Failed
with findings).

TWO-PHASE DELIVERY
add_video_lab_entry.py requires --message-id, which exists only after the
Discord post. To prevent a deadlock, the pre-post check must allow for the fact that only
add_video_lab_entry.py can write the registration marker after posting.
add_video_lab_entry.py now registers in two phases: phase 1, before posting,
with no --message-id, writes the marker and a "pendingPost" catalog entry
(Drive upload and catalog card both real, just no message link yet); phase 2,
--finalize, runs automatically from send_message.py right after a successful
post and fills in the real message link. This gate only ever checks that the
marker exists, so it was never the thing that needed to change, phase 1 alone
satisfies it. The rule is not weakened: the Drive copy and the Video Lab entry
both still must exist before the Discord post, just with the message link
filled in a beat later.

A file outside any videos/ project tree, or a non-video file, is not this
gate's concern and passes untouched. Fails OPEN on its own tool errors (a
broken gate must never silence Discord), and prints why.

CLI test: video_delivery_gate.py --files a.mp4,b.png --message "..."   (exit 0 allow, 3 refuse)
"""
import hashlib
import json
import re
import sys
from pathlib import Path

VIDEO_EXT = re.compile(r"\.(mp4|mov|webm)$", re.I)


def _is_project_video(path):
    """True when the path looks like a rendered video from the video pipeline: under a
    videos/<project>/ tree, or under x_System/Attachments (where every delivered video
    is copied per the never-commit-binaries rule, so a compressed Discord copy like
    example-project-voice-preview-discord.mp4 still matches even though it is no
    longer inside videos/). A check limited to the videos/ path would miss
    the Attachments copies this
    pipeline posts, and three real deliveries would have slipped through untested."""
    p = Path(path)
    if not VIDEO_EXT.search(p.name):
        return False
    parts = p.resolve().parts if p.exists() else p.parts
    joined = "/".join(parts)
    return "videos" in parts or "Attachments" in parts or "x_System/Attachments" in joined


def _md5(path):
    h = hashlib.md5()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _stamp_for(path):
    """The stamp can be at <path>.gate.json (this file is the master), or the file
    can be a compressed Discord copy covered by a sibling master's stamp
    (discord_md5 match), same lookup final_delivery_gate.check_stamp uses."""
    direct = Path(path + ".gate.json")
    if direct.exists():
        try:
            return json.loads(direct.read_text())
        except Exception:  # noqa: BLE001
            return None
    d = Path(path).resolve().parent
    try:
        this_md5 = _md5(path)
    except Exception:  # noqa: BLE001
        return None
    for f in d.glob("*.gate.json"):
        try:
            s = json.loads(f.read_text())
        except Exception:  # noqa: BLE001
            continue
        part_md5s = {p.get("md5") for p in (s.get("discord_parts") or [])}
        if (s.get("copy_md5") or s.get("discord_md5")) == this_md5 or s.get("master_md5") == this_md5 or this_md5 in part_md5s:
            return s
    return None


def check(files, message_text=""):
    """Returns (allowed: bool, message: str)."""
    if not files:
        return True, ""
    videos = [f for f in files if _is_project_video(f)]
    if not videos:
        return True, ""
    low_msg = (message_text or "").lower()
    for v_raw in videos:
        # Relative marker paths can break across working directories.
        # Resolve to an absolute path up front. Every marker and master lookup below must be built
        # from this absolute path, never from the raw (possibly cwd-relative) string a caller passed,
        # or the check silently fails whenever this script runs from a different working directory
        # than the one used at render/registration time.
        v = str(Path(v_raw).resolve())
        try:
            stamp = _stamp_for(v)
        except Exception as e:  # noqa: BLE001
            return True, "video-delivery gate: could not read stamp (%s: %s); allowing." % (type(e).__name__, e)
        if not stamp:
            return False, ("REFUSED: no QA stamp for %s (run final_delivery_gate.py <project> <master.mp4> "
                            "before posting; nothing goes to Discord with QA not yet run)." % v)
        try:
            file_md5 = _md5(v)
        except Exception as e:  # noqa: BLE001
            return True, "video-delivery gate: could not hash %s (%s: %s); allowing." % (v, type(e).__name__, e)
        # the stamp covers two files: the master (master_md5) and, once stamp_discord_copy.py
        # runs, its Discord copy (discord_md5). Comparing only
        # master_md5 would reject compressed Discord copies because their MD5 differs from
        # its master's; now it matches either field.
        part_md5s = {p.get("md5") for p in (stamp.get("discord_parts") or [])}
        if file_md5 not in (stamp.get("master_md5"), stamp.get("copy_md5"), stamp.get("discord_md5")) and file_md5 not in part_md5s:
            return False, ("REFUSED: QA stamp for %s does not match this exact file (it was re-rendered since QA "
                            "ran). Re-run final_delivery_gate.py on this render before posting." % v)
        passed = bool(stamp.get("pass"))
        failing_gates = [g["gate"] for g in (stamp.get("gates") or []) if g.get("rc") not in (0, None)]
        if not passed:
            # failing stamp: the post text must name at least one failing gate
            if failing_gates and not any(g.lower() in low_msg for g in failing_gates):
                return False, ("REFUSED: %s failed QA (%s) but the message does not name any failing gate. "
                                "A failing cut may be posted, but its findings must be in the text." % (v, ", ".join(failing_gates)))
        # Drive + Video Lab hard rule (every video must be registered in the Video Lab
        # and uploaded to Google Drive). Every video posted anywhere
        # must already be registered in Drive and the Video Lab catalog by the time it reaches
        # Discord, pass or fail. add_video_lab_entry.py writes <master>.videolab.json on success;
        # its absence means the video was never run through that step.
        marker = Path(v + ".videolab.json")
        # v is usually a compressed Discord copy, whose own <v>.videolab.json rarely
        # exists (registration writes it next to the MASTER). Resolve through the same
        # stamp_discord_copy mapping used above for the gate stamp: if this stamp's "master" path has
        # its own marker, that satisfies the rule too, the registration genuinely exists.
        # stamp["master"] is recorded relative to the PROJECT directory (the cwd
        # final_delivery_gate.py was run from), not relative to whatever directory this check happens
        # to run from. v is already absolute at this point (renders/<file>), so the project directory
        # is its grandparent (renders/'s parent); resolve the stamp's master against that, absolutely,
        # instead of against Path.cwd() (which is what a bare relative Path(...) would have done).
        master_marker = None
        master_marker_same_dir = None
        if stamp.get("master"):
            project_dir = Path(v).parent.parent
            master_marker = Path(str((project_dir / stamp["master"]).resolve()) + ".videolab.json")
            # The grandparent-directory lookup above
            # assumes a videos/<project>/renders/<file> layout. Attachments-rooted flat studios (where
            # all renders share one folder) are FLAT: the master and every copy (Discord copy, preview
            # clip) live in the SAME directory, so the master's marker is a sibling of v, not two
            # levels up. Check that layout too before refusing.
            master_marker_same_dir = Path(v).parent / (Path(stamp["master"]).name + ".videolab.json")
        registered = marker.exists() or (master_marker and master_marker.exists()) or (
            master_marker_same_dir and master_marker_same_dir.exists())
        if not registered and not stamp.get("private_exempt"):
            return False, ("REFUSED: %s has a QA stamp but no Video Lab / Drive registration "
                            "(missing %s, and no marker on its master). Run add_video_lab_entry.py "
                            "for this exact file first (it uploads to Drive and adds the catalog "
                            "entry, pass or fail), then post." % (v, marker.name))
    return True, ""


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--files", required=True, help="comma-separated file paths")
    ap.add_argument("--message", default="")
    a = ap.parse_args()
    ok, msg = check([f.strip() for f in a.files.split(",") if f.strip()], a.message)
    print(msg or ("ALLOW" if ok else "REFUSE"))
    sys.exit(0 if ok else 3)
