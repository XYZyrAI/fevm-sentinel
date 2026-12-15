# FEVM Sentinel — Filecoin ProPGF R&D RFP #1

**Complementary Security Testing Harness for Solstice (FIP-0118), USDFC, and Filecoin Pay.**

## Quick Start (Python 3.11+, Zero External Dependencies)

```powershell
# Run full unit & differential fuzz test suite
python -m unittest discover -s tests -v

# Run standalone deterministic fuzz campaign (400 stateful transitions + 4 mutation checks)
$env:PYTHONPATH = "src"
python -m fevm_sentinel.cli fuzz --seed 2026 --iterations 400
```

## Module Overview

- [`src/fevm_sentinel/solstice.py`](src/fevm_sentinel/solstice.py) — FIP-0118 Stream Weights Actor (SWA) & Service Rewards Actor (SRA) invariants
- [`src/fevm_sentinel/filecoin_pay.py`](src/fevm_sentinel/filecoin_pay.py) — Filecoin Pay rail lockup, validator overrides, challenge windows, and receipt replay invariants
- [`src/fevm_sentinel/usdfc.py`](src/fevm_sentinel/usdfc.py) — USDFC `110%` MCR, `150%` CCR recovery mode, oracle staleness, liquidation, and redemption invariants
- [`src/fevm_sentinel/fvm_boundary.py`](src/fevm_sentinel/fvm_boundary.py) — FVM `0xff00...<id>` vs `f410` alias normalization and conservative `attoFIL` rounding
- [`src/fevm_sentinel/fuzzer.py`](src/fevm_sentinel/fuzzer.py) — Stateful deterministic fuzzer + differential mutation suite
- [`PROPOSAL_RFP1.md`](PROPOSAL_RFP1.md) — Complete milestone-backed Filecoin ProPGF R&D RFP #1 grant proposal ($45,000)
- [`SUBMISSION_CHECKLIST.md`](SUBMISSION_CHECKLIST.md) — Pre-submission verification checklist
