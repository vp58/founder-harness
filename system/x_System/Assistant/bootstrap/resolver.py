#!/usr/bin/env python3
"""Skill resolver simulator, golden-set test runner, coverage lint and match logger.

  python3 resolver.py "Send the client the recap"     # print all matching skills
  python3 resolver.py --json "..."                         # machine-readable
  python3 resolver.py --log example-agent "..."                   # also append the match line to today's daily note
  python3 resolver.py --test                               # golden set (tests/resolver_golden.yaml)
  python3 resolver.py --lint                               # coverage lint
  python3 resolver.py --all                                # lint + golden set; exit 1 on any failure
"""
from __future__ import annotations

import argparse
import datetime
import json
import sys
from collections import Counter
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).parent))
import skill_routing as sr  # noqa: E402

GOLDEN = Path(__file__).parent / "tests" / "resolver_golden.yaml"
ENTITY_TYPES = set(sr.SUBJECT_PHRASES)


def log_match(agent: str, text: str, res: dict) -> Path:
    now = datetime.datetime.now()
    daily = sr.b.rs.VAULT / "x_System/Assistant/daily" / f"{now:%Y-%m-%d}.md"
    t = now.strftime("%I:%M %p").lstrip("0")
    ents = ", ".join(f"{e['type']}={e['value']}" for e in res["entities"] if e["why"] != "cue word") or "none"
    line = f"- [{agent}] {t} resolver: \"{text[:100]}\" | entities: {ents} | skills: {', '.join(res['skills'][:12]) or 'none'}\n"
    with daily.open("a", encoding="utf-8") as f:
        f.write(line)
    return daily


def lint() -> list[str]:
    errs = []
    cfg = sr.config()
    idx = sr.trigger_index()
    paths = {r["path"] for r in sr.active()}
    for r in sr.active():
        p = r["path"]
        if p not in cfg["subjects"] and not r.get("_subjects"):
            errs.append(f"no subjects entry: {p} (add to skill_subjects.yaml or SKILL.md frontmatter `subjects:`)")
        bad = [s for s in sr.subjects_for(r) if s not in ENTITY_TYPES]
        if bad:
            errs.append(f"unknown subject {bad} on {p}")
        if len(idx[p]) < 15:
            errs.append(f"thin triggers ({len(idx[p])} < 15): {p}")
        for s in sr.subjects_for(r):
            if f"subject: {s}" not in idx[p]:
                errs.append(f"subject {s} not surfaced in triggers: {p}")
    for kind, rt in cfg["entity_routes"].items():
        for i, p in enumerate(rt["skills"]):
            if p not in paths:
                errs.append(f"entity route {kind} -> missing skill {p}")
            elif i == 0 and kind not in sr.subjects_for(next(r for r in sr.active() if r["path"] == p)):
                errs.append(f"route {kind} -> {p} (primary) but skill lacks subject {kind}")
    for kind in ENTITY_TYPES:
        if kind not in cfg["entity_routes"]:
            errs.append(f"entity type without route: {kind}")
    # Same name AND overlapping subjects means two entity skills compete: one must alias the other.
    # Other same-name pairs are disambiguated by path-qualified headings in RESOLVER.md.
    by_name: dict = {}
    for r in sr.active():
        by_name.setdefault(r["name"], []).append(r)
    al = cfg.get("aliases", {})
    for name, rs_ in by_name.items():
        for i, x in enumerate(rs_):
            for y in rs_[i + 1:]:
                if set(sr.subjects_for(x)) & set(sr.subjects_for(y)) and x["path"] not in al and y["path"] not in al:
                    errs.append(f"competing duplicate skill name without alias: {name} ({x['path']}, {y['path']})")
    holders: dict = {}
    for p, terms in idx.items():
        for k in {sr.skey(t) for t in terms}:
            holders.setdefault(k, []).append(p)
    protected = {r["path"]: {sr.skey(t) for t in sr._raw_terms(r)[1]} for r in sr.active()}
    for k, hs in holders.items():
        if len(hs) > sr.MAX_SHARE and not all(k in protected[p] for p in hs):
            errs.append(f"generic phrase in {len(hs)} skills: '{k}'")
    for p, terms in idx.items():
        if any(len(t) > sr.MAX_LEN for t in terms):
            errs.append(f"over-long phrase in {p}")
    return errs


def golden() -> tuple[int, int, list[str]]:
    cases = yaml.safe_load(GOLDEN.read_text(encoding="utf-8"))["cases"]
    fails = []
    for c in cases:
        res = sr.resolve(c["prompt"])
        got = res["skills"]
        miss = [e for e in c.get("expect", []) if e not in got]
        bad = [e for e in c.get("forbid", []) if e in got]
        first = c.get("first")
        wrong_first = first and (not got or got[0] != first)
        ents = {e["type"] for e in res["entities"]}
        miss_e = [e for e in c.get("entities", []) if e not in ents]
        if miss or bad or wrong_first or miss_e:
            fails.append(f"FAIL {c['prompt']!r}: missing={miss} forbidden={bad} first={got[:1] if wrong_first else 'ok'} missing_entities={miss_e} got={got[:10]}")
    return len(cases) - len(fails), len(cases), fails


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("text", nargs="?")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--log", metavar="AGENT")
    ap.add_argument("--test", action="store_true")
    ap.add_argument("--lint", action="store_true")
    ap.add_argument("--all", action="store_true")
    a = ap.parse_args()
    rc = 0
    if a.lint or a.all:
        errs = lint()
        print(f"lint: {'PASS' if not errs else 'FAIL'} ({len(errs)} issues)")
        for e in errs[:200]:
            print("  " + e)
        rc |= bool(errs)
    if a.test or a.all:
        ok, n, fails = golden()
        print(f"golden: {ok}/{n} pass")
        for f in fails:
            print("  " + f)
        rc |= bool(fails)
    if a.text:
        res = sr.resolve(a.text)
        if a.json:
            print(json.dumps(res, indent=1))
        else:
            print("entities:", ", ".join(f"{e['type']}={e['value']} ({e['why']})" for e in res["entities"]) or "none")
            print("entity skills (run first):", ", ".join(res["entity_skills"]) or "none")
            print("action skills (run all):", ", ".join(res["action_skills"][:15]) or "none")
        if a.log:
            print("logged to", log_match(a.log, a.text, res))
    return int(rc)


if __name__ == "__main__":
    raise SystemExit(main())
