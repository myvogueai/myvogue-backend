"""Outfit generation core (scoring path) — shared by API and Engine Lab."""

from __future__ import annotations

import random
import time
from dataclasses import dataclass, field
from typing import Any

from engine_lab.context import TraceSession
from engine_lab.normalize import outfit_item_ids, slim_outfit_parts


@dataclass
class OutfitCoreResult:
    ok: bool
    error: str | None = None
    error_payload: dict[str, Any] | None = None
    top_k: list[dict[str, Any]] = field(default_factory=list)
    selected: dict[str, Any] | None = None
    selected_score: float | None = None
    styling_reason: str | None = None
    description: str | None = None
    timings_ms: dict[str, float] = field(default_factory=dict)
    meta: dict[str, Any] = field(default_factory=dict)
    selection: dict[str, Any] = field(default_factory=dict)
    breakdown: dict[str, float] | None = None
    candidates_scored: list[dict[str, Any]] = field(default_factory=list)


def _prepare_items(items: list[dict]) -> list[dict]:
    import main as m

    out = []
    for it in items:
        d = dict(it)
        d.setdefault("docId", d.get("id"))
        d.setdefault("id", d.get("docId"))
        d["stile"] = m.normalize_stile(d.get("stile"))
        d["stagione"] = m.normalize_stagione(d.get("stagione"))
        if d.get("colore"):
            d["colore"] = m.normalize_color(d.get("colore"))
        d.setdefault("imageUrl", d.get("imageUrl") or "https://example.test/lab.jpg")
        out.append(d)
    return out


def _enumerate_candidates(
    *,
    topbase: list,
    toplayer: list,
    bottom: list,
    scarpe: list,
    pezzo: list,
    prefer_palette: list[str],
    stile_l: str,
    stagione_l: str,
    rnd: random.Random,
) -> list[dict[str, Any]]:
    import main as m

    candidati: list[dict[str, Any]] = []

    if pezzo and scarpe:
        for p in rnd.sample(pezzo, k=min(len(pezzo), 12)):
            sample_shoes = rnd.sample(scarpe, k=min(len(scarpe), 12))
            compat_shoes_p = [
                sh for sh in sample_shoes
                if m.are_compatible(m._color_for_compat(p), m._color_for_compat(sh))
            ]
            if not compat_shoes_p:
                compat_shoes_p = [
                    sh for sh in scarpe
                    if m.are_compatible(m._color_for_compat(p), m._color_for_compat(sh))
                ]
            if not compat_shoes_p:
                continue
            for sh in compat_shoes_p:
                compat_layers = [
                    l for l in toplayer
                    if m.are_compatible(m._color_for_compat(p), m._color_for_compat(l))
                ]
                cand_layer, score = m._best_layer_for_outfit(
                    compat_layers,
                    piece=p,
                    shoes=sh,
                    prefer_palette=prefer_palette,
                    target_style=stile_l,
                    target_season=stagione_l,
                )
                candidati.append({
                    "score": score,
                    "outfit": {
                        "pezzoUnico": p,
                        "top": None,
                        "bottom": None,
                        "layer": cand_layer,
                        "shoes": sh,
                    },
                })

    if topbase and bottom and scarpe:
        sample_tops = rnd.sample(topbase, k=min(len(topbase), 16))
        sample_bottoms = bottom if len(bottom) <= 20 else rnd.sample(bottom, 20)
        sample_shoes = scarpe if len(scarpe) <= 20 else rnd.sample(scarpe, 20)

        for t in sample_tops:
            compat_b = [
                b for b in sample_bottoms
                if m.are_compatible(m._color_for_compat(t), m._color_for_compat(b))
            ]
            if not compat_b:
                compat_b = [
                    b for b in bottom
                    if m.are_compatible(m._color_for_compat(t), m._color_for_compat(b))
                ]
            if not compat_b:
                continue

            for b in compat_b:
                compat_s = [
                    s for s in sample_shoes
                    if m.are_compatible(m._color_for_compat(b), m._color_for_compat(s))
                ]
                if not compat_s:
                    compat_s = [
                        s for s in scarpe
                        if m.are_compatible(m._color_for_compat(b), m._color_for_compat(s))
                    ]
                if not compat_s:
                    continue

                compat_l = [
                    l for l in toplayer
                    if (
                        m.are_compatible(m._color_for_compat(l), m._color_for_compat(t))
                        or m.are_compatible(m._color_for_compat(l), m._color_for_compat(b))
                    )
                ]

                sh = m._pick_best_shoe_for_outfit(
                    compat_s,
                    rnd,
                    top=t,
                    bottom=b,
                    prefer_palette=prefer_palette,
                    target_style=stile_l,
                )
                if sh is None:
                    continue
                cand_layer, score = m._best_layer_for_outfit(
                    compat_l,
                    top=t,
                    bottom=b,
                    shoes=sh,
                    prefer_palette=prefer_palette,
                    target_style=stile_l,
                    target_season=stagione_l,
                )
                candidati.append({
                    "score": score,
                    "outfit": {
                        "pezzoUnico": None,
                        "top": t,
                        "bottom": b,
                        "layer": cand_layer,
                        "shoes": sh,
                    },
                })

    return candidati


def _commit_selected_breakdown(
    outfit: dict,
    *,
    stile_l: str,
    stagione_l: str,
    prefer_palette: list[str],
    base_item: dict | None = None,
) -> dict[str, float] | None:
    import main as m

    sink = TraceSession.current()
    if sink is None:
        return None
    sink.commit_next_score = True
    score = m.outfit_score(
        top=outfit.get("top"),
        bottom=outfit.get("bottom"),
        piece=outfit.get("pezzoUnico"),
        shoes=outfit.get("shoes"),
        layer=outfit.get("layer"),
        prefer_palette=prefer_palette or None,
        target_style=stile_l,
        target_season=stagione_l,
        base_item=base_item,
        apply_archetype=True,
    )
    return sink.snapshot_breakdown(total=score)


def run_outfit_core(
    items: list[dict],
    *,
    stile: str,
    stagione: str,
    seed: str | None = None,
    prefer_palette: list[str] | None = None,
    exclude_ids: set[str] | None = None,
    recent_ids: set[str] | None = None,
    max_outfits: int = 3,
    lang: str = "it",
    mode: str = "top_k",
) -> OutfitCoreResult:
    """Pure scoring path for /outfit (premium fallback + free generation)."""
    import main as m

    t0 = time.perf_counter()
    timings: dict[str, float] = {}
    prefer_palette = prefer_palette or []
    exclude_ids = exclude_ids or set()
    recent_ids = recent_ids or set()

    stile_l = m.normalize_stile(stile)
    stagione_l = m.normalize_stagione(stagione)
    articoli = _prepare_items(items)
    articoli = [
        a for a in articoli
        if (not stile_l or a.get("stile") == stile_l)
        and (not stagione_l or not a.get("stagione") or a.get("stagione") == stagione_l)
    ]

    topbase = [a for a in articoli if a.get("categoria") == "topBase"]
    toplayer = [a for a in articoli if a.get("categoria") == "topLayer"]
    bottom = [a for a in articoli if a.get("categoria") == "bottom"]
    scarpe = [a for a in articoli if a.get("categoria") == "scarpe"]
    pezzo = [a for a in articoli if a.get("categoria") == "pezzoUnico"]

    counts = {
        "topBase": len(topbase),
        "topLayer": len(toplayer),
        "bottom": len(bottom),
        "scarpe": len(scarpe),
        "pezzoUnico": len(pezzo),
    }

    if not scarpe or (not pezzo and (not topbase or not bottom)):
        return OutfitCoreResult(
            ok=False,
            error="FEW_ITEMS",
            error_payload={"counts": counts},
            meta={"categoryCounts": counts},
            timings_ms={"total": (time.perf_counter() - t0) * 1000.0},
        )

    t_enum = time.perf_counter()
    topbase = m.avoid_recent(topbase, recent_ids)
    bottom = m.avoid_recent(bottom, recent_ids)
    scarpe = m.avoid_recent(scarpe, recent_ids)
    toplayer = m.avoid_recent(toplayer, recent_ids)
    pezzo = m.avoid_recent(pezzo, recent_ids)

    topbase = m._exclude(topbase, exclude_ids) or topbase
    toplayer = m._exclude(toplayer, exclude_ids) or toplayer
    bottom = m._exclude(bottom, exclude_ids) or bottom
    scarpe = m._exclude(scarpe, exclude_ids) or scarpe
    pezzo = m._exclude(pezzo, exclude_ids) or pezzo

    seed_material = seed or str(time.time())
    rnd = random.Random(seed_material)

    candidati = _enumerate_candidates(
        topbase=topbase,
        toplayer=toplayer,
        bottom=bottom,
        scarpe=scarpe,
        pezzo=pezzo,
        prefer_palette=prefer_palette,
        stile_l=stile_l,
        stagione_l=stagione_l,
        rnd=rnd,
    )
    timings["enumeration"] = (time.perf_counter() - t_enum) * 1000.0

    t_sel = time.perf_counter()
    candidati = [c for c in candidati if m._is_valid_outfit(c["outfit"])]
    candidati.sort(key=lambda x: x["score"], reverse=True)

    seen, dedup = set(), []
    for c in candidati:
        s = m._sig(c["outfit"])
        if s in seen:
            continue
        seen.add(s)
        dedup.append(c)

    pool_size = len(dedup)
    if mode == "best":
        top_k = dedup[:1]
    else:
        top_k = dedup[: max(1, min(max_outfits, 3))]

    if seed and len(top_k) > 1:
        try:
            from hashlib import sha256

            shift = int(sha256(seed.encode()).hexdigest(), 16) % len(top_k)
            top_k = top_k[shift:] + top_k[:shift]
        except Exception:
            pass

    timings["selection"] = (time.perf_counter() - t_sel) * 1000.0

    if not top_k:
        return OutfitCoreResult(
            ok=False,
            error="NO_COHERENT_OUTFIT",
            meta={"categoryCounts": counts, "poolSize": pool_size},
            timings_ms={**timings, "total": (time.perf_counter() - t0) * 1000.0},
        )

    # Baseline: argmax on top_k. Flag ON: weighted random on top-25 (validated lab selection).
    use_enum_sel = bool(m.outfit_enum_selection_enabled())
    selected_rank = 1
    if use_enum_sel and len(dedup) > 1:
        pool = dedup[:25]
        rnd_sel = random.Random(f"sel-exp:{seed_material}")
        scores = [float(c["score"]) for c in pool]
        mn = min(scores)
        weights = [s - mn + 0.1 for s in scores]
        pick = rnd_sel.choices(pool, weights=weights, k=1)[0]
        selected = pick["outfit"]
        selected_score = float(pick["score"])
        selected_rank = next(
            (i for i, c in enumerate(pool, start=1) if c is pick),
            1,
        )
        selection_branch = "weighted_random_candidates"
        selection_filtered = len(pool)
    else:
        selected = top_k[0]["outfit"]
        selected_score = float(top_k[0]["score"])
        selection_branch = "top_k_argmax" if mode == "top_k" else "best_argmax"
        selection_filtered = len(top_k)

    breakdown = _commit_selected_breakdown(
        selected,
        stile_l=stile_l,
        stagione_l=stagione_l,
        prefer_palette=prefer_palette,
    )

    reason = m._build_styling_reason(
        {
            "pezzoUnico": selected.get("pezzoUnico"),
            "top": selected.get("top"),
            "bottom": selected.get("bottom"),
            "layer": selected.get("layer"),
            "shoes": selected.get("shoes"),
        },
        target_style=stile_l,
        lang=lang,
    )

    descr_parts = []
    if selected.get("pezzoUnico"):
        p = selected["pezzoUnico"]
        descr_parts.append(f"pezzo unico: {p['nome']} {m.normalize_color(p.get('colore'))}")
    else:
        if selected.get("top"):
            t = selected["top"]
            descr_parts.append(f"top: {t['nome']} {m.normalize_color(t.get('colore'))}")
        if selected.get("bottom"):
            b = selected["bottom"]
            descr_parts.append(f"bottom: {b['nome']} {m.normalize_color(b.get('colore'))}")
    if selected.get("layer"):
        l = selected["layer"]
        descr_parts.append(f"strato: {l['nome']} {m.normalize_color(l.get('colore'))}")
    if selected.get("shoes"):
        s = selected["shoes"]
        descr_parts.append(f"scarpe: {s['nome']} {m.normalize_color(s.get('colore'))}")
    description = m.fallback_description(descr_parts, lang)

    candidates_scored = []
    for i, c in enumerate(dedup[:25], start=1):
        candidates_scored.append({
            "rank": i,
            "score": float(c["score"]),
            "itemIds": outfit_item_ids(c["outfit"]),
            "outfit": slim_outfit_parts(c["outfit"]),
        })

    timings["total"] = (time.perf_counter() - t0) * 1000.0
    selection = {
        "branch": selection_branch,
        "rank": selected_rank,
        "poolSize": pool_size,
        "filteredSize": selection_filtered,
        "margin": None,
    }
    if use_enum_sel:
        selection["mode"] = "enumeration_selection"

    return OutfitCoreResult(
        ok=True,
        top_k=top_k,
        selected=selected,
        selected_score=selected_score,
        styling_reason=reason,
        description=description,
        timings_ms=timings,
        meta={
            "categoryCounts": counts,
            "itemCount": len(articoli),
            "seed": seed_material,
        },
        selection=selection,
        breakdown=breakdown,
        candidates_scored=candidates_scored,
    )
