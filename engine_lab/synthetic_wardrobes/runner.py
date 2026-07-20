"""Synthetic Wardrobes benchmark runner (outfit / refresh / QuickPair / 30-day)."""

from __future__ import annotations

import os
import random
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from engine_lab.adapters import build_outfit_run_record, build_quickpair_run_record
from engine_lab.context import trace_session
from engine_lab.engines.outfit_core import run_outfit_core
from engine_lab.engines.quickpair_core import run_quickpair_core
from engine_lab.exporters import append_ndjson
from engine_lab.normalize import item_id
from engine_lab.synthetic_wardrobes.export import (
    load_wardrobe_bundle,
    wardrobe_ids,
    write_all_fixtures,
)
from engine_lab.synthetic_wardrobes.html_report import write_aggregate_html, write_wardrobe_html
from engine_lab.synthetic_wardrobes.metrics import (
    build_wardrobe_metrics,
    estimate_theoretical_outfits,
    outfit_item_ids,
)
from engine_lab.synthetic_wardrobes.report import write_reports


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


def _ensure_offline() -> None:
    os.environ.setdefault("ENGINE_LAB_OFFLINE", "1")


def _qp_parts(selected: dict | None) -> dict | None:
    if not selected:
        return None
    from engine_lab.engines.quickpair_core import _cand_to_outfit_parts

    return _cand_to_outfit_parts(selected)


def _pick_base(items: list[dict], rnd: random.Random) -> dict | None:
    bottoms = [it for it in items if it.get("categoria") == "bottom"]
    tops = [it for it in items if it.get("categoria") == "topBase"]
    pezzi = [it for it in items if it.get("categoria") == "pezzoUnico"]
    pool = bottoms or tops or pezzi or items
    return rnd.choice(pool) if pool else None


def _gen_record(
    *,
    kind: str,
    day: int | None,
    ok: bool,
    error: str | None,
    score: float | None,
    outfit: dict | None,
    seed: str,
    stile: str,
    stagione: str,
    engine: str,
    run_id: str | None = None,
) -> dict[str, Any]:
    return {
        "kind": kind,
        "day": day,
        "ok": ok,
        "error": error,
        "score": score,
        "outfit": outfit,
        "itemIds": outfit_item_ids(outfit),
        "seed": seed,
        "stile": stile,
        "stagione": stagione,
        "engine": engine,
        "runId": run_id,
    }


def _season_for_day(day: int) -> str:
    # 30-day span across seasons for coverage stress
    if day <= 8:
        return "primavera"
    if day <= 15:
        return "estate"
    if day <= 22:
        return "autunno"
    return "inverno"


def _stile_for_day(day: int, default: str) -> str:
    # Mostly the person's default style; occasional elegant day.
    if day % 7 == 0:
        return "elegante"
    return default


def run_wardrobe_benchmark(
    wardrobe_id: str,
    *,
    days: int = 30,
    outfit_seeds: int = 20,
    refresh_per_seed: int = 2,
    quickpair_runs: int = 15,
    seed: int = 42,
    out_dir: Path,
    lang: str = "it",
) -> dict[str, Any]:
    """Run full benchmark for one synthetic wardrobe. Does not modify the engine."""
    _ensure_offline()
    bundle = load_wardrobe_bundle(wardrobe_id)
    items = list(bundle.items)
    stile_default = bundle.stile_default or "casual"
    stagione_default = bundle.stagione or "primavera"
    name = (bundle.meta or {}).get("name") or wardrobe_id

    wardrobe_out = out_dir / wardrobe_id
    wardrobe_out.mkdir(parents=True, exist_ok=True)
    runs_path = wardrobe_out / "runs.ndjson"
    if runs_path.exists():
        runs_path.unlink()

    rnd = random.Random(seed)
    generations: list[dict[str, Any]] = []

    theoretical = estimate_theoretical_outfits(
        items, stile=stile_default, stagione=stagione_default
    )

    # --- outfit + refresh ---
    for i in range(outfit_seeds):
        base_seed = f"sw-{wardrobe_id}-outfit-{seed}-{i}"
        run_id = str(uuid4())
        with trace_session(run_id=run_id):
            core = run_outfit_core(
                items,
                stile=stile_default,
                stagione=stagione_default,
                seed=base_seed,
                lang=lang,
                mode="top_k",
            )
            rec = build_outfit_run_record(
                core,
                request={
                    "stile": stile_default,
                    "stagione": stagione_default,
                    "lang": lang,
                    "seed": base_seed,
                    "kind": "outfit",
                },
                inventory=bundle.as_inventory_meta(),
                run_id=run_id,
            )
            append_ndjson(rec, runs_path)
        generations.append(
            _gen_record(
                kind="outfit",
                day=None,
                ok=bool(core.ok),
                error=core.error,
                score=core.selected_score,
                outfit=core.selected if core.ok else None,
                seed=base_seed,
                stile=stile_default,
                stagione=stagione_default,
                engine="outfit",
                run_id=run_id,
            )
        )

        for r in range(refresh_per_seed):
            refresh_seed = f"{base_seed}-refresh-{r}"
            run_id_r = str(uuid4())
            with trace_session(run_id=run_id_r):
                core_r = run_outfit_core(
                    items,
                    stile=stile_default,
                    stagione=stagione_default,
                    seed=refresh_seed,
                    lang=lang,
                    mode="top_k",
                )
                rec_r = build_outfit_run_record(
                    core_r,
                    request={
                        "stile": stile_default,
                        "stagione": stagione_default,
                        "lang": lang,
                        "seed": refresh_seed,
                        "kind": "refresh",
                    },
                    inventory=bundle.as_inventory_meta(),
                    run_id=run_id_r,
                )
                append_ndjson(rec_r, runs_path)
            generations.append(
                _gen_record(
                    kind="refresh",
                    day=None,
                    ok=bool(core_r.ok),
                    error=core_r.error,
                    score=core_r.selected_score,
                    outfit=core_r.selected if core_r.ok else None,
                    seed=refresh_seed,
                    stile=stile_default,
                    stagione=stagione_default,
                    engine="outfit",
                    run_id=run_id_r,
                )
            )

    # --- QuickPair ---
    for i in range(quickpair_runs):
        base = _pick_base(items, rnd)
        if not base:
            break
        qp_seed = f"sw-{wardrobe_id}-qp-{seed}-{i}"
        run_id = str(uuid4())
        with trace_session(run_id=run_id):
            core = run_quickpair_core(
                items,
                base,
                stagione=stagione_default,
                seed=qp_seed,
                lang=lang,
                selection="best",
            )
            rec = build_quickpair_run_record(
                core,
                request={
                    "stagione": stagione_default,
                    "seed": qp_seed,
                    "baseId": item_id(base),
                    "kind": "quickpair",
                },
                inventory=bundle.as_inventory_meta(),
                run_id=run_id,
            )
            append_ndjson(rec, runs_path)
        generations.append(
            _gen_record(
                kind="quickpair",
                day=None,
                ok=bool(core.ok),
                error=core.error,
                score=core.selected_score,
                outfit=_qp_parts(core.selected) if core.ok else None,
                seed=qp_seed,
                stile=str(base.get("stile") or stile_default),
                stagione=stagione_default,
                engine="quickpair",
                run_id=run_id,
            )
        )

    # --- 30-day simulation ---
    recent: list[str] = []
    for day in range(1, days + 1):
        stagione = _season_for_day(day)
        stile = _stile_for_day(day, stile_default)
        day_seed = f"sw-{wardrobe_id}-day-{seed}-{day}"
        run_id = str(uuid4())
        with trace_session(run_id=run_id):
            core = run_outfit_core(
                items,
                stile=stile,
                stagione=stagione,
                seed=day_seed,
                lang=lang,
                mode="top_k",
                recent_ids=set(recent[-12:]),
            )
            rec = build_outfit_run_record(
                core,
                request={
                    "stile": stile,
                    "stagione": stagione,
                    "lang": lang,
                    "seed": day_seed,
                    "kind": "day",
                    "day": day,
                },
                inventory=bundle.as_inventory_meta(),
                run_id=run_id,
            )
            append_ndjson(rec, runs_path)
        generations.append(
            _gen_record(
                kind="day",
                day=day,
                ok=bool(core.ok),
                error=core.error,
                score=core.selected_score,
                outfit=core.selected if core.ok else None,
                seed=day_seed,
                stile=stile,
                stagione=stagione,
                engine="outfit",
                run_id=run_id,
            )
        )
        if core.ok and core.selected:
            recent.extend(outfit_item_ids(core.selected))

        # occasional refresh same day
        if day % 3 == 0:
            refresh_seed = f"{day_seed}-r"
            run_id_r = str(uuid4())
            with trace_session(run_id=run_id_r):
                core_r = run_outfit_core(
                    items,
                    stile=stile,
                    stagione=stagione,
                    seed=refresh_seed,
                    lang=lang,
                    mode="top_k",
                    recent_ids=set(recent[-12:]),
                )
                rec_r = build_outfit_run_record(
                    core_r,
                    request={
                        "stile": stile,
                        "stagione": stagione,
                        "lang": lang,
                        "seed": refresh_seed,
                        "kind": "day_refresh",
                        "day": day,
                    },
                    inventory=bundle.as_inventory_meta(),
                    run_id=run_id_r,
                )
                append_ndjson(rec_r, runs_path)
            generations.append(
                _gen_record(
                    kind="day_refresh",
                    day=day,
                    ok=bool(core_r.ok),
                    error=core_r.error,
                    score=core_r.selected_score,
                    outfit=core_r.selected if core_r.ok else None,
                    seed=refresh_seed,
                    stile=stile,
                    stagione=stagione,
                    engine="outfit",
                    run_id=run_id_r,
                )
            )
            if core_r.ok and core_r.selected:
                recent.extend(outfit_item_ids(core_r.selected))

        # QuickPair every 5th day
        if day % 5 == 0:
            base = _pick_base(items, rnd)
            if base:
                qp_seed = f"sw-{wardrobe_id}-dayqp-{seed}-{day}"
                run_id_q = str(uuid4())
                with trace_session(run_id=run_id_q):
                    core_q = run_quickpair_core(
                        items,
                        base,
                        stagione=stagione,
                        seed=qp_seed,
                        lang=lang,
                        selection="best",
                    )
                    rec_q = build_quickpair_run_record(
                        core_q,
                        request={
                            "stagione": stagione,
                            "seed": qp_seed,
                            "baseId": item_id(base),
                            "kind": "day_quickpair",
                            "day": day,
                        },
                        inventory=bundle.as_inventory_meta(),
                        run_id=run_id_q,
                    )
                    append_ndjson(rec_q, runs_path)
                generations.append(
                    _gen_record(
                        kind="day_quickpair",
                        day=day,
                        ok=bool(core_q.ok),
                        error=core_q.error,
                        score=core_q.selected_score,
                        outfit=_qp_parts(core_q.selected) if core_q.ok else None,
                        seed=qp_seed,
                        stile=str(base.get("stile") or stile),
                        stagione=stagione,
                        engine="quickpair",
                        run_id=run_id_q,
                    )
                )

    metrics = build_wardrobe_metrics(
        wardrobe_id=wardrobe_id,
        wardrobe_name=str(name),
        items=items,
        theoretical=theoretical,
        generations=generations,
        stile_default=stile_default,
        stagione_default=stagione_default,
    )
    result = {
        "wardrobeId": wardrobe_id,
        "createdAt": _utcnow(),
        "config": {
            "days": days,
            "outfitSeeds": outfit_seeds,
            "refreshPerSeed": refresh_per_seed,
            "quickpairRuns": quickpair_runs,
            "seed": seed,
        },
        "metrics": metrics,
        "generationCount": len(generations),
        "runsPath": str(runs_path),
    }
    write_reports(wardrobe_out, result)
    write_wardrobe_html(wardrobe_out / "index.html", result)
    return result


def run_synthetic_wardrobes_benchmark(
    *,
    out_dir: str | Path = "lab_out/synthetic_wardrobes",
    wardrobe_ids_filter: list[str] | None = None,
    days: int = 30,
    outfit_seeds: int = 20,
    refresh_per_seed: int = 2,
    quickpair_runs: int = 15,
    seed: int = 42,
    write_fixtures: bool = True,
) -> dict[str, Any]:
    """Run benchmark for all (or selected) synthetic wardrobes."""
    _ensure_offline()
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    if write_fixtures:
        write_all_fixtures()

    ids = wardrobe_ids_filter or wardrobe_ids()
    per_wardrobe: list[dict[str, Any]] = []
    for wid in ids:
        print(f"[synthetic_wardrobes] → {wid}")
        per_wardrobe.append(
            run_wardrobe_benchmark(
                wid,
                days=days,
                outfit_seeds=outfit_seeds,
                refresh_per_seed=refresh_per_seed,
                quickpair_runs=quickpair_runs,
                seed=seed,
                out_dir=out,
            )
        )

    summary = {
        "ok": True,
        "createdAt": _utcnow(),
        "outDir": str(out.resolve()),
        "wardrobes": [w["wardrobeId"] for w in per_wardrobe],
        "aggregateHtml": str(out / "index.html"),
        "results": [
            {
                "wardrobeId": w["wardrobeId"],
                "metrics": w["metrics"],
                "generationCount": w["generationCount"],
                "reportMd": str(out / w["wardrobeId"] / "report.md"),
                "reportJson": str(out / w["wardrobeId"] / "report.json"),
                "reportHtml": str(out / w["wardrobeId"] / "index.html"),
            }
            for w in per_wardrobe
        ],
    }
    write_reports(out, summary, aggregate=True)
    write_aggregate_html(out / "index.html", summary)
    return summary
