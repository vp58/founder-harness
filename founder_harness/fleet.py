"""Agent workflow catalog loader, local workspace inspector, and offline synthetic fleet demo.

Zero third-party dependencies, zero API keys required.
"""

from __future__ import annotations

import tempfile
from dataclasses import dataclass
from pathlib import Path

from founder_harness.approval_gate import ApprovalGate, OutboundDraft
from founder_harness.context_sweep import ContextHit, InMemoryContextSource, run_pre_send_sweep
from founder_harness.router import CLIRunner, ConsumptionBlockedError, LocalCLIRouter
from founder_harness.skill_resolver import _parse_frontmatter


@dataclass(frozen=True)
class AgentSpec:
    name: str
    title: str
    pack: str
    pack_title: str
    schedule: str
    mission: str
    description: str
    guardrails: str
    path: Path


@dataclass(frozen=True)
class SimulatedFixture:
    agent: str
    pack: str
    mission: str
    sim_time: str
    title: str
    detail: str
    draft: OutboundDraft | None


PACK_ORDER = (
    "revenue-and-deals",
    "growth-and-fame",
    "founder-performance",
    "operations-and-leverage",
)


def default_agents_dir() -> Path:
    return Path(__file__).resolve().parent.parent / "agents"


def default_skills_dir() -> Path:
    return Path(__file__).resolve().parent.parent / "skills"


def load_agents(agents_dir: Path | None = None) -> list[AgentSpec]:
    root = agents_dir if agents_dir is not None else default_agents_dir()
    if not root.exists():
        return []
    specs: list[AgentSpec] = []
    for skill_md in sorted(root.rglob("SKILL.md")):
        meta = _parse_frontmatter(skill_md.read_text(encoding="utf-8"))
        pack = meta.get("pack") or skill_md.parent.parent.name
        specs.append(
            AgentSpec(
                name=meta.get("name") or skill_md.parent.name,
                title=meta.get("title") or skill_md.parent.name,
                pack=pack,
                pack_title=meta.get("pack_title") or pack.replace("-", " ").title(),
                schedule=meta.get("schedule") or "On demand",
                mission=meta.get("mission") or "overnight-ops",
                description=meta.get("description") or "",
                guardrails=meta.get("guardrails") or "approval-gated",
                path=skill_md,
            )
        )
    order_map = {p: i for i, p in enumerate(PACK_ORDER)}
    specs.sort(key=lambda s: (order_map.get(s.pack, 99), s.name))
    return specs


def build_synthetic_fixtures() -> list[SimulatedFixture]:
    """Synthetic overnight fixtures (all simulated between 11:30 PM and 6:30 AM)."""
    return [
        SimulatedFixture(
            agent="backlink-aio-outreach",
            pack="Revenue & Pipeline",
            mission="find-revenue",
            sim_time="11:45 PM",
            title="[SYNTHETIC] Editorial inclusion pitch drafted for Example Guide",
            detail="Staged unsent draft for review against configured budget ceiling",
            draft=OutboundDraft(
                channel="email",
                recipients=("editor@example-guide.example",),
                subject="Product update for Example Guide roundup",
                body="Sharing updated benchmarks for ExampleCo ahead of your Q1 guide refresh.",
            ),
        ),
        SimulatedFixture(
            agent="bizdev-pulse",
            pack="Revenue & Pipeline",
            mission="find-revenue",
            sim_time="12:15 AM",
            title="[SYNTHETIC] Channel partner intro drafted for Northwind Consulting",
            detail="Mapped warm path and staged intro for founder approval",
            draft=OutboundDraft(
                channel="email",
                recipients=("partners@northwind.example",),
                subject="Co-marketing idea for Q1",
                body="Would love to compare notes on a joint webinar for our shared customer base.",
            ),
        ),
        SimulatedFixture(
            agent="paid-ads-optimizer",
            pack="Revenue & Pipeline",
            mission="find-revenue",
            sim_time="1:10 AM",
            title="[SYNTHETIC] Paid campaign review: 1 ad set flagged over target CPA",
            detail="Read-only verdict staged; zero automated budget mutations",
            draft=OutboundDraft(
                channel="ads-change",
                recipients=("ads-ops@example-co.example",),
                subject="Pause Campaign B ad set (example CPA above threshold)",
                body="Proposed action: pause Ad Set B after sample threshold reached.",
            ),
        ),
        SimulatedFixture(
            agent="daily-content-driver",
            pack="Growth & Distribution",
            mission="get-famous",
            sim_time="2:00 AM",
            title="[SYNTHETIC] Founder build-log thread drafted from sample changelog",
            detail="Two alternate hooks staged locally; zero auto-posting",
            draft=OutboundDraft(
                channel="social",
                recipients=("draft-queue@example-co.example",),
                subject="Shipping deterministic agent approval gates",
                body="Draft thread walking through SHA-256 payload pinning for outbound drafts.",
            ),
        ),
        SimulatedFixture(
            agent="seo-aeo-agent",
            pack="Growth & Distribution",
            mission="get-famous",
            sim_time="2:40 AM",
            title="[SYNTHETIC] 2 comparison pages queued for draft refresh",
            detail="Flagged 1 broken internal link in local staging brief",
            draft=None,
        ),
        SimulatedFixture(
            agent="content-admin",
            pack="Growth & Distribution",
            mission="get-famous",
            sim_time="3:15 AM",
            title="[SYNTHETIC] Publishing queue check: 1 overdue newsletter draft",
            detail="Prepared editor reminder draft for human approval",
            draft=OutboundDraft(
                channel="slack",
                recipients=("editor@example-co.example",),
                subject="Thursday newsletter draft check-in",
                body="Checking if Thursday's newsletter draft is ready for review.",
            ),
        ),
        SimulatedFixture(
            agent="speaking-podcast-scout",
            pack="Growth & Distribution",
            mission="get-famous",
            sim_time="3:50 AM",
            title="[SYNTHETIC] 1 open conference CFP matched to founder talk track",
            detail="Calendar checked; draft proposal staged locally",
            draft=OutboundDraft(
                channel="email",
                recipients=("cfp@devconf.example",),
                subject="Talk proposal: Code-enforced guardrails for AI agents",
                body="Submitting a 25-minute technical session on deterministic approval gates.",
            ),
        ),
        SimulatedFixture(
            agent="executive-coach",
            pack="Founder Performance",
            mission="founder-performance",
            sim_time="4:30 AM",
            title="[SYNTHETIC] 3-bullet focus brief comparing sample calendar vs Q1 goal",
            detail="Private FYI only (no outbound action)",
            draft=None,
        ),
        SimulatedFixture(
            agent="wellness-agent",
            pack="Founder Performance",
            mission="founder-performance",
            sim_time="5:00 AM",
            title="[SYNTHETIC] Morning recovery check-in prompt (local-model mode)",
            detail="Private local log only; Ollama recommended for sensitive health notes",
            draft=None,
        ),
        SimulatedFixture(
            agent="overnight-asset-factory",
            pack="Operations & Leverage",
            mission="overnight-ops",
            sim_time="5:30 AM",
            title="[SYNTHETIC] Draft competitor feature matrix staged locally",
            detail="Read-only local Markdown artifact waiting for morning review",
            draft=None,
        ),
        SimulatedFixture(
            agent="task-governor",
            pack="Operations & Leverage",
            mission="overnight-ops",
            sim_time="6:05 AM",
            title="[SYNTHETIC] Stalled renewal follow-up checked against Slack history",
            detail="Passed through real ContextSweep engine below before staging",
            draft=OutboundDraft(
                channel="email",
                recipients=("alex@acme.example",),
                subject="Following up on Acme renewal",
                body="Checking in on next steps for the Acme renewal.",
            ),
        ),
        SimulatedFixture(
            agent="morning-pulse-brief",
            pack="Operations & Leverage",
            mission="overnight-ops",
            sim_time="6:30 AM",
            title="[SYNTHETIC] 7:00 AM briefing compiled across staged local outputs",
            detail="Read-only digest summarizing items awaiting founder review",
            draft=None,
        ),
    ]


def format_agents_catalog(specs: list[AgentSpec], pack_filter: str | None = None) -> str:
    filtered = [s for s in specs if not pack_filter or s.pack == pack_filter]
    if not filtered:
        return "No matching agent workflow specs found."
    lines = [
        f"Founder Harness Agent Workflow Catalog ({len(filtered)} open-source SKILL.md specs)",
        "=" * 72,
    ]
    current_pack = None
    for s in filtered:
        if s.pack != current_pack:
            current_pack = s.pack
            lines.append(f"\n[{s.pack_title}] ({s.pack} | mission: {s.mission})")
        lines.append(f"  - {s.title} (`{s.name}`) | {s.schedule}")
        lines.append(f"    {s.description}")
    lines.append("")
    lines.append("Run `python3 -m founder_harness fleet --demo` to run the offline synthetic simulation.")
    return "\n".join(lines)


def inspect_local_fleet(
    agents_dir: Path | None = None,
    skills_dir: Path | None = None,
    mission_filter: str | None = None,
) -> int:
    """Honest non-demo inspector: reports real local files without simulating execution."""
    a_root = agents_dir if agents_dir is not None else default_agents_dir()
    s_root = skills_dir if skills_dir is not None else default_skills_dir()
    specs = load_agents(a_root)
    if mission_filter:
        specs = [s for s in specs if s.mission == mission_filter]
    core_skills = sorted(s_root.rglob("SKILL.md")) if s_root.exists() else []
    packs = sorted({s.pack for s in specs})

    print("=" * 72)
    print("FOUNDER HARNESS | LOCAL WORKSPACE STATUS (NON-DEMO)")
    print("=" * 72)
    print(f"Agent workflow specs found: {len(specs)} across {len(packs)} pack(s) ({a_root})")
    print(f"Core safety skills found:   {len(core_skills)} ({s_root})")
    if mission_filter:
        print(f"Mission filter active:      {mission_filter}")
    print("")
    print("Execution status: No live LLM execution loop or scheduler is wired in v0.2.0.")
    print("This release ships the Python safety engine (ApprovalGate, ContextSweep,")
    print("LocalCLIRouter, RulesCompiler) plus portable SKILL.md workflow specifications.")
    print("")
    print("Next commands you can run offline right now:")
    print("  python3 -m founder_harness fleet --demo   # Offline synthetic simulation + real engine checks")
    print("  python3 -m founder_harness agents         # Browse all 15 agent workflow specs")
    print("  python3 -m founder_harness demo           # 60-second safety engine walkthrough")
    print("  python3 -m founder_harness bench          # 12-trap operational failure benchmark")
    return 0


def run_fleet_demo(mission_filter: str | None = None, agents_dir: Path | None = None) -> int:
    """Offline synthetic simulation that exercises real ApprovalGate, ContextSweep, and Router code."""
    catalog = load_agents(agents_dir)
    catalog_names = {s.name for s in catalog}
    fixtures = build_synthetic_fixtures()
    if mission_filter:
        fixtures = [f for f in fixtures if f.mission == mission_filter]

    packs_represented = sorted({f.pack for f in fixtures})
    print("=" * 74)
    print("FOUNDER HARNESS | SYNTHETIC SIMULATION (OFFLINE FIXTURES - NOT A LIVE RUN)")
    print("=" * 74)
    print(
        f"Catalog specs on disk: {len(catalog)} | Simulated fixtures shown: {len(fixtures)} "
        f"across {len(packs_represented)} pack(s)."
    )
    if mission_filter:
        print(f"Mission filter: {mission_filter}")
    print("All business items below are synthetic fixtures; safety checks execute real Python code.\n")

    staged_count = 0
    sweep_blocked_count = 0

    with tempfile.TemporaryDirectory() as tmp:
        gate = ApprovalGate(Path(tmp))
        slack_source = InMemoryContextSource(
            name="slack",
            hits=[
                ContextHit(
                    source="slack",
                    kind="already_replied",
                    summary="Teammate already replied to alex@acme.example on Acme renewal.",
                    timestamp="2026-12-20T22:15:00Z",
                )
            ],
        )

        for idx, item in enumerate(fixtures, start=1):
            in_cat = "catalog:ok" if item.agent in catalog_names else "catalog:missing"
            print(f"{idx:2d}. [{item.sim_time} | {item.pack}] {item.agent} ({in_cat})")
            print(f"    Fixture: {item.title}")
            print(f"    Detail:  {item.detail}")
            if item.draft is None:
                print("    Engine:  Read-only / local FYI (no outbound draft)")
                continue

            sweep = run_pre_send_sweep(
                recipients=item.draft.recipients,
                subject=item.draft.subject,
                body=item.draft.body,
                sources=[slack_source],
            )
            if not sweep.safe_to_stage:
                sweep_blocked_count += 1
                print(f"    Engine:  BLOCKED by real ContextSweep ({sweep.blockers[0]})")
            else:
                rec = gate.stage(item.draft)
                staged_count += 1
                print(f"    Engine:  STAGED via real ApprovalGate (sha256:{rec.sha[:16]}, status={rec.status})")

        router = LocalCLIRouter(
            [
                CLIRunner(name="claude-local", command="claude", allowance_pct_used=100.0),
                CLIRunner(name="codex-local", command="codex", allowance_pct_used=99.0),
                CLIRunner(name="openai-metered", command="openai", metered=True),
            ]
        )
        router_blocked = False
        try:
            router.pick()
        except ConsumptionBlockedError:
            router_blocked = True

    print("\n" + "-" * 74)
    print("REAL PYTHON ENGINE CHECKS EXECUTED IN THIS SIMULATION:")
    print(f"  - ApprovalGate.stage() SHA-256 pinned drafts: {staged_count} (0 sent without approval)")
    print(f"  - ContextSweep pre-send duplicate blocks:     {sweep_blocked_count}")
    print(f"  - LocalCLIRouter fail-closed metered block:   {'PASS (blocked spillover)' if router_blocked else 'FAIL'}")
    print("-" * 74)
    return 0
