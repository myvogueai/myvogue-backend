"""CLI: python -m engine_lab.usersim"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="python -m engine_lab.usersim",
        description=(
            "Evidence-driven virtual-user simulator (60+ days). "
            "Satisfaction/trust/frustration/churn are derived only from observable events."
        ),
    )
    p.add_argument("--users", type=int, default=25, help="Virtual users (default 25)")
    p.add_argument("--days", type=int, default=60, help="Simulated days (default 60)")
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--out", default="lab_out/usersim", help="Output directory")
    return p


def main(argv: list[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

    args = build_parser().parse_args(argv)
    if args.users < 1 or args.days < 1:
        print("ERROR: --users and --days must be >= 1", file=sys.stderr)
        return 2

    from engine_lab.usersim.runner import run_usersim

    out = Path(args.out)
    try:
        summary = run_usersim(users=args.users, days=args.days, seed=args.seed, out_dir=out)
    except Exception as exc:
        print(f"ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise

    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"\n[usersim] Aggregate report: {summary['paths']['aggregateReportMd']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
