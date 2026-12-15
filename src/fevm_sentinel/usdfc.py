"""USDFC CDP vault, 110% MCR, 150% TCR recovery mode, oracle staleness, and redemption invariants."""

from __future__ import annotations

from dataclasses import dataclass, field

from fevm_sentinel.models import InvariantViolation

MCR_BPS = 11_000  # 110% Minimum Collateral Ratio
CCR_BPS = 15_000  # 150% Critical Collateral Ratio (Recovery Mode)
MAX_ORACLE_STALENESS_SEC = 3600
REDEMPTION_FEE_BPS = 50  # 0.50% floor
PRICE_SCALE = 10**8  # 8-decimal USD price


@dataclass
class Vault:
    owner: str
    collateral_attofil: int
    debt_usdfc: int  # 18-decimal
    last_mint_icr_bps: int = 10**9


@dataclass
class UsdfcModel:
    """Canonical Liquity-style FIL-backed USDFC CDP state machine."""

    now_ts: int = 1_700_000_000
    fil_price_usd_e8: int = 500_000_000  # $5.00
    price_updated_ts: int = 1_700_000_000
    vaults: dict[str, Vault] = field(default_factory=dict)
    total_debt_usdfc: int = 0
    total_collateral_attofil: int = 0
    fee_revenue_attofil: int = 0

    def update_oracle(self, price_e8: int, updated_ts: int) -> None:
        if price_e8 <= 0:
            raise ValueError("Oracle price must be > 0")
        self.fil_price_usd_e8 = price_e8
        self.price_updated_ts = updated_ts

    def _require_fresh_oracle(self) -> None:
        if self.fil_price_usd_e8 <= 0:
            raise ValueError("Oracle price invalid")
        if self.now_ts - self.price_updated_ts > MAX_ORACLE_STALENESS_SEC:
            raise ValueError("Oracle price is stale")

    def collateral_ratio_bps(self, collateral_attofil: int, debt_usdfc: int) -> int:
        if debt_usdfc == 0:
            return 10**9
        collateral_usd_scaled = (collateral_attofil * self.fil_price_usd_e8) // PRICE_SCALE
        return (collateral_usd_scaled * 10_000) // debt_usdfc

    def open_or_adjust_vault(
        self,
        *,
        owner: str,
        collateral_attofil: int,
        debt_usdfc: int,
        allow_stale_oracle: bool = False,
        allow_undercollateralized: bool = False,
    ) -> None:
        if not allow_stale_oracle:
            self._require_fresh_oracle()
        if collateral_attofil < 0 or debt_usdfc < 0:
            raise ValueError("Negative collateral or debt forbidden")
        icr = self.collateral_ratio_bps(collateral_attofil, debt_usdfc)
        if not allow_undercollateralized and debt_usdfc > 0:
            if icr < MCR_BPS:
                raise ValueError(f"ICR {icr} bps below 110% MCR ({MCR_BPS} bps)")

        prev = self.vaults.get(owner)
        if prev is not None:
            self.total_collateral_attofil -= prev.collateral_attofil
            self.total_debt_usdfc -= prev.debt_usdfc

        self.vaults[owner] = Vault(
            owner=owner,
            collateral_attofil=collateral_attofil,
            debt_usdfc=debt_usdfc,
            last_mint_icr_bps=icr,
        )
        self.total_collateral_attofil += collateral_attofil
        self.total_debt_usdfc += debt_usdfc

    def liquidate_vault(self, owner: str) -> tuple[int, int]:
        self._require_fresh_oracle()
        vault = self.vaults[owner]
        if vault.debt_usdfc == 0:
            raise ValueError("Cannot liquidate zero-debt vault")
        icr = self.collateral_ratio_bps(vault.collateral_attofil, vault.debt_usdfc)
        tcr = self.collateral_ratio_bps(self.total_collateral_attofil, self.total_debt_usdfc)
        threshold = CCR_BPS if tcr < CCR_BPS else MCR_BPS
        if icr >= threshold:
            raise ValueError("Vault is healthy above liquidation threshold")

        seized_collateral = vault.collateral_attofil
        cleared_debt = vault.debt_usdfc
        self.total_collateral_attofil -= seized_collateral
        self.total_debt_usdfc -= cleared_debt
        del self.vaults[owner]
        return seized_collateral, cleared_debt

    def redeem_usdfc(self, owner: str, usdfc_amount: int) -> tuple[int, int]:
        self._require_fresh_oracle()
        vault = self.vaults[owner]
        if usdfc_amount <= 0 or usdfc_amount > vault.debt_usdfc:
            raise ValueError("Invalid redemption amount")
        gross_fil = (usdfc_amount * PRICE_SCALE) // self.fil_price_usd_e8
        if gross_fil > vault.collateral_attofil:
            raise ValueError("Vault collateral insufficient for redemption")
        fee_fil = (gross_fil * REDEMPTION_FEE_BPS) // 10_000
        net_fil = gross_fil - fee_fil

        vault.debt_usdfc -= usdfc_amount
        vault.collateral_attofil -= gross_fil
        self.total_debt_usdfc -= usdfc_amount
        self.total_collateral_attofil -= gross_fil
        self.fee_revenue_attofil += fee_fil
        return net_fil, fee_fil

    def check_invariants(self, step: int) -> list[InvariantViolation]:
        violations: list[InvariantViolation] = []
        sum_debt = sum(v.debt_usdfc for v in self.vaults.values())
        sum_coll = sum(v.collateral_attofil for v in self.vaults.values())
        if sum_debt != self.total_debt_usdfc:
            violations.append(
                InvariantViolation(
                    module="usdfc",
                    invariant_id="USDFC-01-DEBT-SUPPLY-CONSERVATION",
                    step=step,
                    message=f"sum(vault.debt)={sum_debt} != total_debt={self.total_debt_usdfc}",
                )
            )
        if sum_coll != self.total_collateral_attofil:
            violations.append(
                InvariantViolation(
                    module="usdfc",
                    invariant_id="USDFC-02-COLLATERAL-CONSERVATION",
                    step=step,
                    message=f"sum(vault.collateral)={sum_coll} != total_collateral={self.total_collateral_attofil}",
                )
            )
        if self.now_ts - self.price_updated_ts <= MAX_ORACLE_STALENESS_SEC:
            for v in self.vaults.values():
                if v.debt_usdfc > 0 and v.last_mint_icr_bps < MCR_BPS:
                    violations.append(
                        InvariantViolation(
                            module="usdfc",
                            invariant_id="USDFC-03-NO-UNFLAGGED-UNDERCOLLATERALIZED-MINT",
                            step=step,
                            message=f"Vault {v.owner} minted at {v.last_mint_icr_bps} bps < 110% MCR",
                        )
                    )
        return violations
