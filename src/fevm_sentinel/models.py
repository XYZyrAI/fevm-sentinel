"""Shared dataclasses for Solstice, Filecoin Pay, USDFC, and FVM boundary invariants."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class InvariantViolation:
    """Single detected invariant or differential mismatch."""

    module: str
    invariant_id: str
    step: int
    message: str


@dataclass
class FuzzCampaignReport:
    """Summary of a deterministic stateful fuzzing and differential mutation run."""

    seed: int
    iterations: int
    transitions_executed: int
    canonical_violations: list[InvariantViolation] = field(default_factory=list)
    mutations_tested: int = 0
    mutations_caught: int = 0

    @property
    def passed(self) -> bool:
        return (
            len(self.canonical_violations) == 0
            and self.mutations_tested > 0
            and self.mutations_caught == self.mutations_tested
        )
