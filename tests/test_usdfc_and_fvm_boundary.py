import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fevm_sentinel.fvm_boundary import (
    check_rounding_direction,
    decode_id_masked_evm_address,
    encode_id_masked_evm_address,
    verify_dual_alias_conservation,
)
from fevm_sentinel.usdfc import UsdfcModel


class TestUsdfcAndFvmBoundary(unittest.TestCase):
    def test_usdfc_mcr_recovery_liquidation_and_staleness(self) -> None:
        m = UsdfcModel(now_ts=1_000_000, fil_price_usd_e8=500_000_000, price_updated_ts=1_000_000)
        # 100 FIL = $500 collateral; max debt at 110% MCR is ~$454
        with self.assertRaises(ValueError):
            m.open_or_adjust_vault(owner="bob", collateral_attofil=100 * 10**18, debt_usdfc=460 * 10**18)

        m.open_or_adjust_vault(owner="bob", collateral_attofil=100 * 10**18, debt_usdfc=400 * 10**18)
        self.assertEqual(m.check_invariants(1), [])

        # FIL drops to $4.20 -> collateral=$420, debt=$400 => ICR=105% < 110% -> liquidatable
        m.update_oracle(420_000_000, m.now_ts)
        seized, cleared = m.liquidate_vault("bob")
        self.assertEqual((seized, cleared), (100 * 10**18, 400 * 10**18))
        self.assertEqual(m.check_invariants(2), [])

        # Stale oracle rejected
        m.now_ts += 4_000
        with self.assertRaises(ValueError):
            m.open_or_adjust_vault(owner="carol", collateral_attofil=100 * 10**18, debt_usdfc=100 * 10**18)

    def test_fvm_id_mask_encoding_rounding_and_alias_conservation(self) -> None:
        masked = encode_id_masked_evm_address(123456)
        self.assertEqual(masked, "0xff0000000000000000000000000000000001e240")
        self.assertEqual(decode_id_masked_evm_address(masked), 123456)
        self.assertIsNone(decode_id_masked_evm_address("0x1111111111111111111111111111111111111111"))

        self.assertEqual(check_rounding_direction(amount=10, numerator=1, denominator=3, favor_protocol_floor=True), 3)
        self.assertEqual(check_rounding_direction(amount=10, numerator=1, denominator=3, favor_protocol_floor=False), 4)

        self.assertEqual(
            verify_dual_alias_conservation(
                actor_id=123456,
                f410_evm_alias="0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
                deposit_via_masked=250,
                deposit_via_f410=750,
            ),
            [],
        )


if __name__ == "__main__":
    unittest.main()
