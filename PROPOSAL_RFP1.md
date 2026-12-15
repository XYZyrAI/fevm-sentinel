# Filecoin ProPGF R&D RFP #1 Proposal — FEVM Sentinel

**RFP Target:** Filecoin ProPGF R&D RFP #1 — *Complementary Security Testing of Filecoin EVM Deployments: Solstice, USDFC, and Filecoin Pay* (`https://www.filpgf.io/rnd/`)  
**License:** MIT (100% open-source public good)  
**Requested Grant:** **$45,000 USDC / FIL** across 3 verifiable milestones (12 weeks)

---

## 1. Executive Summary & Problem Statement

Following the **Solstice (FIP-0118)** upgrade (Oct 2026), Filecoin's core economic value flow depends on three tightly coupled FEVM systems:
1. **Solstice Stream Weights Actor (SWA) & Service Rewards Actor (SRA):** Governs the `w1` (consensus), `w2` (service), and `w0` (burn) reward split, FPV-gated 5% quarterly step-ups, and orchestrator payout shares.
2. **Filecoin Pay:** Settles stablecoin/ERC-20 rails (`lockup_fixed`, per-epoch accrual, validator overrides, termination windows, and signed receipt idempotency).
3. **USDFC:** FIL-backed decentralized stablecoin (`110%` MCR, `150%` CCR recovery mode, RedStone oracle staleness bounds, liquidations, and redemptions).

Standard single-contract audits rarely test **cross-protocol invariants and FVM-to-EVM runtime boundaries** (such as `0xff00...<actor_id>` masked addresses vs `f410` delegated aliases, `payment_channel` actor payout reentrancy in Solstice SRA, or 18-decimal `attoFIL` rounding drift). **FEVM Sentinel** provides an open-source, reproducible differential fuzzing and invariant-testing harness targeting all three systems simultaneously.

---

## 2. Implemented Prototype (Included in This Repository)

This repository already ships a working Python 3.12 invariant & differential mutation harness (`src/fevm_sentinel/`):
- **Solstice (`solstice.py`):** Verifies `SOL-01-WEIGHT-SUM`, `SOL-02-SRA-ZERO-BALANCE`, `SOL-03-NO-PAYMENT-CHANNEL-PAYOUT`, and `SOL-04-REWARD-CONSERVATION`.
- **Filecoin Pay (`filecoin_pay.py`):** Verifies `PAY-01-LOCKED-SUM`, `PAY-02-SOLVENCY-CONSERVATION`, `PAY-03-SETTLEMENT-PARITY`, challenge window bounds (`POST_PERIOD + VERIFICATION_WINDOW`), and receipt replay prevention.
- **USDFC (`usdfc.py`):** Verifies `USDFC-01-DEBT-SUPPLY-CONSERVATION`, `USDFC-02-COLLATERAL-CONSERVATION`, `USDFC-03-NO-UNFLAGGED-UNDERCOLLATERALIZED-MINT`, `110%` MCR / `150%` CCR thresholds, and oracle staleness rejection.
- **FVM Boundary (`fvm_boundary.py`):** Verifies `FVM-01-ALIAS-SPLIT-ACCOUNTING` across `0xff00...` and `f410` aliases plus conservative floor/ceil rounding.
- **Differential Fuzzer (`fuzzer.py`):** Executes 400+ stateful transitions with 0 canonical violations and 4/4 planted vulnerability detections.

---

## 3. Milestone Plan & Budget ($45,000)

| Milestone | Scope & Deliverables | Duration | Payout |
|---|---|---|---|
| **M1: On-Chain Contract Harness & Foundry/Echidna Adapters** | Bind `fevm_sentinel` specifications directly to live Calibration/Mainnet-fork Foundry invariant suites for Solstice SWA/SRA, Filecoin Pay rails, and USDFC CDP contracts; add ABI trace replay. | Weeks 1–4 | $15,000 |
| **M2: Cross-Protocol & FVM Actor-EVM Boundary Fuzzing** | 50,000+ stateful cross-protocol sequences testing USDFC -> Filecoin Pay -> Solstice FPV volume triggers, `0xff00...` ID-mask vs `f410` aliasing, and gas/reentrancy edge cases on FEVM. | Weeks 5–8 | $15,000 |
| **M3: Public Security Report, Regression CI & Disclosure** | Publish reproducible PoCs (following responsible disclosure for any live findings), GitHub Actions CI suite for ecosystem teams, and final public report. | Weeks 9–12 | $15,000 |

---

## 4. Key Performance Indicators (KPIs)

- **100% invariant coverage** across documented Solstice SWA/SRA, Filecoin Pay, and USDFC state transitions.
- **Zero false-positive alert rate** in regression CI, paired with **100% detection** on injected mutation benchmarks.
- **Public CI action** usable by any FEVM developer deploying against Filecoin Pay or USDFC.
