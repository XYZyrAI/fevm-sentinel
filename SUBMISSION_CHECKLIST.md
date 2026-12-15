# Submission Checklist — Filecoin ProPGF R&D RFP #1

**Target:** `https://www.filpgf.io/rnd/` (RFP #1: *Complementary Security Testing of Filecoin EVM Deployments*)

> **Safety Note:** No external submission or git push has been executed.

1. Verify tests locally (`python -m unittest discover -s tests -v` -> 6/6 pass).
2. Run fuzz campaign (`$env:PYTHONPATH="src"; python -m fevm_sentinel.cli fuzz --seed 2026 --iterations 400` -> `"passed": true`, `0` canonical violations, `4/4` mutations caught).
3. Push `work\filecoin-propgf-rfp1\` to a public GitHub repository (MIT license).
4. Submit application at `https://app.filpgf.io/programs/1505/apply` (linked from `https://www.filpgf.io/rnd/`) attaching the repo link and `PROPOSAL_RFP1.md` ($45,000 / 3 milestones).
