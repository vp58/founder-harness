#!/usr/bin/env python3
"""Read-only instruction health check: dead local paths and new-rule clashes."""
from __future__ import annotations
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(next(p for p in _Path(__file__).resolve().parents if (p / "x_System").is_dir()) / "x_System/Scripts"))
import owner_settings as _owner_settings      # the owner's time zone (owner.yaml), read each time this runs

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path
from zoneinfo import ZoneInfo

VAULT = Path(__file__).resolve().parents[5]
RULES = VAULT / "x_System/Assistant/bootstrap/rules.yaml"
SKILLS = VAULT / "x_System/Skills"
MEMORY = Path.home() / ".claude/projects/-harness/memory"
STATE = VAULT / "x_System/Assistant/logs/instruction-health-state.json"
ROUTER = VAULT / "x_System/Assistant/router/route.py"
SEND = VAULT / "x_System/Scripts/notify.py"
ALWAYS_ON = VAULT / "x_System/Assistant/scripts/always_on.py"
ET = ZoneInfo(_owner_settings.time_zone())

VENDORED_PARTS = {
    "cybersecurity-skills", "trailofbits-skills", "microsoft-skills", "ui-ux-pro-max",
    "marketingskills", "snyk-studio-mcp", "founder-harness-export",
}
TOKEN = re.compile(r"[a-z][a-z0-9_-]{2,}")
BACKTICK = re.compile(r"`([^`\n]+)`")
ABS_ROOT = "__HARNESS_HOME__/"
LOCAL_PREFIXES = ("x_System/", "Atlas/", "Efforts/", "Inbox/", "Calendar/", "CLAUDE.md", "AGENTS.md", "grok.md")
SKIP_PATH_BITS = ("<", ">", "*", "$", "{", "}", "...", "|", "\\n", "--")
REQUIRED_FILE_SUFFIXES = (".md", ".py", ".sh", ".plist")
OPTIONAL_PATH_PREFIXES = (
    "x_System/Credentials/", "x_System/Assistant/logs/", "x_System/Assistant/state/",
)
PROSPECTIVE_WORDS = re.compile(
    r"\b(if .* exists|if .* missing|does not exist|first run|create|generate|write|append|"
    r"save|upload|output|update|retired|supersedes)\b",
    re.IGNORECASE,
)


def now() -> dt.datetime:
    return dt.datetime.now(ET)


def read_state() -> dict:
    try:
        return json.loads(STATE.read_text())
    except Exception:
        return {"digests": {}, "last_findings": {}, "pending": []}


def write_state(data: dict) -> None:
    STATE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE.with_name(f"{STATE.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, indent=1, sort_keys=True) + "\n")
    tmp.replace(STATE)


def digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def first_party_skills() -> list[Path]:
    out = []
    for path in SKILLS.rglob("SKILL.md"):
        rel = path.relative_to(SKILLS)
        if any(part in VENDORED_PARTS for part in rel.parts):
            continue
        if any(part.startswith(".") for part in rel.parts):
            continue
        out.append(path)
    return sorted(out)


def instruction_files() -> list[Path]:
    files = [RULES, *first_party_skills()]
    if MEMORY.exists():
        files.extend(sorted(MEMORY.glob("*.md")))
    return [p for p in files if p.exists()]


def load_units() -> dict[str, str]:
    """Stable review units. Canonical rules are individual; skills and memories are files."""
    units: dict[str, str] = {}
    try:
        import yaml
        data = yaml.safe_load(RULES.read_text())
        for rule in data.get("rules", []):
            rid = rule.get("id")
            if rid:
                units[f"rule:{rid}"] = "\n".join(
                    str(rule.get(k, "")) for k in ("title", "applies_to", "statement")
                ).strip()
    except Exception as exc:
        raise RuntimeError(f"rules.yaml could not be parsed: {exc}") from exc
    for path in first_party_skills():
        units[f"skill:{path.relative_to(VAULT)}"] = path.read_text(errors="replace")
    if MEMORY.exists():
        for path in sorted(MEMORY.glob("*.md")):
            units[f"memory:{path.name}"] = path.read_text(errors="replace")
    return units


def clean_candidate(raw: str) -> str | None:
    s = raw.strip().strip(".,;:()[]'\"")
    if s.startswith(ABS_ROOT):
        s = s[len(ABS_ROOT):]
    if not s.startswith(LOCAL_PREFIXES):
        return None
    if any(bit in s for bit in SKIP_PATH_BITS) or "://" in s or " " in s:
        return None
    return s.rstrip(".,;:")


def required_file_reference(candidate: str, line: str) -> bool:
    """Keep high-confidence live file references, not templates or future outputs."""
    if re.search(r"\b(?:YYYY|MM|DD|NAME|COMPANY)\b", candidate, re.IGNORECASE):
        return False
    if candidate.startswith(OPTIONAL_PATH_PREFIXES):
        return False
    if not candidate.endswith(REQUIRED_FILE_SUFFIXES):
        return False
    if PROSPECTIVE_WORDS.search(line):
        return False
    return True


def dead_paths(files: list[Path]) -> list[dict]:
    findings: list[dict] = []
    seen = set()
    for source in files:
        text = source.read_text(errors="replace")
        for line_no, line in enumerate(text.splitlines(), 1):
            for match in BACKTICK.finditer(line):
                candidate = clean_candidate(match.group(1))
                if not candidate or not required_file_reference(candidate, line):
                    continue
                target = VAULT / candidate
                key = (str(source), candidate)
                if key in seen or target.exists():
                    continue
                seen.add(key)
                findings.append({
                    "kind": "dead_path", "source": display(source), "line": line_no,
                    "target": candidate, "quote": line.strip()[:300],
                })
    return findings


def display(path: Path) -> str:
    try:
        return str(path.relative_to(VAULT))
    except ValueError:
        return f"Claude memory/{path.name}"


def terms(text: str) -> Counter:
    stop = {"the", "and", "that", "this", "with", "from", "when", "only", "never", "every", "rule", "skill"}
    return Counter(t for t in TOKEN.findall(text.lower()) if t not in stop)


def related(changed_id: str, units: dict[str, str], limit: int = 10) -> list[tuple[str, str]]:
    base = terms(units[changed_id])
    ranked = []
    for uid, text in units.items():
        if uid == changed_id:
            continue
        other = terms(text)
        score = sum(min(n, other.get(t, 0)) for t, n in base.items())
        if score:
            ranked.append((score, uid, text))
    ranked.sort(reverse=True)
    return [(uid, text) for _, uid, text in ranked[:limit]]


def review_prompt(changed: list[str], units: dict[str, str]) -> str:
    blocks = []
    for uid in changed:
        candidates = related(uid, units)
        ctext = "\n\n".join(f"EXISTING {cid}\n{text[:5000]}" for cid, text in candidates)
        blocks.append(f"CHANGED {uid}\n{units[uid][:12000]}\n\nCANDIDATES\n{ctext}")
    return """You are checking agent instructions for direct operational contradictions.
Return JSON only, as an array. Report a conflict only when both instructions can apply to the same situation and require incompatible actions or facts. Different scope, a newer explicit exception, history, examples, and extra detail are not conflicts. Every finding must quote the exact incompatible words from both sides. Schema:
[{"changed":"unit id","conflicts_with":"unit id","changed_quote":"exact quote","existing_quote":"exact quote","reason":"one plain sentence"}]
Return [] when there is no direct conflict.

""" + "\n\n=====\n\n".join(blocks)


def parse_json_array(text: str) -> list[dict]:
    for match in reversed(list(re.finditer(r"\[[\s\S]*\]", text))):
        try:
            value = json.loads(match.group(0))
        except Exception:
            continue
        if isinstance(value, list):
            return [x for x in value if isinstance(x, dict)]
    raise RuntimeError("reviewer returned no JSON array")


def model_review(changed: list[str], units: dict[str, str], runner=None) -> list[dict]:
    if not changed:
        return []
    findings = []
    for start in range(0, len(changed), 3):
        batch = changed[start:start + 3]
        prompt = review_prompt(batch, units)
        if runner:
            output = runner(prompt)
        else:
            env = dict(os.environ)
            env.pop("OPENAI_API_KEY", None)
            env.pop("ANTHROPIC_API_KEY", None)
            p = subprocess.run(
                [sys.executable, str(ROUTER), "cx-analysis", "--scope", "personal", "--task-type", "qa", "--effort", "low"],
                input=prompt, text=True, capture_output=True, timeout=900, env=env,
            )
            if p.returncode:
                raise RuntimeError((p.stderr or p.stdout or f"reviewer exit {p.returncode}")[-500:])
            output = p.stdout
        findings.extend(parse_json_array(output))
    return findings


def finding_key(item: dict) -> str:
    stable = {k: item.get(k) for k in sorted(item) if k not in {"at"}}
    return digest(json.dumps(stable, sort_keys=True))[:16]


def should_alert(findings: list[dict], state: dict, mark_alerted: bool = True) -> list[dict]:
    last = state.get("last_findings", {})
    now_ts = now().timestamp()
    due = []
    current = {}
    for item in findings:
        key = finding_key(item)
        previous = last.get(key, {})
        current[key] = {"last_seen": now_ts, "last_alerted": previous.get("last_alerted", 0)}
        if mark_alerted and now_ts - float(previous.get("last_alerted", 0)) >= 86400:
            due.append(item)
            current[key]["last_alerted"] = now_ts
    state["last_findings"] = current
    return due


def post_alert(findings: list[dict], degraded: str = "") -> None:
    lines = [":rotating_light: **instruction health found a problem**", f"**Time:** {now().strftime('%Y-%m-%d %-I:%M %p ET')}"]
    if degraded:
        lines += [f"**Reason:** {degraded}", "**Impact:** New or changed instructions were not compared for clashes.", "**Recovery:** The nightly job will try again. Dead-path checks still ran."]
    else:
        lines.append(f"**Impact:** {len(findings)} dead reference or instruction clash needs review. Nothing was edited.")
        for item in findings[:12]:
            if item.get("kind") == "dead_path":
                lines.append(f"- Missing `{item['target']}` referenced by `{item['source']}:{item['line']}`")
            else:
                lines.append(f"- `{item.get('changed')}` conflicts with `{item.get('conflicts_with')}`: {item.get('reason', '')[:180]}")
        if len(findings) > 12:
            lines.append(f"- {len(findings) - 12} more are in the bootstrap-lint log.")
        lines.append("**Recovery:** Review the cited instructions and keep the newer explicit decision. The checker makes no edits.")
    p = subprocess.run([sys.executable, str(SEND), "--channel-id", "errors", "--message", "\n".join(lines), "--mention-owner"], capture_output=True, text=True, timeout=180)
    if p.returncode:
        raise RuntimeError(f"Discord error alert failed: {(p.stderr or p.stdout)[-300:]}")


def always_on(state_name: str, why: str = "") -> None:
    next_check = (now() + dt.timedelta(days=1)).isoformat(timespec="seconds")
    code = f"import importlib.util; p={str(ALWAYS_ON)!r}; s=importlib.util.spec_from_file_location('ao',p); m=importlib.util.module_from_spec(s); s.loader.exec_module(m); m.report('bootstrap-lint',{state_name!r},{why!r},{next_check!r})"
    subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=20)


def cmd_run(args) -> int:
    state = read_state()
    units = load_units()
    current = {uid: digest(text) for uid, text in units.items()}
    prior = state.get("digests", {})
    changed = sorted(units) if args.review_all else sorted(uid for uid, sha in current.items() if prior and prior.get(uid) != sha)
    paths = dead_paths(instruction_files())
    degraded = ""
    clashes: list[dict] = []
    processed = changed[:25]
    try:
        clashes = model_review(processed, units)
        for item in clashes:
            item["kind"] = "clash"
        if len(changed) > len(processed):
            degraded = f"{len(changed) - len(processed)} changed instruction units remain for the next run"
    except Exception as exc:
        degraded = f"model reviewer failed: {type(exc).__name__}: {str(exc)[:300]}"

    findings = paths + clashes
    due = should_alert(findings, state, mark_alerted=not args.no_alert)
    if not prior:
        state["baseline_created_at"] = now().isoformat(timespec="seconds")
    if not degraded:
        state["digests"] = current
    else:
        done = set(processed) if clashes or not changed else set()
        merged = dict(prior)
        for uid in done:
            merged[uid] = current[uid]
        state["digests"] = merged or current if not prior else merged
    state["last_run_at"] = now().isoformat(timespec="seconds")
    state["last_summary"] = {"units": len(units), "changed": len(changed), "dead_paths": len(paths), "clashes": len(clashes), "degraded": degraded}
    write_state(state)

    if not args.no_alert:
        if degraded:
            post_alert([], degraded)
        elif due:
            post_alert(due)
    if degraded:
        always_on("degraded", degraded)
        print(f"instruction health degraded: {degraded}")
        return 0
    always_on("working")
    print(f"instruction health clean run: {len(units)} units, {len(changed)} changed, {len(paths)} dead paths, {len(clashes)} clashes")
    for item in findings:
        print(json.dumps(item, ensure_ascii=False))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    run = sub.add_parser("run")
    run.add_argument("--review-all", action="store_true")
    run.add_argument("--no-alert", action="store_true")
    args = ap.parse_args()
    return cmd_run(args)


if __name__ == "__main__":
    raise SystemExit(main())

