import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fevm_sentinel.filecoin_pay import FilecoinPayModel


class TestFilecoinPayInvariants(unittest.TestCase):
    def test_rail_lockup_validator_override_and_receipt_replay_guard(self) -> None:
        pay = FilecoinPayModel(current_epoch=100)
        pay.deposit("alice", 1_000)
        rid = pay.create_rail(payer="alice", payee="sp-1", rate_per_epoch=10, lockup_fixed=400)

        with self.assertRaises(ValueError):
            pay.create_rail(payer="alice", payee="sp-1", rate_per_epoch=10, lockup_fixed=601)

        pay.current_epoch = 120  # max_due = 200
        with self.assertRaises(ValueError):
            pay.settle_rail(rail_id=rid, to_epoch=120, validator_override_amount=201, receipt_id="r-1")

        paid = pay.settle_rail(rail_id=rid, to_epoch=120, validator_override_amount=180, receipt_id="r-1")
        self.assertEqual(paid, 180)

        # Replay of same receipt_id must fail
        with self.assertRaises(ValueError):
            pay.settle_rail(rail_id=rid, to_epoch=120, receipt_id="r-1")

        # Challenge window enforcement after termination
        pay.terminate_rail(rid)
        pay.current_epoch = 160
        with self.assertRaises(ValueError):
            pay.settle_rail(rail_id=rid, to_epoch=155, receipt_id="r-2")

        self.assertEqual(pay.check_invariants(1), [])


if __name__ == "__main__":
    unittest.main()
