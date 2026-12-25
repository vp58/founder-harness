#!/usr/bin/env python3
"""Regression test for audio_source_qa.py (a 9:16 cut once shipped another project's narration).

Builds synthetic sibling projects with ffmpeg: a matched pair must pass; a 9:16 whose narration is another project's
file (a deliberately mismatched take) must fail on sibling_vo, script_match and foreign_vo; a master rendered with
the wrong narration must fail render_match. Run: python3 test_audio_source_qa.py  (needs ffmpeg on PATH)
"""
import json, os, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
GATE = os.path.join(HERE, "audio_source_qa.py")


def tone_speech(path, seed, dur=20):
    # amplitude-modulated noise with a seed-specific on/off rhythm, a stand-in for a distinct voice take
    expr = "0.5*sin(2*PI*220*t)*gt(sin(2*PI*%.3f*t)+sin(2*PI*%.3f*t)\\,0.3)" % (0.7 + seed * 0.37, 1.3 + seed * 0.91)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "aevalsrc=%s:s=44100:d=%d" % (expr, dur),
                    "-c:a", "libmp3lame", "-b:a", "96k", path], check=True)


def project(root, name, narration, text):
    d = os.path.join(root, name)
    os.makedirs(os.path.join(d, "assets", "vo"))
    shutil.copy(narration, os.path.join(d, "assets", "vo", "narration.mp3"))
    json.dump({"segments": [{"id": "hook", "text": text}]}, open(os.path.join(d, "assets", "vo", "timing.json"), "w"))
    open(os.path.join(d, "index.html"), "w").write(
        '<div id="root" data-width="1080" data-height="1920" data-duration="21"></div>'
        '<audio id="vo" src="assets/vo/narration.mp3" data-start="0.5"></audio>')
    return d


def master(path, narration):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=blue:s=320x180:d=20", "-i", narration,
                    "-shortest", "-c:v", "libx264", "-c:a", "aac", path], check=True)


def run(*args):
    return subprocess.run([sys.executable, GATE] + list(args), capture_output=True, text=True)


def main():
    root = tempfile.mkdtemp(prefix="asq-test-")
    a, b = os.path.join(root, "a.mp3"), os.path.join(root, "b.mp3")
    tone_speech(a, 1); tone_speech(b, 4)
    h = project(root, "feat-new", a, "Your team lives in Slack")
    v_ok = project(root, "feat-new-vertical", a, "Your team lives in Slack")
    m_ok = os.path.join(root, "ok.mp4"); master(m_ok, a)
    r = run(v_ok, m_ok)
    assert r.returncode == 0, "matched pair must pass:\n" + r.stdout + r.stderr

    # deliberately mismatched: the vertical was cloned from another project and kept its narration
    project(root, "feat-old", b, "Settings drift over time")
    shutil.rmtree(v_ok)
    v_bad = project(root, "feat-new-vertical", b, "Settings drift over time")
    m_bad = os.path.join(root, "bad.mp4"); master(m_bad, b)
    r = run(v_bad, m_bad)
    assert r.returncode == 1, "mismatched narration must fail:\n" + r.stdout
    for check in ("sibling_vo", "script_match", "foreign_vo"):
        assert "[%s]" % check in r.stdout, "missing %s finding:\n%s" % (check, r.stdout)

    # project files right, but the render used the wrong take
    r = run(h, m_bad)
    assert r.returncode == 1 and "[render_match]" in r.stdout, "wrong rendered audio must fail:\n" + r.stdout
    shutil.rmtree(root)
    print("ok: audio_source_qa matched pass, mismatched sibling fail, wrong render fail")


if __name__ == "__main__":
    main()
