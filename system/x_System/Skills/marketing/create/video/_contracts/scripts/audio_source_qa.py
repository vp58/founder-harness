#!/usr/bin/env python3
"""audio_source_qa.py <project-dir> <master.mp4> [--sibling <other-aspect-project>] [--json-out f]

P0 gate: every aspect cut carries ITS OWN video's audio, never another project's.

When creating alternate aspect ratios, verify that every cut uses the intended audio.
For example, a 9:16 cut may inherit audio when cloned from an unrelated vertical
project. If new voiceover and music are generated only for the 16:9 project, the 9:16 cut may retain the
previous project's narration under the new visuals. Other audio quality checks can still pass,
because they check that audio is clean, not that it is the RIGHT audio.

Checks (any finding exits 1):
  sibling_vo     : each audio file the composition plays from assets/vo and assets/bgm (plus timing.json) is
                   byte-identical to the same file in the sibling aspect project (auto-detected: "<name>" vs
                   "<name>-vertical", "-4x5", "-1x1"; or --sibling). Aspect cuts share one voice and one bed.
  foreign_vo     : the narration file must not be byte-identical to the narration of any unrelated project in the
                   videos folder (catches a stale clone even when both siblings are wrong).
  script_match   : the narration's timing.json text must match the sibling's.
  render_match   : the rendered master's audio is cross-correlated (20 ms loudness envelope) against the narration
                   file the project says it uses. Peak correlation must be >= 0.55 near zero lag (+-0.5 s).
  duration       : the narration must fit the composition (ends no later than data-duration + 0.25 s) and cover at
                   least 60% of it (a 46 s narration in a 54 s cut is a sign of a mismatched track).
exit 0 pass, 1 fail, 2 tool error.
"""
import argparse, hashlib, json, os, re, subprocess, sys

import numpy as np

SR = 8000
HOP = 160  # 20 ms
ASPECT_SUFFIXES = ("-vertical", "-4x5", "-1x1", "-square")


def md5(p):
    h = hashlib.md5()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def base_name(name):
    for s in ASPECT_SUFFIXES:
        if name.endswith(s):
            return name[: -len(s)]
    return name


def find_sibling(project):
    project = os.path.abspath(project)
    parent, name = os.path.split(project)
    b = base_name(name)
    for cand in [b] + [b + s for s in ASPECT_SUFFIXES]:
        p = os.path.join(parent, cand)
        if cand != name and os.path.isfile(os.path.join(p, "index.html")):
            return p
    return None


def audio_srcs(project):
    html = open(os.path.join(project, "index.html"), encoding="utf-8", errors="replace").read()
    srcs = sorted(set(re.findall(r'src="(assets/(?:vo|bgm)/[^"]+\.(?:mp3|wav|m4a|aac))"', html)))
    return html, srcs


def duration_of(html):
    m = re.search(r'id="root"[^>]*data-duration="([\d.]+)"', html) or re.search(r'data-duration="([\d.]+)"', html)
    return float(m.group(1)) if m else None


def envelope(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vn", "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    x = np.frombuffer(raw, np.float32)
    n = len(x) // HOP
    if n == 0:
        return np.zeros(1), 0.0
    e = np.sqrt((x[: n * HOP].reshape(n, HOP) ** 2).mean(axis=1) + 1e-12)
    return np.log10(e + 1e-6), len(x) / SR


def lagged_corr(a, b, max_lag):
    """Best Pearson correlation of a vs b over lags in [-max_lag, max_lag] frames, on the overlap."""
    best = -1.0
    for lag in range(-max_lag, max_lag + 1):
        if lag >= 0:
            x, y = a[lag:], b
        else:
            x, y = a, b[-lag:]
        n = min(len(x), len(y))
        if n < 50:
            continue
        x, y = x[:n], y[:n]
        if x.std() < 1e-6 or y.std() < 1e-6:
            continue
        best = max(best, float(np.corrcoef(x, y)[0, 1]))
    return best


def timing_text(project):
    p = os.path.join(project, "assets", "vo", "timing.json")
    try:
        t = json.load(open(p))
        return " ".join(s.get("text", "") for s in t.get("segments", [])).strip()
    except Exception:  # noqa: BLE001
        return None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project")
    ap.add_argument("master")
    ap.add_argument("--sibling")
    ap.add_argument("--videos-root", help="folder holding all projects (default: the project's parent)")
    ap.add_argument("--min-corr", type=float, default=0.55)
    ap.add_argument("--json-out")
    a = ap.parse_args()
    findings = []
    try:
        project = os.path.abspath(a.project)
        html, srcs = audio_srcs(project)
        comp_dur = duration_of(html)
        vo = next((s for s in srcs if s.startswith("assets/vo/")), None)
        if not vo:
            print("audio_source_qa: no assets/vo narration in the composition; skipping (declare in qa_not_applicable)")
            sys.exit(0)
        vo_path = os.path.join(project, vo)
        sib = os.path.abspath(a.sibling) if a.sibling else find_sibling(project)

        # sibling_vo + script_match
        if sib:
            for rel in srcs + ["assets/vo/timing.json"]:
                mine, theirs = os.path.join(project, rel), os.path.join(sib, rel)
                if os.path.exists(mine) and os.path.exists(theirs) and md5(mine) != md5(theirs):
                    findings.append({"check": "sibling_vo", "file": rel,
                                     "issue": "differs from the sibling cut %s; aspect cuts must share one audio track"
                                     % os.path.basename(sib)})
            t1, t2 = timing_text(project), timing_text(sib)
            if t1 is not None and t2 is not None and t1 != t2:
                findings.append({"check": "script_match", "issue": "narration script differs from sibling: '%s...' vs '%s...'"
                                 % (t1[:60], t2[:60])})

        # foreign_vo
        root = os.path.abspath(a.videos_root) if a.videos_root else os.path.dirname(project)
        fam = base_name(os.path.basename(project))
        my = md5(vo_path)
        # A restyle of an approved cut (new art, same voice take) declares its voice source in
        # hyperframes.json as "vo_shared_with": ["<project>"]. Only the named family is exempt; any other byte match
        # still fails, so a stale clone from an unrelated project is caught as before.
        try:
            shared = {base_name(x) for x in (json.load(open(os.path.join(project, "hyperframes.json"))).get("vo_shared_with") or [])}
        except Exception:  # noqa: BLE001
            shared = set()
        try:
            for d in os.listdir(root):
                if base_name(d) == fam or base_name(d) in shared:
                    continue
                other = os.path.join(root, d, vo)
                if os.path.isfile(other) and os.path.getsize(other) == os.path.getsize(vo_path) and md5(other) == my:
                    findings.append({"check": "foreign_vo", "file": vo,
                                     "issue": "narration is byte-identical to another project's: %s" % d})
                    break
        except OSError:
            pass

        # render_match + duration
        ve, vdur = envelope(vo_path)
        me, mdur = envelope(a.master)
        n = min(len(ve), len(me))
        corr = lagged_corr(me[:n], ve[:n], 25)
        if corr < a.min_corr:
            findings.append({"check": "render_match", "corr": round(corr, 3),
                             "issue": "rendered audio does not follow the project narration (corr %.2f < %.2f)"
                             % (corr, a.min_corr)})
        if comp_dur:
            if vdur > comp_dur + 0.25:
                findings.append({"check": "duration", "issue": "narration %.2fs runs past the %.2fs composition" % (vdur, comp_dur)})
            if vdur < 0.6 * comp_dur:
                findings.append({"check": "duration", "issue": "narration %.2fs covers under 60%% of the %.2fs composition"
                                 % (vdur, comp_dur)})
    except subprocess.CalledProcessError as e:
        print("TOOL ERROR:", e); sys.exit(2)
    except Exception as e:  # noqa: BLE001
        print("TOOL ERROR:", e); sys.exit(2)
    out = {"pass": not findings, "sibling": sib, "narration": vo, "corr": round(corr, 3),
           "narration_secs": round(vdur, 2), "master_secs": round(mdur, 2), "findings": findings}
    if a.json_out:
        json.dump(out, open(a.json_out, "w"), indent=1)
    print("%s audio_source corr=%.2f narration=%.1fs sibling=%s" % ("PASS" if not findings else "FAIL", corr, vdur,
                                                                  os.path.basename(sib) if sib else "none"))
    for f in findings:
        print("  [%s] %s%s" % (f["check"], (f.get("file") + ": ") if f.get("file") else "", f["issue"]))
    sys.exit(0 if not findings else 1)


if __name__ == "__main__":
    main()
