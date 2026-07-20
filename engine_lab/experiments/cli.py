"""CLI: python -m engine_lab.experiments"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from engine_lab.experiments.battery import EXPERIMENT_IDS, run_experiment_battery
from engine_lab.experiments.patches import EXPERIMENT_META


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="python -m engine_lab.experiments",
        description=(
            "A/B bench: one-factor monkeypatches × usersim. "
            "Does not permanently modify the MyVogue engine."
        ),
    )
    p.add_argument("--users", type=int, default=30)
    p.add_argument("--days", type=int, default=90)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--out", default="lab_out/experiments_30x90")
    p.add_argument(
        "--only",
        nargs="+",
        choices=list(EXPERIMENT_META.keys()),
        help="Subset of experiments (default: all single-factor + combo)",
    )
    p.add_argument("--list", action="store_true", help="List experiments and exit")
    return p


def main(argv: list[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

    args = build_parser().parse_args(argv)
    if args.list:
        for eid, meta in EXPERIMENT_META.items():
            print(f"{eid}: [{meta['factor']}] {meta['change']}")
        return 0

    matrix = run_experiment_battery(
        users=args.users,
        days=args.days,
        seed=args.seed,
        out_dir=args.out,
        experiments=tuple(args.only) if args.only else None,
    )
    print(json.dumps({"ok": True, "outDir": str(Path(args.out).resolve()), **{k: matrix[k] for k in ("users", "days", "seed", "elapsedSec", "deltasVsBaseline")}}, ensure_ascii=False, indent=2))
    print(f"\n[experiments] Comparison: {Path(args.out) / 'comparison.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
