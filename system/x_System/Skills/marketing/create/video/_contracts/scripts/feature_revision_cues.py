"""Find scene and sound cues that lose their anchor in NEW-SCRIPT.json.

Run with one or more wide project paths, or no arguments for the queue.
Advisory before recording. Real word alignment and final QA still apply.
"""
import json
from pathlib import Path
import re
import sys

# Literal anchors, including those stored in arrays. build.py also allows
# offsets and .s/.e suffixes, which do not affect whether the word exists.
ANCHOR = re.compile(r"""(["'])([a-z0-9_]+)@([a-zA-Z0-9']+?)(?:#(\d+))?(?:\.[sem])?(?:[+-][0-9.]+)?\1""")


def missing(project, script="NEW-SCRIPT.json"):
    project = Path(project)
    target = json.loads((project / script).read_text())
    words = {seg["id"]: [re.sub("[^a-z0-9']", "", w.lower()) for w in seg["text"].split()]
             for seg in target["segments"]}
    for name in ["scenes.js", "audio.json"]:
        seen = set()
        for number, line in enumerate((project / "src" / name).read_text().splitlines(), 1):
            if line.lstrip().startswith("//"):
                continue
            for _, seg, word, nth in ANCHOR.findall(line):
                anchor = f"{seg}@{word}" + (f"#{nth}" if nth else "")
                if anchor not in seen and words.get(seg, []).count(word.lower()) < int(nth or 1):
                    yield name, number, anchor
                    seen.add(anchor)


if __name__ == "__main__":
    import feature_video_queue as queue
    roots = [Path(arg) for arg in sys.argv[1:]] or [
        Path(queue.VAULT, "videos", row["proj"]) for row in queue.load()["rows"].values()]
    for root in roots:
        if (root / "NEW-SCRIPT.json").exists():
            findings = list(missing(root))
            print(root.name, len(findings), "unmatched cues")
            for name, line, cue in findings:
                print(f"  src/{name}:{line}  {cue}")
