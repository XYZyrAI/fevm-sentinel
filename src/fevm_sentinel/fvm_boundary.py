"""FVM actor-to-EVM cross-runtime boundary checks (ID-mask aliasing & attoFIL rounding)."""

from __future__ import annotations

from dataclasses import dataclass

from fevm_sentinel.models import InvariantViolation

ID_MASK_PREFIX = "0xff0000000000000000000000"


def encode_id_masked_evm_address(actor_id: int) -> str:
    """Encode an FVM actor ID (f0<id>) as its 20-byte EVM ID-masked address (0xff00...<id>)."""
    if actor_id < 0 or actor_id >= 2**64:
        raise ValueError("actor_id must fit in uint64")
    return f"{ID_MASK_PREFIX}{actor_id:016x}"


def decode_id_masked_evm_address(evm_address: str) -> int | None:
    """Return numeric actor_id if evm_address is an FVM 0xff00... masked address, else None."""
    normalized = evm_address.strip().lower()
    if len(normalized) != 42 or not normalized.startswith(ID_MASK_PREFIX):
        return None
    return int(normalized[len(ID_MASK_PREFIX) :], 16)


@dataclass
class DualAddressLedger:
    """Demonstrates canonical actor-ID normalization preventing split-balance accounting."""

    balances: dict[int, int]
    evm_to_actor: dict[str, int]

    def resolve_actor_id(self, address: str) -> int:
        masked = decode_id_masked_evm_address(address)
        if masked is not None:
            return masked
        key = address.strip().lower()
        if key not in self.evm_to_actor:
            raise ValueError(f"Unresolved FEVM address without actor ID mapping: {address}")
        return self.evm_to_actor[key]

    def credit(self, address: str, amount: int, *, bypass_canonicalization: bool = False) -> None:
        if amount < 0:
            raise ValueError("credit amount must be non-negative")
        key = int(address, 16) if bypass_canonicalization else self.resolve_actor_id(address)
        self.balances[key] = self.balances.get(key, 0) + amount


def check_rounding_direction(
    *,
    amount: int,
    numerator: int,
    denominator: int,
    favor_protocol_floor: bool = True,
) -> int:
    """Verify integer division rounds conservatively (floor on payout, ceil on debt)."""
    if denominator <= 0:
        raise ValueError("denominator must be > 0")
    product = amount * numerator
    if favor_protocol_floor:
        return product // denominator
    return (product + denominator - 1) // denominator


def verify_dual_alias_conservation(
    *,
    actor_id: int,
    f410_evm_alias: str,
    deposit_via_masked: int,
    deposit_via_f410: int,
    bypass_canonicalization: bool = False,
) -> list[InvariantViolation]:
    """Verify depositing via 0xff00...<id> and f410 alias merges into one actor balance."""
    ledger = DualAddressLedger(
        balances={},
        evm_to_actor={f410_evm_alias.strip().lower(): actor_id},
    )
    masked_addr = encode_id_masked_evm_address(actor_id)
    ledger.credit(masked_addr, deposit_via_masked, bypass_canonicalization=bypass_canonicalization)
    ledger.credit(f410_evm_alias, deposit_via_f410, bypass_canonicalization=bypass_canonicalization)

    expected = deposit_via_masked + deposit_via_f410
    if ledger.balances.get(actor_id) != expected:
        return [
            InvariantViolation(
                module="fvm_boundary",
                invariant_id="FVM-01-ALIAS-SPLIT-ACCOUNTING",
                step=0,
                message=f"Actor {actor_id} split across alias keys: {ledger.balances}",
            )
        ]
    return []
