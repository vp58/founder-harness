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
from founder_harness.starter import run_doctor, run_fill, run_init, run_chat, run_job, run_join, run_model, run_network, run_owner, run_packs, run_schedules, run_setup
from founder_harness.town import run_town


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="founder-harness",
        description="Install, update and schedule Founder Harness, plus its small Python safety tools.",
    )
    parser.add_argument("--version", action="version", version=f"founder-harness {__version__}")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_init = sub.add_parser(
        "init",
        help="Install the full setup in a new or existing folder: ACE folders, agent files, rules, and all workflows",
    )
    p_init.add_argument("target", help="Folder to create or add to (existing files are never overwritten)")
    p_init.add_argument("--owner", action="append", default=[], metavar="KEY=VALUE", help="A setting, such as time_zone=Europe/Berlin (skips the questions)")
    p_init.add_argument("--pack", action="append", default=[], help="Also add an optional pack (see: harness packs)")

    p_update = sub.add_parser("update", help="Bring in new and improved files; every file you edited stays yours")
    p_update.add_argument("target", help="Folder created by init")

    p_setup = sub.add_parser("setup", help="Add the Python packages the scripts use, inside your folder only")
    p_setup.add_argument("--folder", default=".", help="Folder created by init")

    p_fill = sub.add_parser("fill", help="Put your own email, company, product and Discord id in place of the stand-ins")
    p_fill.add_argument("name", nargs="?", default=None, help="work-email, personal-email, domain, company, product or discord-id")
    p_fill.add_argument("value", nargs="?", default=None)
    p_fill.add_argument("--folder", default=".", help="Folder created by init")

    p_owner = sub.add_parser("owner", help="Show or change your settings: name, sign-off, time zone, approval channel")
    p_owner.add_argument("sets", nargs="*", metavar="KEY=VALUE")
    p_owner.add_argument("--folder", default=".", help="Folder created by init")

    subs = sub.add_parser("subscriptions", help="List, add, order or remove local subscriptions")
    subs.add_argument("action", nargs="?", default="list", choices=("list", "add", "order", "remove", "reset"))
    subs.add_argument("values", nargs="*", metavar="NAME")
    subs.add_argument("--login", metavar="FOLDER")
    subs.add_argument("--folder", default=".")
    worker = sub.add_parser("worker", help="Run a task from standard input with the subscription manager")
    worker.add_argument("--resume", metavar="RUN", help="Continue a stopped task with the same input and permissions")
    worker.add_argument("--folder", default=".")
    worker.add_argument("--allow-commands", action="store_true")
    p_model = sub.add_parser("model", help="Legacy single-app settings")
    p_model.add_argument("name", nargs="?", default=None, help="auto, claude, codex, gemini or custom")
    p_model.add_argument("--model", default=None, help="The model by the name that app uses. Empty: the app's own choice")
    p_model.add_argument("--login", default=None, metavar="FOLDER", help="The login folder of another subscription, on this computer. default: the usual one")
    p_model.add_argument("--command", default=None, help="With custom: how to start your own AI, with {prompt} where the text goes")
    p_model.add_argument("--folder", default=".", help="Folder created by init")

    p_chat = sub.add_parser("chat", help="Start a conversation in this folder")
    p_chat.add_argument("--allow-commands", action="store_true", help="Allow managed chat to run commands under the installed safety checks")
    p_chat.add_argument("--session", help="Continue a named conversation on this computer")
    mode = p_chat.add_mutually_exclusive_group()
    mode.add_argument("--once", action="store_true", help="Read one full request from stdin")
    mode.add_argument("--discord-dm", metavar="ID", help="Listen in an owner-only Discord DM")
    p_chat.add_argument("--folder", default=".", help="Folder created by init")

    p_packs = sub.add_parser("packs", help="List the optional packs, or turn one on or off")
    p_packs.add_argument("--enable", default=None)
    p_packs.add_argument("--disable", default=None)
    p_packs.add_argument("--folder", default=".", help="Folder created by init")

    p_doctor = sub.add_parser("doctor", help="Check an installed folder and say what to fix")
    p_doctor.add_argument("--folder", default=".", help="Folder created by init")

    p_sched = sub.add_parser("schedules", help="List the recurring jobs that ship with the system (all off)")
    p_sched.add_argument("--folder", default=".", help="Folder created by init")
    p_sched.add_argument("--show", default=None, help="Print one schedule")
    p_sched.add_argument("--enable", default=None, help="Turn one schedule on")
    p_sched.add_argument("--disable", default=None, help="Turn one schedule off")
    p_sched.add_argument("--run-now", default=None, metavar="JOB", help="Run one job once, here, and watch it. Changes no schedule")
    p_sched.add_argument("--allow-commands", action="store_true", help="With --enable or --run-now: let this job run commands on this computer without asking")

    p_sched.add_argument("--on", default=None, metavar="COMPUTER[,BACKUP]", help="In a network: which computer runs it, then any backups in order")

    p_net = sub.add_parser("network", help="See and manage every computer that shares this folder: one, two or many, at home or in a cloud")
    p_net.add_argument("action", nargs="?", default="status", choices=["status", "start", "sync", "review", "accept", "resolve", "add", "set", "remove"])
    p_net.add_argument("value", nargs="?", default=None, help="start: the private git repository. add, set, remove: the computer")
    p_net.add_argument("--name", default=None, help="start: what to call this computer")
    p_net.add_argument("--label", default=None, metavar="A,B", help="What the computer is good for, such as always-on, render or browser")
    p_net.add_argument("--address", default=None, metavar="USER@HOST", help="Only if agents may reach it over SSH")
    p_net.add_argument("--read-only", action="store_true", help="add: a computer that may read the folder and never change it")
    p_net.add_argument("--private", action="store_true", help="start: you checked yourself that nobody else can read the repository")
    p_net.add_argument("--no-auto-sync", action="store_true", help="start: sync only when you ask")
    p_net.add_argument("--folder", default=".", help="Folder created by init")

    p_join = sub.add_parser("join", help="Bring this computer into a network you started on another one")
    p_join.add_argument("repository", help="The private git repository that holds your folder")
    p_join.add_argument("target", help="New folder on this computer")
    p_join.add_argument("--name", default=None, help="What to call this computer, such as server-1")
    p_join.add_argument("--label", default="", metavar="A,B")
    p_join.add_argument("--address", default="", metavar="USER@HOST")
    p_join.add_argument("--read-only", action="store_true", help="This computer only reads the folder. Add it to the list first")
    p_join.add_argument("--trust-network", action="store_true", help="Take in scripts and settings from the other computers without asking here")
    p_join.add_argument("--no-auto-sync", action="store_true", help="Sync only when you ask")

    p_job = sub.add_parser("run-job", help="Used by the schedules: run one job if this computer should run it now")
    p_job.add_argument("name")
    p_job.add_argument("--folder", default=".")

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

    p_town = sub.add_parser("town", help="See your agents as characters in a 3D town, in six themes")
    p_town.add_argument("--agents", type=Path, default=None, metavar="FILE", help="Your agents as JSON (default: made-up demo agents)")
    p_town.add_argument("--theme", default=None, help="Open one theme: dogs, cats, humans, aliens, crimps or velts (default: dogs)")
    p_town.add_argument("--port", type=int, default=8765)
    p_town.add_argument("--no-open", action="store_true", help="Do not open the browser")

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

    if args.cmd in ("subscriptions", "worker", "init", "update", "schedules", "doctor", "setup", "fill", "owner", "packs", "network", "join", "run-job", "model", "chat"):
        try:
            if args.cmd in ("subscriptions", "worker"):
                from founder_harness import subscriptions
                return subscriptions.cli(args)
            if args.cmd == "doctor":
                return run_doctor(Path(args.folder))
            if args.cmd == "owner":
                return run_owner(Path(args.folder), args.sets)
            if args.cmd == "model":
                return run_model(Path(args.folder), args.name, args.model, args.login, args.command)
            if args.cmd == "chat":
                return run_chat(Path(args.folder), args.allow_commands, args.session, args.once, args.discord_dm)
            if args.cmd == "packs":
                return run_packs(Path(args.folder), enable=args.enable, disable=args.disable)
            if args.cmd == "fill":
                return run_fill(Path(args.folder), args.name, args.value)
            if args.cmd == "setup":
                return run_setup(Path(args.folder))
            if args.cmd == "schedules":
                return run_schedules(Path(args.folder), show=args.show, enable=args.enable, disable=args.disable, commands=args.allow_commands, on=args.on, now=args.run_now)
            if args.cmd == "network":
                if args.action == "add" and not args.read_only:
                    raise ValueError("a computer adds itself when it joins: python3 -m founder_harness join <repository> <folder> --name server-1. Use add only with --read-only")
                return run_network(Path(args.folder), args.action, args.value, args.name, args.label, args.address, auto=not args.no_auto_sync, private=args.private)
            if args.cmd == "join":
                return run_join(args.repository, Path(args.target), name=args.name, labels=[x for x in args.label.split(",") if x], address=args.address,
                                read_only=args.read_only, guard=not args.trust_network, auto=not args.no_auto_sync)
            if args.cmd == "run-job":
                return run_job(Path(args.folder), args.name)
            if args.cmd == "init":
                return run_init(Path(args.target), owner=args.owner, packs=args.pack)
            return run_init(Path(args.target), update=True)
        except (ValueError, OSError) as exc:
            print(f"{args.cmd} stopped: {exc}", file=sys.stderr)
            return 1

    if args.cmd == "town":
        try:
            return run_town(args.agents, theme=args.theme, port=args.port, open_page=not args.no_open)
        except (ValueError, OSError) as exc:
            print(f"town stopped: {exc}", file=sys.stderr)
            return 1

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
