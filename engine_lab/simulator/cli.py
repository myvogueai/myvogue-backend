"""CLI entry: python -m engine_lab.simulator.cli"""

from __future__ import annotations

import argparse
import glob
import os
import sys
from pathlib import Path


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="MyVogue Engine Lab simulator")
    p.add_argument(
        "--engine",
        choices=("outfit", "quickpair", "both"),
        default="both",
        help="Which engine(s) to run",
    )
    p.add_argument(
        "--fixtures",
        nargs="+",
        default=["fixtures/inventories/*.json"],
        help="Fixture paths or globs",
    )
    p.add_argument(
        "--runs",
        type=int,
        default=1,
        help="Total number of generations to execute (cycles across fixtures × engines)",
    )
    p.add_argument("--seed-base", type=int, default=42)
    p.add_argument("--out", default="lab_out/batch")
    p.add_argument(
        "--formats",
        default="ndjson,csv",
        help="Comma-separated: ndjson,csv,json",
    )
    p.add_argument("--pretty-each", action="store_true")
    p.add_argument("--candidates-top", type=int, default=25)
    p.add_argument("--lang", default="it")
    p.add_argument("--occasion", default="")
    p.add_argument("--selection", choices=("best", "explore"), default="best")
    p.add_argument(
        "--inventory",
        choices=("fixture", "firestore"),
        default="fixture",
        help="Inventory source (firestore requires --user-id)",
    )
    p.add_argument("--user-id", default="")
    p.add_argument("--stagione", default="")
    p.add_argument("--stile", default="")
    p.add_argument("--base-id", default="")
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    formats = [x.strip() for x in args.formats.split(",") if x.strip()]
    engines: list[str]
    if args.engine == "both":
        engines = ["outfit", "quickpair"]
    else:
        engines = [args.engine]

    root = Path(__file__).resolve().parents[2]
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))

    # Allow importing main.scoring without Firebase credentials (fixture path).
    if args.inventory == "fixture":
        os.environ.setdefault("ENGINE_LAB_OFFLINE", "1")

    from engine_lab.exporters import append_ndjson, append_summary_csv, write_run_json
    from engine_lab.inventory.firestore import FirestoreInventoryLoader
    from engine_lab.simulator.runner import run_batch, run_single

    if args.inventory == "firestore":
        if not args.user_id:
            print("ERROR: --user-id required for firestore inventory", file=sys.stderr)
            return 2
        loader = FirestoreInventoryLoader(
            args.user_id,
            stagione=args.stagione or None,
            stile=args.stile or None,
            base_item_id=args.base_id or None,
        )
        bundle = loader.load()
        out_dir = Path(args.out)
        out_dir.mkdir(parents=True, exist_ok=True)
        errors = 0
        for i in range(max(1, args.runs)):
            for engine in engines:
                seed = f"{args.seed_base}-{i}-{engine}"
                record = run_single(
                    bundle,
                    engine=engine,  # type: ignore[arg-type]
                    seed=seed,
                    stile=args.stile or None,
                    stagione=args.stagione or None,
                    lang=args.lang,
                    occasion=args.occasion or None,
                    selection=args.selection,
                    base_id=args.base_id or None,
                    candidates_top=args.candidates_top,
                )
                if not (record.meta or {}).get("ok", True):
                    errors += 1
                if "ndjson" in formats:
                    append_ndjson(record, out_dir / "runs.ndjson")
                if "csv" in formats:
                    append_summary_csv(record, out_dir / "summary.csv")
                if args.pretty_each or "json" in formats:
                    write_run_json(record, out_dir / "runs" / f"{record.run_id}.json")
        print({"runs": args.runs * len(engines), "errors": errors, "outDir": str(out_dir)})
        return 1 if errors and errors == args.runs * len(engines) else 0

    fixture_paths: list[str] = []
    for pattern in args.fixtures:
        matched = glob.glob(pattern)
        if not matched:
            # try relative to repo root
            matched = glob.glob(str(root / pattern))
        fixture_paths.extend(matched)
    fixture_paths = sorted(set(fixture_paths))
    if not fixture_paths:
        print(f"ERROR: no fixtures matched {args.fixtures}", file=sys.stderr)
        return 2

    summary = run_batch(
        fixtures=fixture_paths,
        engines=engines,  # type: ignore[arg-type]
        runs=max(1, args.runs),
        seed_base=args.seed_base,
        out_dir=args.out,
        formats=formats,
        pretty_each=args.pretty_each,
        lang=args.lang,
        occasion=args.occasion or None,
        selection=args.selection,
        candidates_top=args.candidates_top,
    )
    print(summary)
    if summary.get("errors") and summary["errors"] >= summary["runs"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
