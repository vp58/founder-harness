#!/usr/bin/env python3
"""Generate the machine-readable skills inventory (plan section 5, "Skills discovery").

Writes, from the frontmatter of every git-tracked vault SKILL.md:
  x_System/Skills/skills.json      one record per skill: name, path, trigger, status, version
  x_System/Skills/_index.md   a thin generated table (sunset skills excluded)
  x_System/Skills/RESOLVER.md      the skill resolver every agent consults before a task:
                                   name, path, GitHub URL, full when-to-use text and triggers

Vendor packs are untracked and gitignored, so tracking status is the filter.
gstack sub-skills are listed under the top-level gstack entry only, matching
_index.md. The curated _index.md is not replaced here: switching discovery to the
thin index is a consumer change for phase 3.

Usage:
  python3 build_skills.py           # write both files
  python3 build_skills.py --check   # exit 1 if either file is stale
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rulescan as rs  # noqa: E402

SKILLS = rs.VAULT / "x_System/Skills"
JSON_OUT = SKILLS / "skills.json"
THIN_OUT = SKILLS / "_index.md"
RESOLVER_OUT = SKILLS / "RESOLVER.md"
GITHUB_TREE = "your private repo"
SUNSET = re.compile(r"\bSUNSET\b|\bretired\b|\bdeprecated\b|\bsuperseded\b", re.I)
INACTIVE = {"sunset", "retired", "deprecated", "superseded"}


def tracked_skill_files() -> list[Path]:
    r = subprocess.run(["git", "-C", str(rs.VAULT), "ls-files", "-z", "x_System/Skills"], capture_output=True)
    out = r.stdout.decode()
    if not out and (not r.returncode or not (rs.VAULT / ".git").exists()):      # not a git folder yet, or one that has saved nothing so far
        out = "\0".join(p.relative_to(rs.VAULT).as_posix() for p in sorted((rs.VAULT / "x_System/Skills").rglob("SKILL.md")))
    elif r.returncode:
        r.check_returncode()
    files = []
    for rel in out.split("\0"):
        if not rel.endswith("/SKILL.md"):
            continue
        parts = Path(rel).parts
        if "gstack" in parts and parts.index("gstack") < len(parts) - 2:
            continue  # gstack sub-skills: top-level entry only
        if "public_system" in parts:
            continue  # Exclude package copies so they do not crowd the original skill out of the results.
        if (rs.VAULT / rel).is_file():
            files.append(rs.VAULT / rel)
    return sorted(files)


def frontmatter(path: Path) -> dict:
    text = path.read_text(encoding="utf-8", errors="replace")
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n", text, re.S)
    if not m:
        # No frontmatter: use the first prose line as the trigger.
        for line in text.splitlines():
            if line.strip() and not line.startswith("#"):
                return {"description": line.strip()}
        return {}
    try:
        data = yaml.safe_load(m.group(1))
        if isinstance(data, dict):
            return data
    except yaml.YAMLError:
        pass
    # Invalid YAML elsewhere in the block (for example an unquoted
    # `argument-hint: [a] [b]`): read the simple key: value lines directly.
    data = {}
    for line in m.group(1).splitlines():
        kv = re.match(r"^([A-Za-z_-]+):\s*(.*)$", line)
        if kv and kv.group(2):
            data[kv.group(1)] = kv.group(2).strip().strip('"\'')
    return data


def one_line(desc: str, limit: int = 110) -> str:
    desc = rs.norm(str(desc or "")).lstrip(">|").strip().replace("\u2014", ", ")
    first = re.split(r"(?<=[.!?])\s", desc, maxsplit=1)[0]
    return first if len(first) <= limit else first[: limit - 3].rstrip() + "..."


def records() -> list[dict]:
    recs = []
    for f in tracked_skill_files():
        fm = frontmatter(f)
        rel = f.parent.relative_to(SKILLS).as_posix()
        desc = str(fm.get("description", "") or "")
        status = str(fm.get("status", "") or "")
        if not status:
            status = "sunset" if SUNSET.search(desc[:200]) or rel.split("/")[0] == "service" else "active"
        recs.append({
            "name": str(fm.get("name") or f.parent.name),
            "path": rel,
            "trigger": one_line(desc),
            "status": status,
            "version": str(fm.get("version", "") or ""),
            "_desc": rs.norm(desc).lstrip(">|").strip().replace("\u2014", ", "),
            "_triggers": fm.get("triggers") or fm.get("trigger") or "",
            "_subjects": fm.get("subjects") or "",
        })
    cfg = subjects_config()
    for r in recs:
        s = r["_subjects"]
        if s:
            r["subjects"] = [str(x).strip().lower() for x in (s if isinstance(s, list) else str(s).split(","))]
        else:
            r["subjects"] = list(cfg.get("subjects", {}).get(r["path"], []) or [])
    return recs


def subjects_config() -> dict:
    """skill_subjects.yaml: subjects, entity routes, aliases (see skill_routing.py)."""
    p = Path(__file__).with_name("skill_subjects.yaml")
    if not p.exists():
        return {}
    return only_installed(yaml.safe_load(p.read_text(encoding="utf-8")) or {})


def only_installed(cfg: dict) -> dict:
    """The routes of skills that are here. A pack that is off is never named as the place to go first."""
    routes = {kind: {**r, "skills": [s for s in r.get("skills", []) if (SKILLS / s / "SKILL.md").is_file()]} for kind, r in (cfg.get("entity_routes") or {}).items()}
    return {**cfg, "entity_routes": routes}


def render_json(recs: list[dict]) -> str:
    recs = [{k: v for k, v in r.items() if not k.startswith("_")} for r in recs]
    return json.dumps({"generated_by": "x_System/Assistant/bootstrap/build_skills.py",
                       "count": len(recs), "skills": recs}, indent=1, ensure_ascii=False) + "\n"


def render_thin(recs: list[dict]) -> str:
    live = [r for r in recs if r["status"].lower() not in INACTIVE]
    lines = [
        "<!-- GENERATED by x_System/Assistant/bootstrap/build_skills.py. Do not edit by hand. -->",
        "# Skills (thin generated index)",
        "",
        f"{len(live)} vault skills. Sunset skills are omitted; the full record is `skills.json`. "
        "See `RESOLVER.md` for the full when-to-use text.",
        "",
    ]
    for r in live:
        lines.append(f"- `{r['path']}`: {one_line(r['trigger'], 70)}")
    return "\n".join(lines) + "\n"


def render_resolver(recs: list[dict]) -> str:
    live = [r for r in recs if r["status"].lower() not in INACTIVE]
    lines = [
        "<!-- GENERATED by x_System/Assistant/bootstrap/build_skills.py. Do not edit by hand. -->",
        "# Skill Resolver",
        "",
        "Every agent, before any task AND on every inbound message: sync the vault with `x_System/Scripts/safe-pull.sh` (never `git pull`), except when the task only looks (preview, review, show, inspect, audit): then skip the sync and step 4, because both write. Then:",
        "",
        "1. Entity pass (required): list every person, company, customer, vendor, contract, invoice, deal,",
        "   investor and meeting the task or message names (names, emails, domains, CRM links), and run the",
        "   skill each type routes to in the Entity routes table below. A person or company named in a task",
        "   about something else (a recap, a draft, a follow-up) still counts.",
        "2. Phrase pass: search this file for the task's verbs and nouns (and their singular/plural forms).",
        "3. Run every match, not the first one: entity skills first, then the action skills.",
        "4. Log the matches in today's daily note. Simulator: `python3 x_System/Assistant/bootstrap/resolver.py \"<task>\"`",
        "   (`--log <agent>` appends the match line to `x_System/Assistant/daily/<today>.md`).",
        "",
        "Using a matching skill is mandatory. New skills appear here automatically on the next build",
        "(pre-commit hook, GitHub Action or `python3 x_System/Assistant/bootstrap/build_skills.py`).",
        "",
        "Disambiguation (curated in `rules.yaml` router):",
        *(["- \"sign a document / contract / SOW / NDA\", \"put my signature on it\" -> `utilities/sign-documents`"]
          if (Path(__file__).resolve().parents[2] / "Skills/utilities/sign-documents/SKILL.md").is_file() else []),
        "- \"email signature\", sign-off block on an email -> `comms/email` (section Email Signature)",
        "",
    ]
    cfg = subjects_config()
    routes = cfg.get("entity_routes", {})
    aliases = cfg.get("aliases", {})
    if routes:
        lines += ["## Entity routes", ""]
        for kind, rt in routes.items():
            if not rt.get("skills"):
                continue
            note = f" ({rt['note']})" if rt.get("note") else ""
            lines.append(f"- {kind} -> " + ", ".join(f"`{p}`" for p in rt.get("skills", [])) + note)
        lines.append("")
    lines += [f"{len(live)} active skills (sunset skills omitted; full inventory in `skills.json`).", ""]
    names = {}
    for r in live:
        names.setdefault(r["name"], []).append(r["path"])
    for r in live:
        trig = r["_triggers"]
        if isinstance(trig, list):
            trig = "; ".join(str(t) for t in trig)
        dup = len(names[r["name"]]) > 1
        lines.append(f"## {r['name']} ({r['path']})" if dup else f"## {r['name']}")
        if r["path"] in aliases:
            lines.append(f"- Alias: same name as another skill; the canonical skill is `x_System/Skills/{aliases[r['path']]}/SKILL.md`. Use that one.")
        lines.append(f"- Path: `x_System/Skills/{r['path']}/SKILL.md`")
        lines.append(f"- GitHub: {GITHUB_TREE}{r['path']}/SKILL.md")
        if trig:
            lines.append(f"- Triggers: {str(trig).strip()}")
        if r.get("subjects"):
            lines.append(f"- Subjects: {', '.join(r['subjects'])}")
        lines.append(f"- When to use: {r['_desc'] or r['trigger'] or '(no description; open SKILL.md)'}")
        lines.append("")
    return "\n".join(lines)


def register_missing_subjects(recs: list[dict], path: Path | None = None) -> list[str]:
    """Register new active skills missing from skill_subjects.yaml
    to keep the subjects registry consistent with resolver lint.
    Register each such skill with
    the default `[]` (not an entity skill) so the build itself closes the gap. Entity
    skills still set real subjects; unknown subjects still fail lint.
    Use the same "active" test as resolver lint (status not in INACTIVE).
    A free-text status such as "built, not scheduled" requires both linting and registration,
    so education-video-weekly failed the Skill resolver Action 29 times in a row."""
    p = path or Path(__file__).with_name("skill_subjects.yaml")
    if not p.exists():
        return []
    cfg = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    known = set((cfg.get("subjects") or {}).keys())
    missing = sorted(r["path"] for r in recs
                     if r["status"].lower() not in INACTIVE and not r["_subjects"] and r["path"] not in known)
    if not missing:
        return []
    lines = p.read_text(encoding="utf-8").split("\n")
    start = next(i for i, l in enumerate(lines) if l.rstrip() == "subjects:")
    end = next((i for i in range(start + 1, len(lines)) if lines[i] and not lines[i][0].isspace()), len(lines))
    while end > start + 1 and not lines[end - 1].strip():
        end -= 1
    lines[end:end] = [f"  {m}: []" for m in missing]
    p.write_text("\n".join(lines), encoding="utf-8")
    return missing


def _sealed(text: str) -> str:
    """The page with a last line that tells whether anyone changed it since."""
    return text.rstrip("\n") + f"\n\n<!-- seal {hashlib.sha256(text.rstrip(chr(10)).encode()).hexdigest()[:16]} -->\n"


def _keep_edits(p: Path) -> None:
    """Lines you added to one of our pages stay in a copy beside it, unless git already has them."""
    if p == JSON_OUT or not p.is_file():
        return
    was = p.read_text(encoding="utf-8", errors="replace")
    if was == _sealed(was.rsplit("\n\n<!-- seal ", 1)[0]):
        return
    kept = subprocess.run(["git", "-C", str(rs.VAULT), "show", f"HEAD:{p.relative_to(rs.VAULT).as_posix()}"], capture_output=True)
    if kept.returncode == 0 and kept.stdout == p.read_bytes():
        return
    n = 1
    while os.path.lexists(copy := p.with_name(f"{p.stem} (your copy {n}).md")):
        n += 1
    copy.write_bytes(p.read_bytes())
    print(f"{p.name} was changed by hand. That version is now {copy.name}")


def _ours(p: Path, text: str) -> bool:
    """A list this script or an earlier version of it made. A page of your own with that name is never replaced."""
    if p.is_symlink() or not p.is_file():
        return False
    was = p.read_text(encoding="utf-8", errors="replace")
    if p != JSON_OUT:
        shipped = ("# Skills index\n\nSee `RESOLVER.md` for the full when-to-use text.\n", "# Skill resolver\n\nSearch this file for the task's verbs and nouns before any task,")
        return was.split("\n", 1)[0] == text.split("\n", 1)[0] or was.startswith(shipped)
    try:
        d = json.loads(was)
        if isinstance(d, dict) and "generated_by" in d:
            return "build_skills.py" in str(d["generated_by"])
        return all(str(r["path"]).startswith("x_System/Skills/") for r in (d["skills"] if isinstance(d, dict) else d))
    except (ValueError, KeyError, TypeError):
        return False


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    recs = records()
    if not args.check:
        added = register_missing_subjects(recs)
        if added:
            print(f"registered default subjects for: {', '.join(added)}")
            recs = records()
    want = {JSON_OUT: render_json(recs), THIN_OUT: _sealed(render_thin(recs)),
            RESOLVER_OUT: _sealed(render_resolver(recs))}
    if args.check:
        bad = [p.name for p, t in want.items() if not p.exists() or p.read_text(encoding="utf-8") != t]
        print("skills inventory up to date" if not bad else f"stale: {', '.join(bad)}")
        return 1 if bad else 0
    if strange := [p.name for p in want if os.path.lexists(p) and not _ours(p, want[p])]:
        print(f"Nothing was written: {', '.join(strange)} in {SKILLS.name}/ is not a list this script made. Rename it, then run this again", file=sys.stderr)
        return 1
    for p, t in want.items():
        _keep_edits(p)
        p.write_text(t, encoding="utf-8")
    print(f"wrote {len(recs)} skills to {JSON_OUT.name}, {THIN_OUT.name} and {RESOLVER_OUT.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
