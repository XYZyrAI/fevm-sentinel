"""CLI entrypoint for FEVM Sentinel differential fuzzer."""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict

from fevm_sentinel.fuzzer import run_fuzz_campaign


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="fevm-sentinel")
    sub = parser.add_subparsers(dest="command", required=True)
    fuzz_cmd = sub.add_parser("fuzz", help="Run deterministic stateful FEVM fuzz campaign.")
    fuzz_cmd.add_argument("--seed", type=int, default=2026)
    fuzz_cmd.add_argument("--iterations", type=int, default=300)
    args = parser.parse_args(argv)

    if args.command == "fuzz":
        report = run_fuzz_campaign(seed=args.seed, iterations=args.iterations)
        payload = asdict(report)
        payload["passed"] = report.passed
        print(json.dumps(payload, indent=2))
        return 0 if report.passed else 1
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
