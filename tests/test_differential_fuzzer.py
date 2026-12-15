import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fevm_sentinel.fuzzer import run_fuzz_campaign


class TestDifferentialFuzzer(unittest.TestCase):
    def test_fuzz_campaign_passes_and_catches_all_planted_mutations(self) -> None:
        report = run_fuzz_campaign(seed=2026, iterations=400)
        self.assertEqual(report.transitions_executed, 400)
        self.assertEqual(report.canonical_violations, [])
        self.assertEqual(report.mutations_tested, 4)
        self.assertEqual(report.mutations_caught, 4)
        self.assertTrue(report.passed)


if __name__ == "__main__":
    unittest.main()
