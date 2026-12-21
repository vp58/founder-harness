"""Unified CLI entry point for Founder Harness."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from founder_harness import __version__
from founder_harness.checkpoint import run_checkpoint_demo
from founder_harness.demo import run_benchmark, run_demo
from founder_harness.fleet import (
    default_agents_dir,
    format_agents_catalog,
    inspect_local_fleet,
    load_agents,
    run_fleet_demo,
)
from founder_harness.rules_compiler import load_rules_config, write_compiled
from founder_harness.skill_resolver import resolve_skills


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="founder-harness",
        description="Open-source founder agent workflow catalog and Python safety engine.",
    )
    parser.add_argument("--version", action="version", version=f"founder-harness {__version__}")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_fleet = sub.add_parser(
        "fleet",
        help="Inspect local workflow specs or run the offline synthetic simulation (--demo)",
    )
    p_fleet.add_argument(
        "--demo",
        action="store_true",
        help="Run the offline synthetic overnight simulation exercising real Python safety checks",
    )
    p_fleet.add_argument(
        "--mission",
        choices=["find-revenue", "get-famous", "founder-performance", "overnight-ops"],
        default=None,
        help="Filter workflows or synthetic fixtures by mission",
    )

    p_agents = sub.add_parser("agents", help="List all open-source founder agent workflow specs")
    p_agents.add_argument("--agents-dir", default=None, help="Directory containing agent packs")
    p_agents.add_argument("--pack", default=None, help="Filter by pack slug (e.g. revenue-and-deals)")

    sub.add_parser("demo", help="Run the 60-second offline safety engine demo (zero credentials)")
    sub.add_parser("bench", help="Run the 12-trap operational failure benchmark")

    p_cp = sub.add_parser("checkpoint", help="Run offline Level 6 artifact-freeze checkpoint demo")
    p_cp.add_argument("--demo", action="store_true", help="Run offline freeze-on-retry walkthrough")

    p_compile = sub.add_parser("compile", help="Compile rules.yaml into CLAUDE.md, AGENTS.md, and task modules")
    p_compile.add_argument("--config", default="config/rules.example.yaml", help="Path to rules.yaml")
    p_compile.add_argument("--out", default=".harness-build", help="Output directory")
    p_compile.add_argument("--check", action="store_true", help="Exit 1 if compiled files are out of date")

    p_resolve = sub.add_parser("resolve", help="Resolve matching on-demand skills and agents for a task")
    p_resolve.add_argument("task", help="Task description")
    p_resolve.add_argument("--skills-dir", default="skills", help="Directory containing SKILL.md files")
    p_resolve.add_argument("--include-agents", action="store_true", help="Also search the agents/ catalog")

    args = parser.parse_args(argv)

    if args.cmd == "fleet":
        if args.demo:
            return run_fleet_demo(mission_filter=args.mission)
        return inspect_local_fleet(mission_filter=args.mission)

    if args.cmd == "agents":
        root = Path(args.agents_dir) if args.agents_dir else default_agents_dir()
        specs = load_agents(root)
        print(format_agents_catalog(specs, pack_filter=args.pack))
        return 0

    if args.cmd == "demo":
        return run_demo()

    if args.cmd == "checkpoint":
        return run_checkpoint_demo()

    if args.cmd == "bench":
        results = run_benchmark()
        passed = sum(1 for r in results if r.caught)
        print(f"Founder Harness Benchmark: {passed}/{len(results)} traps caught\n")
        for r in results:
            mark = "PASS" if r.caught else "FAIL"
            print(f"  [{mark}] {r.id} ({r.category}): {r.description}")
        return 0 if passed == len(results) else 1

    if args.cmd == "compile":
        data = load_rules_config(Path(args.config))
        drifted = write_compiled(data, Path(args.out), check_only=args.check)
        if args.check:
            if drifted:
                print("Drift detected in:", ", ".join(drifted), file=sys.stderr)
                return 1
            print("Compiled rules are up to date.")
            return 0
        print(f"Compiled rules from {args.config} into {args.out}")
        return 0

    if args.cmd == "resolve":
        hits = resolve_skills(args.task, Path(args.skills_dir))
        if args.include_agents:
            agent_hits = resolve_skills(args.task, default_agents_dir())
            seen = {h.name for h in hits}
            for ah in agent_hits:
                if ah.name not in seen:
                    hits.append(ah)
        if not hits:
            print("No matching skills found.")
            return 0
        for h in hits:
            print(f"- {h.name} ({h.path}): {h.description}")
        return 0

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
