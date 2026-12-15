"""FIP-0118 Solstice Stream Weights Actor (SWA) & Service Rewards Actor (SRA) invariants."""

from __future__ import annotations

from dataclasses import dataclass, field

from fevm_sentinel.models import InvariantViolation

TOTAL_BPS = 10_000
MAX_SERVICE_STEP_BPS = 500  # 5 percentage-point quarterly step-up
MAX_SERVICE_WEIGHT_BPS = 5_000  # Bounded governance ceiling

ACTOR_TYPES_FORBIDDEN_PAYOUT = frozenset({"payment_channel", "multisig_unverified", "null"})


@dataclass
class OrchestratorEntry:
    orchestrator_id: str
    payout_actor_id: int
    payout_actor_type: str
    share_bps: int


@dataclass
class SolsticeModel:
    """Canonical state machine for FIP-0118 SWA & SRA governance/reward distribution."""

    consensus_bps: int = 9_500  # w1
    service_bps: int = 500      # w2 (starts at 5%)
    burn_bps: int = 0           # w0
    quarterly_fpv_target_usd: int = 1_000_000
    sra_native_balance_attofil: int = 0
    orchestrators: dict[str, OrchestratorEntry] = field(default_factory=dict)
    total_minted_attofil: int = 0
    total_consensus_paid_attofil: int = 0
    total_service_paid_attofil: int = 0
    total_burned_attofil: int = 0

    def step_quarter(
        self,
        *,
        aggregated_fpv_usd: int,
        allow_unguarded_step: bool = False,
    ) -> bool:
        """Advance one quarter; service weight w2 steps up by 5% only if FPV target cleared."""
        if not allow_unguarded_step and aggregated_fpv_usd < self.quarterly_fpv_target_usd:
            return False
        if self.service_bps + MAX_SERVICE_STEP_BPS > MAX_SERVICE_WEIGHT_BPS:
            return False
        if self.consensus_bps < MAX_SERVICE_STEP_BPS:
            return False
        self.service_bps += MAX_SERVICE_STEP_BPS
        self.consensus_bps -= MAX_SERVICE_STEP_BPS
        return True

    def register_orchestrator(
        self,
        *,
        orchestrator_id: str,
        payout_actor_id: int,
        payout_actor_type: str,
        share_bps: int,
        allow_forbidden_actor: bool = False,
    ) -> None:
        if payout_actor_id <= 0:
            raise ValueError("payout_actor_id must be a resolved positive actor ID")
        if not allow_forbidden_actor and payout_actor_type in ACTOR_TYPES_FORBIDDEN_PAYOUT:
            raise ValueError(
                f"Forbidden payout actor type '{payout_actor_type}' for SRA (prevents reentrancy/lock)"
            )
        if share_bps < 0 or share_bps > TOTAL_BPS:
            raise ValueError("share_bps out of range")
        prospective_total = (
            sum(
                o.share_bps
                for oid, o in self.orchestrators.items()
                if oid != orchestrator_id
            )
            + share_bps
        )
        if prospective_total > TOTAL_BPS:
            raise ValueError("Total orchestrator shares exceed 100% (10_000 bps)")
        self.orchestrators[orchestrator_id] = OrchestratorEntry(
            orchestrator_id=orchestrator_id,
            payout_actor_id=payout_actor_id,
            payout_actor_type=payout_actor_type,
            share_bps=share_bps,
        )

    def rebalance_shares(self, shares: dict[str, int]) -> None:
        """Atomically update multiple orchestrator weights while enforcing total <= 100%."""
        for oid, bps in shares.items():
            if oid not in self.orchestrators:
                raise KeyError(f"Unknown orchestrator: {oid}")
            if bps < 0 or bps > TOTAL_BPS:
                raise ValueError("share_bps out of range")
        prospective_total = sum(
            shares.get(oid, o.share_bps) for oid, o in self.orchestrators.items()
        )
        if prospective_total > TOTAL_BPS:
            raise ValueError("Total orchestrator shares exceed 100% (10_000 bps)")
        for oid, bps in shares.items():
            self.orchestrators[oid].share_bps = bps

    def distribute_epoch_reward(self, block_reward_attofil: int) -> tuple[int, int, int]:
        """Split epoch reward across consensus (w1), service (w2), and burn (w0)."""
        if block_reward_attofil < 0:
            raise ValueError("block_reward_attofil must be non-negative")

        consensus_amt = (block_reward_attofil * self.consensus_bps) // TOTAL_BPS
        service_gross = (block_reward_attofil * self.service_bps) // TOTAL_BPS

        # Unallocated service shares route to burn stream w0; SRA holds zero balance.
        allocated_share_bps = sum(o.share_bps for o in self.orchestrators.values())
        service_paid = (service_gross * allocated_share_bps) // TOTAL_BPS
        burned = block_reward_attofil - consensus_amt - service_paid

        self.total_minted_attofil += block_reward_attofil
        self.total_consensus_paid_attofil += consensus_amt
        self.total_service_paid_attofil += service_paid
        self.total_burned_attofil += burned
        return consensus_amt, service_paid, burned

    def check_invariants(self, step: int) -> list[InvariantViolation]:
        violations: list[InvariantViolation] = []
        if self.consensus_bps + self.service_bps + self.burn_bps != TOTAL_BPS:
            violations.append(
                InvariantViolation(
                    module="solstice",
                    invariant_id="SOL-01-WEIGHT-SUM",
                    step=step,
                    message=f"Weights do not sum to 10000 bps: {self.consensus_bps}+{self.service_bps}+{self.burn_bps}",
                )
            )
        if self.sra_native_balance_attofil != 0:
            violations.append(
                InvariantViolation(
                    module="solstice",
                    invariant_id="SOL-02-SRA-ZERO-BALANCE",
                    step=step,
                    message=f"SRA must hold 0 native balance; got {self.sra_native_balance_attofil}",
                )
            )
        for orch in self.orchestrators.values():
            if orch.payout_actor_type in ACTOR_TYPES_FORBIDDEN_PAYOUT:
                violations.append(
                    InvariantViolation(
                        module="solstice",
                        invariant_id="SOL-03-NO-PAYMENT-CHANNEL-PAYOUT",
                        step=step,
                        message=f"Orchestrator {orch.orchestrator_id} uses forbidden payout type {orch.payout_actor_type}",
                    )
                )
        accounted = (
            self.total_consensus_paid_attofil
            + self.total_service_paid_attofil
            + self.total_burned_attofil
        )
        if accounted != self.total_minted_attofil:
            violations.append(
                InvariantViolation(
                    module="solstice",
                    invariant_id="SOL-04-REWARD-CONSERVATION",
                    step=step,
                    message=f"Reward conservation mismatch: accounted={accounted} != minted={self.total_minted_attofil}",
                )
            )
        return violations
