"""CLI: python -m engine_lab.daily_outfit"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="python -m engine_lab.daily_outfit",
        description=(
            "Daily Outfit ritual simulator — virtual users with distinct behaviors "
            "(punctual, distracted, notif-off, incomplete wardrobe, plan changers, …). "
            "Reports technical, UX, and retention findings."
        ),
    )
    p.add_argument("--users", type=int, default=24, help="Virtual users (default 24)")
    p.add_argument("--days", type=int, default=21, help="Simulated days (default 21)")
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--out", default="lab_out/daily_outfit", help="Output directory")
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

    from engine_lab.daily_outfit.runner import run_daily_outfit_sim

    out = Path(args.out)
    summary = run_daily_outfit_sim(
        users=args.users, days=args.days, seed=args.seed, out_dir=out
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"\n[daily_outfit] Aggregate report: {summary['paths']['aggregateReportMd']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
