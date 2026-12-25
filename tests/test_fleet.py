"""Tests for the Founder Harness 15-workflow catalog, non-demo inspector, and synthetic simulation."""

from __future__ import annotations

import io
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from founder_harness.cli import main
from founder_harness.fleet import (
    build_synthetic_fixtures,
    default_agents_dir,
    format_agents_catalog,
    load_agents,
)

REPO_ROOT = Path(__file__).resolve().parent.parent


class FleetAndCatalogTests(unittest.TestCase):
    def test_wave1_catalog_loads_15_agents_across_4_packs_without_ma(self) -> None:
        specs = load_agents(default_agents_dir())
        self.assertEqual(len(specs), 15)
        packs = {s.pack for s in specs}
        self.assertEqual(
            packs,
            {
                "revenue-and-deals",
                "growth-and-fame",
                "founder-performance",
                "operations-and-leverage",
            },
        )
        names = {s.name for s in specs}
        for required in (
            "backlink-aio-outreach",
            "bizdev-pulse",
            "paid-ads-optimizer",
            "daily-content-driver",
            "seo-aeo-agent",
            "content-admin",
            "speaking-podcast-scout",
            "executive-coach",
            "accountability-coach",
            "wellness-agent",
            "team-spark-coach",
            "overnight-asset-factory",
            "task-governor",
            "agency-vendor-admin",
            "morning-pulse-brief",
        ):
            self.assertIn(required, names)

    def test_catalog_formatting_and_pack_filter(self) -> None:
        specs = load_agents(default_agents_dir())
        full = format_agents_catalog(specs)
        self.assertIn("15 open-source SKILL.md specs", full)
        rev_only = format_agents_catalog(specs, pack_filter="revenue-and-deals")
        self.assertIn("3 open-source SKILL.md specs", rev_only)
        self.assertIn("bizdev-pulse", rev_only)
        self.assertNotIn("wellness-agent", rev_only)

    def test_non_demo_fleet_does_not_fake_live_execution(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = main(["fleet"])
        self.assertEqual(rc, 0)
        out = buf.getvalue()
        self.assertIn("LOCAL WORKSPACE STATUS (NON-DEMO)", out)
        self.assertIn("No live LLM execution loop or scheduler is wired in v0.3.0", out)
        self.assertNotIn("SYNTHETIC SIMULATION", out)

    def test_demo_fleet_executes_real_python_engine_checks_and_filters_packs(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = main(["fleet", "--demo"])
        self.assertEqual(rc, 0)
        out = buf.getvalue()
        self.assertIn("SYNTHETIC SIMULATION (OFFLINE FIXTURES - NOT A LIVE RUN)", out)
        self.assertIn("REAL PYTHON ENGINE CHECKS EXECUTED IN THIS SIMULATION", out)
        self.assertIn("BLOCKED by real ContextSweep", out)
        self.assertIn("STAGED via real ApprovalGate", out)
        self.assertIn("PASS (blocked spillover)", out)

        buf2 = io.StringIO()
        with redirect_stdout(buf2):
            rc2 = main(["fleet", "--demo", "--mission", "find-revenue"])
        self.assertEqual(rc2, 0)
        out2 = buf2.getvalue()
        self.assertIn("across 1 pack(s)", out2)
        self.assertIn("Mission filter: find-revenue", out2)

    def test_synthetic_fixtures_all_reference_real_catalog_entries(self) -> None:
        catalog_names = {s.name for s in load_agents(default_agents_dir())}
        for item in build_synthetic_fixtures():
            self.assertIn(item.agent, catalog_names)
            self.assertTrue(item.title.startswith("[SYNTHETIC]"))

    def test_cli_resolve_with_include_agents(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = main(
                [
                    "resolve",
                    "channel partner outreach",
                    "--skills-dir",
                    str(REPO_ROOT / "skills"),
                    "--include-agents",
                ]
            )
        self.assertEqual(rc, 0)
        self.assertIn("bizdev-pulse", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
