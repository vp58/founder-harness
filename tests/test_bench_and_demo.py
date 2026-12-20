import unittest

from founder_harness.cli import main
from founder_harness.demo import run_benchmark


class TestBenchAndDemo(unittest.TestCase):
    def test_all_12_benchmark_traps_caught(self) -> None:
        results = run_benchmark()
        self.assertEqual(len(results), 12)
        self.assertTrue(all(r.caught for r in results), msg=str([r for r in results if not r.caught]))

    def test_cli_demo_and_bench_exit_zero(self) -> None:
        self.assertEqual(main(["demo"]), 0)
        self.assertEqual(main(["bench"]), 0)


if __name__ == "__main__":
    unittest.main()
