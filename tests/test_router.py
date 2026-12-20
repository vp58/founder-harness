import unittest

from founder_harness.router import (
    CLIRunner,
    ConsumptionBlockedError,
    LocalCLIRouter,
    assert_no_metered_spillover,
)


class TestRouter(unittest.TestCase):
    def test_failover_and_consumption_guard(self) -> None:
        router = LocalCLIRouter(
            runners=[
                CLIRunner(name="claude-local", command="claude", allowance_pct_used=10.0),
                CLIRunner(name="codex-local", command="codex", allowance_pct_used=20.0),
                CLIRunner(name="metered-fallback", command="api", metered=True),
            ]
        )
        self.assertEqual(router.pick().name, "claude-local")
        router.record_rate_limit("claude-local", minutes=60)
        self.assertEqual(router.pick().name, "codex-local")
        router.record_rate_limit("codex-local", minutes=60)
        with self.assertRaises(ConsumptionBlockedError):
            router.pick()

    def test_strips_metered_api_keys(self) -> None:
        cleaned = assert_no_metered_spillover(
            {"PATH": "/usr/bin", "OPENAI_API_KEY": "test", "ANTHROPIC_API_KEY": "test"},
            CLIRunner(name="claude-local", command="claude"),
        )
        self.assertNotIn("OPENAI_API_KEY", cleaned)
        self.assertNotIn("ANTHROPIC_API_KEY", cleaned)
        self.assertEqual(cleaned["PATH"], "/usr/bin")

        with self.assertRaises(ConsumptionBlockedError):
            assert_no_metered_spillover({}, CLIRunner(name="api", command="api", metered=True))


if __name__ == "__main__":
    unittest.main()
