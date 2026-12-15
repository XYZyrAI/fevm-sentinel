import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fevm_sentinel.solstice import SolsticeModel


class TestSolsticeInvariants(unittest.TestCase):
    def test_fpv_gated_quarterly_step_and_burn_conservation(self) -> None:
        m = SolsticeModel(quarterly_fpv_target_usd=1_000_000)
        self.assertFalse(m.step_quarter(aggregated_fpv_usd=999_999))
        self.assertEqual(m.service_bps, 500)

        self.assertTrue(m.step_quarter(aggregated_fpv_usd=1_250_000))
        self.assertEqual(m.service_bps, 1_000)
        self.assertEqual(m.consensus_bps, 9_000)

        # Partial orchestrator share (60%): unallocated 40% routes to burn stream
        m.register_orchestrator(
            orchestrator_id="orch-1",
            payout_actor_id=555,
            payout_actor_type="fevm_contract",
            share_bps=6_000,
        )
        c, s, b = m.distribute_epoch_reward(10_000)
        self.assertEqual((c, s, b), (9_000, 600, 400))
        self.assertEqual(m.check_invariants(1), [])

    def test_forbidden_payment_channel_payout_rejected(self) -> None:
        m = SolsticeModel()
        with self.assertRaises(ValueError):
            m.register_orchestrator(
                orchestrator_id="bad",
                payout_actor_id=777,
                payout_actor_type="payment_channel",
                share_bps=1_000,
            )


if __name__ == "__main__":
    unittest.main()
