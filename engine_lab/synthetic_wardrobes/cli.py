"""CLI for Synthetic Wardrobes benchmark."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="python -m engine_lab.synthetic_wardrobes",
        description="Synthetic Wardrobes benchmark (outfit / refresh / QuickPair / 30-day)",
    )
    p.add_argument(
        "--out",
        default="lab_out/synthetic_wardrobes",
        help="Output directory (default: lab_out/synthetic_wardrobes)",
    )
    p.add_argument(
        "--wardrobe",
        nargs="+",
        default=None,
        help="Wardrobe ids (default: all). Ex: male_casual_50 female_casual_50",
    )
    p.add_argument("--days", type=int, default=30, help="Day-simulation length (default: 30)")
    p.add_argument("--outfit-seeds", type=int, default=20)
    p.add_argument("--refresh-per-seed", type=int, default=2)
    p.add_argument("--quickpair-runs", type=int, default=15)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument(
        "--write-fixtures-only",
        action="store_true",
        help="Only export JSON fixtures under fixtures/inventories/synthetic/",
    )
    p.add_argument("--list", action="store_true", help="List available wardrobes")
    return p


def main(argv: list[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

    args = build_parser().parse_args(argv)

    from engine_lab.synthetic_wardrobes.catalogs import WARDROBES
    from engine_lab.synthetic_wardrobes.export import write_all_fixtures
    from engine_lab.synthetic_wardrobes.runner import run_synthetic_wardrobes_benchmark

    if args.list:
        for wid, meta in WARDROBES.items():
            print(f"{wid}\t{meta['name']}\titems={len(meta['items'])}")
        return 0

    if args.write_fixtures_only:
        paths = write_all_fixtures()
        for p in paths:
            print(p)
        return 0

    try:
        summary = run_synthetic_wardrobes_benchmark(
            out_dir=args.out,
            wardrobe_ids_filter=list(args.wardrobe) if args.wardrobe else None,
            days=args.days,
            outfit_seeds=args.outfit_seeds,
            refresh_per_seed=args.refresh_per_seed,
            quickpair_runs=args.quickpair_runs,
            seed=args.seed,
        )
    except Exception as exc:
        print(f"ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1

    print(json.dumps(
        {
            "ok": summary.get("ok"),
            "outDir": summary.get("outDir"),
            "wardrobes": summary.get("wardrobes"),
            "reports": [
                {
                    "wardrobeId": r.get("wardrobeId"),
                    "coveragePct": (r.get("metrics") or {}).get(
                        "coveragePct", (r.get("metrics") or {}).get("wardrobeCoveragePct")
                    ),
                    "varietyScore": (r.get("metrics") or {}).get("varietyScore"),
                    "varietyIndex": (r.get("metrics") or {}).get("varietyIndex"),
                    "giniIndex": (r.get("metrics") or {}).get("giniIndex"),
                    "entropy": (r.get("metrics") or {}).get("entropy"),
                    "reportMd": r.get("reportMd"),
                    "reportHtml": r.get("reportHtml"),
                }
                for r in (summary.get("results") or [])
            ],
        },
        ensure_ascii=False,
        indent=2,
    ))
    agg = Path(args.out) / "aggregate_report.md"
    agg_html = Path(args.out) / "index.html"
    print(f"\n[synthetic_wardrobes] Aggregate MD:   {agg}")
    print(f"[synthetic_wardrobes] Aggregate HTML: {agg_html}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
