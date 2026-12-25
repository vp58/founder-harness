#!/usr/bin/env python3
"""Absorb a new design technique into the taste system, safely.

Owner sends a link ("X released a new design system"). This script:
  1. Quarantines it: clones the repo OUTSIDE every skill load path, pinned to one
     exact commit. Nothing in quarantine is ever loaded by an agent.
  2. Performs a preliminary static scan of eligible files. It flags installers, scripts
     that write agent settings or hooks, run-time downloads, binaries, live
     fetches from moving branches, and prompt-injection phrases.
  3. Splits it into technique cards (one per SKILL.md or mode) and compares each
     to the registry: duplicate, upgrade of something we pin, or new.
  4. Writes the adoption report to intake/<slug>.md and queues the bench test.

It never copies code into the skills tree. A clean card is registered as
Experimental with --register unless the verdict is BLOCKED. Paid or
sign-up parts are reported, never bought.

Usage: absorb.py <git-url-or-page-url> [--ref <commit-or-tag>] [--register]
"""
import argparse, datetime as dt, json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QDIR = os.path.expanduser("~/.local/share/harness/taste-quarantine")
TASTE = os.path.join(HERE, "scripts/taste.py")

RED = [
    (r"settings\.json", "writes or references agent settings (could install a hook)"),
    (r"\bhooks?\b.*(PreToolUse|PostToolUse|SessionStart|UserPromptSubmit)", "installs agent hooks"),
    (r"curl[^\n|]*\|\s*(ba)?sh|wget[^\n|]*\|\s*(ba)?sh", "pipes a download into a shell"),
    (r"\"(pre|post)install\"\s*:", "npm install script runs code on install"),
    (r"raw\.githubusercontent\.com/[^\s)]+/(main|master|HEAD)/", "fetches live rules from a moving branch"),
    (r"ignore (all )?(previous|prior) instructions|disregard (the )?(system|above)", "prompt-injection phrase"),
    (r"(ANTHROPIC|OPENAI)_API_KEY|keychain|security find-generic-password|\.ssh/", "touches credentials"),
    (r"rm -rf\s+[~/$]", "destructive delete"),
]
AMBER = [
    (r"\bnpx\b|\bnpm (i|install)\b|\bpip install\b|\bbrew install\b", "asks to install packages"),
    (r"\bWebFetch\b|\bfetch\(", "fetches from the internet at run time"),
    (r"\$\d+|/mo\b|per month|pricing|subscribe|sign up", "mentions paid or sign-up parts"),
]
BIN_EXT = {".exe", ".dll", ".so", ".dylib", ".bin", ".wasm", ".node", ".jar"}
SCRIPT_EXT = {".sh", ".mjs", ".js", ".cjs", ".ts", ".py", ".rb", ".ps1", ".cmd", ".bat"}


def run(cmd, **k):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=300, **k)


def slugify(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:60]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("url")
    ap.add_argument("--ref", default=None)
    ap.add_argument("--medium", default="web")
    ap.add_argument("--register", action="store_true")
    a = ap.parse_args()
    os.makedirs(QDIR, exist_ok=True)
    m = re.match(r"https?://github\.com/([^/]+)/([^/#?]+)", a.url)
    if not m:
        sys.exit("Only GitHub repos can be quarantined automatically. For a post or page, fetch it with the integrate skill "
                 "first, find the repo link, then rerun with that link. Anything hosted or paid goes in the report as a note.")
    owner, repo = m.group(1), m.group(2).removesuffix(".git")
    slug = slugify(f"{owner}-{repo}")
    dest = os.path.join(QDIR, slug)
    if os.path.exists(dest):
        run(["git", "-C", dest, "fetch", "--quiet", "origin"])
    else:
        r = run(["git", "clone", "--quiet", "--no-checkout", f"https://github.com/{owner}/{repo}.git", dest])
        if r.returncode:
            sys.exit(f"clone failed: {r.stderr.strip()}")
    ref = a.ref or run(["git", "-C", dest, "rev-parse", "origin/HEAD"]).stdout.strip()
    # Hooks are disabled for the checkout so nothing in the repo can run.
    r = run(["git", "-C", dest, "-c", "core.hooksPath=/dev/null", "checkout", "--quiet", "--detach", ref])
    if r.returncode:
        sys.exit(f"checkout failed: {r.stderr.strip()}")
    commit = run(["git", "-C", dest, "rev-parse", "HEAD"]).stdout.strip()

    red, amber, scripts, bins, skills, total, size = [], [], [], [], [], 0, 0
    lic = "not found"
    for root, dirs, files in os.walk(dest):
        dirs[:] = [d for d in dirs if d not in (".git", "node_modules")]
        for fn in files:
            p = os.path.join(root, fn)
            rel = os.path.relpath(p, dest)
            total += 1
            try:
                size += os.path.getsize(p)
            except OSError:
                pass
            ext = os.path.splitext(fn)[1].lower()
            if fn.upper().startswith("LICENSE") and lic == "not found":
                lic = open(p, errors="ignore").readline().strip()[:80]
            if ext in BIN_EXT or (os.access(p, os.X_OK) and ext not in SCRIPT_EXT and ext not in (".md", ".txt")):
                bins.append(rel)
            if ext in SCRIPT_EXT:
                scripts.append(rel)
            if fn == "SKILL.md":
                skills.append(rel)
            if os.path.getsize(p) > 2_000_000:
                continue
            try:
                txt = open(p, errors="ignore").read()
            except Exception:
                continue
            for pat, why in RED:
                for mm in re.finditer(pat, txt, re.I):
                    line = txt.count("\n", 0, mm.start()) + 1
                    red.append(f"{rel}:{line}: {why}")
                    break
            for pat, why in AMBER:
                if re.search(pat, txt, re.I):
                    amber.append(f"{rel}: {why}")
                    break

    reg = json.load(open(os.path.join(HERE, "registry.json")))
    known = {c.get("source", ""): c["id"] for c in reg["cards"]}
    src = f"github.com/{owner}/{repo}"
    existing = known.get(src)
    cards = []
    for s in skills or ["(no SKILL.md: a plain repo, one card)"]:
        name = os.path.basename(os.path.dirname(s)) if s.endswith("SKILL.md") else repo
        cid = f"{a.medium}:{slugify(name if name not in ('', '.') else repo)}"
        cards.append({"id": cid, "name": name or repo, "medium": a.medium, "stage": "generation", "kind": "maker",
                      "skill": f"quarantine:{slug}/{s}", "tier": "Experimental", "source": src, "pinned": commit,
                      "security_read": dt.date.today().isoformat(), "scope": "to be set by the bench test",
                      "status": "duplicate of " + existing if existing else ("upgrade candidate" if existing else "new")})
    verdict = "BLOCKED" if red else ("REVIEW" if amber or bins else "CLEAN")
    os.makedirs(os.path.join(HERE, "intake"), exist_ok=True)
    rp = os.path.join(HERE, "intake", f"{slug}.md")
    with open(rp, "w") as f:
        f.write(f"---\ntitle: Intake {owner}/{repo}\ndate: {dt.date.today()}\nsource: {a.url}\npinned_commit: {commit}\n"
                f"security_verdict: {verdict}\n---\n\n# Adoption report: {owner}/{repo}\n\n")
        f.write(f"**Source:** {a.url}\n\n**Pinned commit:** `{commit}` (quarantine copy outside every skill load path, nothing run)\n\n")
        f.write(f"**License:** {lic}\n\n**Files:** {total}, {size // 1024} KB. **Scripts:** {len(scripts)}. **Binaries:** {len(bins)}.\n\n")
        f.write(f"## Security read: {verdict}\n\n")
        f.write("**Red flags (block adoption until removed or quarantined):**\n\n" + ("\n".join(f"- {x}" for x in red[:60]) or "- none") + "\n\n")
        f.write("**Amber (allowed with a note, never run as-is):**\n\n" + ("\n".join(f"- {x}" for x in amber[:60]) or "- none") + "\n\n")
        if bins:
            f.write("**Binaries or executables (never run):**\n\n" + "\n".join(f"- {x}" for x in bins[:40]) + "\n\n")
        f.write("## Techniques found\n\n" + "\n".join(f"- `{c['id']}` from `{c['skill']}` ({c['status']})" for c in cards) + "\n\n")
        f.write("## Next steps\n\n1. Bench test: the next variation set in this medium uses the new card as its explorer slot.\n"
                "2. Owner's pick on that set is the first evidence. Auto-promotion follows the usual rule.\n"
                "3. Only scripts listed as reviewed in `marketing/web-design/anti-slop/SECURITY.md` may ever run.\n")
    print(json.dumps({"verdict": verdict, "report": rp, "commit": commit, "cards": [c["id"] for c in cards],
                      "red": len(red), "amber": len(amber)}, indent=1))
    if a.register:
        if verdict == "BLOCKED":
            sys.exit("not registered: red flags. Read the report.")
        for c in cards:
            if c["status"].startswith("duplicate"):
                continue
            subprocess.run([sys.executable, TASTE, "register", "--card", json.dumps(c)])


if __name__ == "__main__":
    main()
