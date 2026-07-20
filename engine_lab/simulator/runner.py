"""Batch / single run orchestration for Engine Lab."""

from __future__ import annotations

import socket
import time
from pathlib import Path
from typing import Any, Literal
from uuid import uuid4

from engine_lab.adapters import build_outfit_run_record, build_quickpair_run_record
from engine_lab.context import trace_session
from engine_lab.engines.outfit_core import run_outfit_core
from engine_lab.engines.quickpair_core import run_quickpair_core
from engine_lab.exporters import append_ndjson, append_summary_csv, write_run_json
from engine_lab.inventory.base import InventoryBundle
from engine_lab.inventory.fixture import load_fixture
from engine_lab.normalize import item_id
from engine_lab.schema import RunRecord

EngineChoice = Literal["outfit", "quickpair", "both"]


def _hostname() -> str | None:
    try:
        return socket.gethostname()
    except Exception:
        return None


def _pick_base(bundle: InventoryBundle, base_id: str | None = None) -> dict | None:
    items = bundle.items
    if base_id:
        for it in items:
            if item_id(it) == base_id:
                return it
    if bundle.base_item_id:
        for it in items:
            if item_id(it) == bundle.base_item_id:
                return it
    # prefer bottom / topBase / scarpe
    for cat in ("bottom", "topBase", "scarpe", "pezzoUnico", "topLayer"):
        for it in items:
            if it.get("categoria") == cat:
                return it
    return items[0] if items else None


def run_single(
    bundle: InventoryBundle,
    *,
    engine: Literal["outfit", "quickpair"],
    seed: str | None = None,
    stile: str | None = None,
    stagione: str | None = None,
    lang: str = "it",
    occasion: str | None = None,
    selection: str = "best",
    base_id: str | None = None,
    max_outfits: int = 3,
    candidates_top: int = 25,
) -> RunRecord:
    run_id = str(uuid4())
    stagione_l = stagione or bundle.stagione or "primavera"
    stile_l = stile or bundle.stile_default or "casual"
    meta_extra = {"hostname": _hostname()}

    with trace_session(run_id=run_id) as sink:
        sink.mark("inventoryLoad")
        inv_meta = bundle.as_inventory_meta()
        sink.measure("inventoryLoad", "inventoryLoad")

        if engine == "outfit":
            request = {
                "stile": stile_l,
                "stagione": stagione_l,
                "lang": lang,
                "seed": seed,
                "maxOutfits": max_outfits,
            }
            core = run_outfit_core(
                bundle.items,
                stile=stile_l,
                stagione=stagione_l,
                seed=seed,
                max_outfits=max_outfits,
                lang=lang,
                mode="top_k",
            )
            if sink.timings_ms:
                for k, v in sink.timings_ms.items():
                    core.timings_ms.setdefault(k, v)
            return build_outfit_run_record(
                core,
                request=request,
                inventory=inv_meta,
                run_id=run_id,
                meta_extra=meta_extra,
            )

        base = _pick_base(bundle, base_id)
        if not base:
            # empty inventory
            from engine_lab.engines.quickpair_core import QuickpairCoreResult

            core = QuickpairCoreResult(ok=False, error="NO_BASE_ITEM")
            return build_quickpair_run_record(
                core,
                request={"stagione": stagione_l, "seed": seed, "selection": selection},
                inventory=inv_meta,
                run_id=run_id,
                meta_extra=meta_extra,
            )

        # QuickPair pool excludes base (same as API)
        others = [it for it in bundle.items if item_id(it) != item_id(base)]
        request = {
            "stagione": stagione_l,
            "lang": lang,
            "seed": seed,
            "occasion": occasion,
            "selection": selection,
            "baseId": item_id(base),
            "baseCategoria": base.get("categoria"),
        }
        core = run_quickpair_core(
            others,
            base,
            stagione=stagione_l,
            seed=seed,
            occasion=occasion,
            selection=selection,
            lang=lang,
            candidates_top=candidates_top,
        )
        if sink.timings_ms:
            for k, v in sink.timings_ms.items():
                core.timings_ms.setdefault(k, v)
        return build_quickpair_run_record(
            core,
            request=request,
            inventory=inv_meta,
            run_id=run_id,
            meta_extra=meta_extra,
        )


def run_batch(
    *,
    fixtures: list[str | Path],
    engines: list[Literal["outfit", "quickpair"]],
    runs: int,
    seed_base: int = 42,
    out_dir: str | Path,
    formats: list[str] | None = None,
    pretty_each: bool = False,
    lang: str = "it",
    occasion: str | None = None,
    selection: str = "best",
    candidates_top: int = 25,
) -> dict[str, Any]:
    formats = formats or ["ndjson", "csv"]
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    ndjson_path = out_dir / "runs.ndjson"
    csv_path = out_dir / "summary.csv"
    pretty_dir = out_dir / "runs"
    # Fresh batch files (avoid appending leftover smoke/previous runs).
    if "ndjson" in formats and ndjson_path.exists():
        ndjson_path.unlink()
    if "csv" in formats and csv_path.exists():
        csv_path.unlink()

    bundles = [load_fixture(p) for p in fixtures]
    if not bundles:
        raise ValueError("no fixtures loaded")
    if not engines:
        raise ValueError("no engines selected")

    # --runs = total RunRecords (cycle fixtures × engines), not matrix iterations.
    combos: list[tuple[Any, Literal["outfit", "quickpair"]]] = [
        (bundle, engine) for bundle in bundles for engine in engines
    ]

    records: list[RunRecord] = []
    errors = 0
    t0 = time.perf_counter()
    total = max(1, int(runs))

    for run_idx in range(total):
        bundle, engine = combos[run_idx % len(combos)]
        seed = f"{seed_base}-{run_idx}"
        base_id = None
        if engine == "quickpair":
            bottoms = [it for it in bundle.items if it.get("categoria") == "bottom"]
            if bottoms:
                base_id = item_id(bottoms[run_idx % len(bottoms)])
            else:
                base_id = bundle.base_item_id

        record = run_single(
            bundle,
            engine=engine,
            seed=seed,
            lang=lang,
            occasion=occasion,
            selection=selection,
            base_id=base_id,
            candidates_top=candidates_top,
        )
        records.append(record)
        if not (record.meta or {}).get("ok", True):
            errors += 1

        if "ndjson" in formats:
            append_ndjson(record, ndjson_path)
        if "csv" in formats:
            append_summary_csv(record, csv_path)
        if pretty_each or "json" in formats:
            write_run_json(record, pretty_dir / f"{record.run_id}.json", pretty=True)

        if (run_idx + 1) % 50 == 0 or (run_idx + 1) == total:
            print(f"[engine_lab] completed {run_idx + 1}/{total} runs...")

    elapsed = time.perf_counter() - t0
    summary = {
        "runs": len(records),
        "errors": errors,
        "elapsedSec": round(elapsed, 3),
        "outDir": str(out_dir.resolve()),
        "ndjson": str(ndjson_path) if "ndjson" in formats else None,
        "csv": str(csv_path) if "csv" in formats else None,
        "fixtures": len(bundles),
        "engines": list(engines),
    }
    write_run_json(summary, out_dir / "batch_meta.json", pretty=True)
    return summary
