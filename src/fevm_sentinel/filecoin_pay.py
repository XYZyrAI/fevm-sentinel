"""Filecoin Pay rail lockup, validator settlement, challenge window, and receipt replay invariants."""

from __future__ import annotations

from dataclasses import dataclass, field

from fevm_sentinel.models import InvariantViolation


@dataclass
class PayAccount:
    owner: str
    deposited: int = 0
    withdrawn: int = 0
    locked_across_rails: int = 0


@dataclass
class PaymentRail:
    rail_id: int
    payer: str
    payee: str
    rate_per_epoch: int
    lockup_fixed: int
    settled_up_to_epoch: int
    terminated_at_epoch: int | None = None
    post_period: int = 10
    verification_window: int = 20
    settled_total: int = 0


@dataclass
class FilecoinPayModel:
    """Canonical settlement & solvency model for Filecoin Pay rails."""

    current_epoch: int = 100
    accounts: dict[str, PayAccount] = field(default_factory=dict)
    payee_balances: dict[str, int] = field(default_factory=dict)
    rails: dict[int, PaymentRail] = field(default_factory=dict)
    used_receipt_ids: set[str] = field(default_factory=set)
    next_rail_id: int = 1

    def deposit(self, owner: str, amount: int) -> None:
        if amount <= 0:
            raise ValueError("deposit amount must be positive")
        acc = self.accounts.setdefault(owner, PayAccount(owner=owner))
        acc.deposited += amount

    def create_rail(
        self,
        *,
        payer: str,
        payee: str,
        rate_per_epoch: int,
        lockup_fixed: int,
        allow_underfunded: bool = False,
    ) -> int:
        if rate_per_epoch < 0 or lockup_fixed < 0:
            raise ValueError("rate and lockup must be non-negative")
        acc = self.accounts.setdefault(payer, PayAccount(owner=payer))
        available = acc.deposited - acc.withdrawn - acc.locked_across_rails
        if not allow_underfunded and lockup_fixed > available:
            raise ValueError("Insufficient available balance for rail lockup")
        rid = self.next_rail_id
        self.next_rail_id += 1
        acc.locked_across_rails += lockup_fixed
        self.rails[rid] = PaymentRail(
            rail_id=rid,
            payer=payer,
            payee=payee,
            rate_per_epoch=rate_per_epoch,
            lockup_fixed=lockup_fixed,
            settled_up_to_epoch=self.current_epoch,
        )
        return rid

    def settle_rail(
        self,
        *,
        rail_id: int,
        to_epoch: int,
        validator_override_amount: int | None = None,
        receipt_id: str | None = None,
        allow_receipt_replay: bool = False,
    ) -> int:
        rail = self.rails[rail_id]
        if to_epoch < rail.settled_up_to_epoch or to_epoch > self.current_epoch:
            raise ValueError("Invalid settlement epoch window")
        if rail.terminated_at_epoch is not None:
            final_deadline = rail.terminated_at_epoch + rail.post_period + rail.verification_window
            if to_epoch > final_deadline:
                raise ValueError("Cannot settle beyond termination verification deadline")
        if receipt_id is not None and not allow_receipt_replay and receipt_id in self.used_receipt_ids:
            raise ValueError(f"Duplicate receipt replay rejected: {receipt_id}")

        max_due = (to_epoch - rail.settled_up_to_epoch) * rail.rate_per_epoch
        payout = max_due if validator_override_amount is None else validator_override_amount
        if payout < 0 or payout > max_due:
            raise ValueError("Validator settlement override exceeds accrued rate debt")

        if receipt_id is not None:
            self.used_receipt_ids.add(receipt_id)

        acc = self.accounts[rail.payer]
        if payout > rail.lockup_fixed:
            payout = rail.lockup_fixed  # Bounded by locked rail solvency
        rail.lockup_fixed -= payout
        acc.locked_across_rails -= payout
        acc.withdrawn += payout
        rail.settled_total += payout
        rail.settled_up_to_epoch = to_epoch
        self.payee_balances[rail.payee] = self.payee_balances.get(rail.payee, 0) + payout
        return payout

    def terminate_rail(self, rail_id: int) -> None:
        rail = self.rails[rail_id]
        if rail.terminated_at_epoch is not None:
            raise ValueError("Rail already terminated")
        rail.terminated_at_epoch = self.current_epoch

    def withdraw_payer_free_balance(self, owner: str, amount: int) -> None:
        acc = self.accounts[owner]
        free = acc.deposited - acc.withdrawn - acc.locked_across_rails
        if amount <= 0 or amount > free:
            raise ValueError("Withdrawal exceeds unlocked free balance")
        acc.withdrawn += amount

    def check_invariants(self, step: int) -> list[InvariantViolation]:
        violations: list[InvariantViolation] = []
        for owner, acc in self.accounts.items():
            expected_locked = sum(
                r.lockup_fixed for r in self.rails.values() if r.payer == owner
            )
            if acc.locked_across_rails != expected_locked:
                violations.append(
                    InvariantViolation(
                        module="filecoin_pay",
                        invariant_id="PAY-01-LOCKED-SUM",
                        step=step,
                        message=f"Account {owner} locked={acc.locked_across_rails} != rail sum {expected_locked}",
                    )
                )
            if acc.withdrawn + acc.locked_across_rails > acc.deposited:
                violations.append(
                    InvariantViolation(
                        module="filecoin_pay",
                        invariant_id="PAY-02-SOLVENCY-CONSERVATION",
                        step=step,
                        message=f"Account {owner} over-allocated: withdrawn({acc.withdrawn})+locked({acc.locked_across_rails}) > deposited({acc.deposited})",
                    )
                )

        total_settled_rails = sum(r.settled_total for r in self.rails.values())
        total_payee_bal = sum(self.payee_balances.values())
        if total_settled_rails != total_payee_bal:
            violations.append(
                InvariantViolation(
                    module="filecoin_pay",
                    invariant_id="PAY-03-SETTLEMENT-PARITY",
                    step=step,
                    message=f"Settled rail total {total_settled_rails} != payee balances {total_payee_bal}",
                )
            )
        return violations
