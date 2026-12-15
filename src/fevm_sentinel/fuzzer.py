"""Stateful deterministic fuzzer & differential mutation runner across FEVM modules."""

from __future__ import annotations

import random

from fevm_sentinel.filecoin_pay import FilecoinPayModel
from fevm_sentinel.fvm_boundary import verify_dual_alias_conservation
from fevm_sentinel.models import FuzzCampaignReport, InvariantViolation
from fevm_sentinel.solstice import SolsticeModel
from fevm_sentinel.usdfc import UsdfcModel


def run_fuzz_campaign(*, seed: int = 2026, iterations: int = 300) -> FuzzCampaignReport:
    """Run stateful random transitions + differential mutation checks across all modules."""
    rng = random.Random(seed)
    report = FuzzCampaignReport(seed=seed, iterations=iterations, transitions_executed=0)

    solstice = SolsticeModel()
    solstice.register_orchestrator(
        orchestrator_id="orch-a",
        payout_actor_id=1001,
        payout_actor_type="fevm_contract",
        share_bps=6_000,
    )
    solstice.register_orchestrator(
        orchestrator_id="orch-b",
        payout_actor_id=1002,
        payout_actor_type="account",
        share_bps=4_000,
    )

    pay = FilecoinPayModel()
    payers = ["payer-1", "payer-2"]
    payees = ["payee-1", "payee-2"]
    for p in payers:
        pay.deposit(p, 10_000_000)

    usdfc = UsdfcModel()
    vault_owners = ["vault-1", "vault-2", "vault-3"]

    for step in range(1, iterations + 1):
        # 1. Solstice transition
        action = rng.choice(["epoch", "quarter", "rebalance"])
        if action == "epoch":
            solstice.distribute_epoch_reward(rng.randint(1, 50_000) * 10**12)
        elif action == "quarter":
            fpv = rng.randint(500_000, 2_000_000)
            solstice.step_quarter(aggregated_fpv_usd=fpv)
        else:
            share_a = rng.randint(1_000, 9_000)
            solstice.rebalance_shares({"orch-a": share_a, "orch-b": 10_000 - share_a})

        # 2. Filecoin Pay transition
        pay_op = rng.choice(["deposit", "create_rail", "advance_settle", "withdraw_free"])
        payer = rng.choice(payers)
        if pay_op == "deposit":
            pay.deposit(payer, rng.randint(100, 5_000))
        elif pay_op == "create_rail":
            acc = pay.accounts[payer]
            free = acc.deposited - acc.withdrawn - acc.locked_across_rails
            if free > 50:
                pay.create_rail(
                    payer=payer,
                    payee=rng.choice(payees),
                    rate_per_epoch=rng.randint(1, 10),
                    lockup_fixed=rng.randint(10, min(free, 2_000)),
                )
        elif pay_op == "advance_settle" and pay.rails:
            pay.current_epoch += rng.randint(1, 5)
            rid = rng.choice(list(pay.rails.keys()))
            rail = pay.rails[rid]
            if rail.terminated_at_epoch is None and pay.current_epoch > rail.settled_up_to_epoch:
                pay.settle_rail(
                    rail_id=rid,
                    to_epoch=pay.current_epoch,
                    receipt_id=f"rcpt-{step}-{rid}",
                )
        elif pay_op == "withdraw_free":
            acc = pay.accounts[payer]
            free = acc.deposited - acc.withdrawn - acc.locked_across_rails
            if free > 10:
                pay.withdraw_payer_free_balance(payer, rng.randint(1, min(free, 500)))

        # 3. USDFC transition
        owner = rng.choice(vault_owners)
        usdfc_op = rng.choice(["open_adjust", "redeem", "oracle_bump"])
        if usdfc_op == "open_adjust":
            coll = rng.randint(500, 5_000) * 10**18
            max_safe_debt = (coll * usdfc.fil_price_usd_e8 // 10**8) * 10_000 // 12_000
            debt = rng.randint(1, max(1, max_safe_debt))
            usdfc.open_or_adjust_vault(owner=owner, collateral_attofil=coll, debt_usdfc=debt)
        elif usdfc_op == "redeem" and owner in usdfc.vaults:
            v = usdfc.vaults[owner]
            if v.debt_usdfc > 10**18:
                redeem_amt = min(v.debt_usdfc // 4, 10**18)
                if redeem_amt > 0:
                    try:
                        usdfc.redeem_usdfc(owner, redeem_amt)
                    except ValueError:
                        pass
        elif usdfc_op == "oracle_bump":
            usdfc.now_ts += 10
            usdfc.update_oracle(rng.randint(450_000_000, 600_000_000), usdfc.now_ts)
            # Liquidate any vaults pushed under threshold by price drop
            for v_owner in list(usdfc.vaults.keys()):
                try:
                    usdfc.liquidate_vault(v_owner)
                except ValueError:
                    pass

        # 4. FVM Dual-Alias check
        fvm_violations = verify_dual_alias_conservation(
            actor_id=1001 + step,
            f410_evm_alias=f"0x111111111111111111111111111111111111{step % 9000 + 1000:04x}",
            deposit_via_masked=rng.randint(1, 1000),
            deposit_via_f410=rng.randint(1, 1000),
        )

        step_violations = (
            solstice.check_invariants(step)
            + pay.check_invariants(step)
            + usdfc.check_invariants(step)
            + fvm_violations
        )
        report.canonical_violations.extend(step_violations)
        report.transitions_executed += 1

    # Differential mutation checks: verify harness catches planted vulnerabilities!
    mutations = _run_differential_mutations()
    report.mutations_tested = len(mutations)
    report.mutations_caught = sum(1 for caught in mutations if caught)
    return report


def _run_differential_mutations() -> list[bool]:
    caught: list[bool] = []

    # Mutation 1: Solstice SRA accepts a payment_channel payout actor
    m1 = SolsticeModel()
    m1.register_orchestrator(
        orchestrator_id="bad-orch",
        payout_actor_id=2002,
        payout_actor_type="payment_channel",
        share_bps=500,
        allow_forbidden_actor=True,
    )
    caught.append(any(v.invariant_id == "SOL-03-NO-PAYMENT-CHANNEL-PAYOUT" for v in m1.check_invariants(1)))

    # Mutation 2: Filecoin Pay allows creating underfunded rail lockup > deposited
    m2 = FilecoinPayModel()
    m2.deposit("alice", 100)
    m2.create_rail(payer="alice", payee="bob", rate_per_epoch=10, lockup_fixed=500, allow_underfunded=True)
    caught.append(any(v.invariant_id == "PAY-02-SOLVENCY-CONSERVATION" for v in m2.check_invariants(1)))

    # Mutation 3: USDFC allows minting under 110% MCR
    m3 = UsdfcModel()
    m3.open_or_adjust_vault(
        owner="reckless",
        collateral_attofil=100 * 10**18,  # $500 worth at $5 FIL
        debt_usdfc=490 * 10**18,           # 102% ICR < 110% MCR
        allow_undercollateralized=True,
    )
    caught.append(
        any(v.invariant_id == "USDFC-03-NO-UNFLAGGED-UNDERCOLLATERALIZED-MINT" for v in m3.check_invariants(1))
    )

    # Mutation 4: FVM actor-to-EVM split accounting across 0xff00... and f410 alias
    v4 = verify_dual_alias_conservation(
        actor_id=4242,
        f410_evm_alias="0x2222222222222222222222222222222222224242",
        deposit_via_masked=500,
        deposit_via_f410=500,
        bypass_canonicalization=True,
    )
    caught.append(any(v.invariant_id == "FVM-01-ALIAS-SPLIT-ACCOUNTING" for v in v4))

    return caught
