"""QuickPair generation core (scoring path) — shared by API and Engine Lab."""

from __future__ import annotations

import random
import time
from dataclasses import dataclass, field
from typing import Any

from engine_lab.context import TraceSession, record
from engine_lab.normalize import item_id, outfit_item_ids, slim_item, slim_outfit_parts

# Lab-only hook for A/B experiments (default preserves production behavior).
# Set to "uniform" by engine_lab.experiments to sample shoes instead of score-rank.
_LAB_SHOE_ENUM_MODE = "score"


@dataclass
class QuickpairCoreResult:
    ok: bool
    error: str | None = None
    error_payload: dict[str, Any] | None = None
    selected: dict[str, Any] | None = None  # candidate dict
    selected_score: float | None = None
    selected_rank: int | None = None
    best_score: float | None = None
    styling_reason: str | None = None
    description: str | None = None
    debug_reason: str | None = None
    branch: str | None = None
    timings_ms: dict[str, float] = field(default_factory=dict)
    meta: dict[str, Any] = field(default_factory=dict)
    selection: dict[str, Any] = field(default_factory=dict)
    breakdown: dict[str, float] | None = None
    candidates_scored: list[dict[str, Any]] = field(default_factory=list)
    top_candidates: list[tuple[float, dict]] = field(default_factory=list)
    filtered: list[tuple[float, dict]] = field(default_factory=list)
    payload_fields: dict[str, Any] = field(default_factory=dict)


def _prepare_item(it: dict) -> dict:
    import main as m

    d = dict(it)
    d.setdefault("docId", d.get("id"))
    d.setdefault("id", d.get("docId"))
    d["stile"] = m.normalize_stile(d.get("stile"))
    d["stagione"] = m.normalize_stagione(d.get("stagione"))
    if d.get("colore"):
        d["colore"] = m.normalize_color(d.get("colore"))
    d.setdefault("imageUrl", d.get("imageUrl") or "https://example.test/lab.jpg")
    return d


def _cand_to_outfit_parts(cand: dict) -> dict:
    return {
        "pezzoUnico": cand.get("piece"),
        "top": cand.get("top"),
        "bottom": cand.get("bottom"),
        "layer": cand.get("layer"),
        "shoes": cand.get("shoes"),
    }


def _commit_breakdown(cand: dict, *, stile_l: str, stagione_l: str, base: dict, occasion_bonus: float) -> dict[str, float] | None:
    import main as m

    sink = TraceSession.current()
    if sink is None:
        return None
    sink.commit_next_score = True
    score = m.outfit_score(
        top=cand.get("top"),
        bottom=cand.get("bottom"),
        piece=cand.get("piece"),
        shoes=cand.get("shoes"),
        layer=cand.get("layer"),
        target_style=stile_l,
        target_season=stagione_l,
        base_item=base,
        apply_archetype=True,
    )
    if occasion_bonus:
        record("occasion_bonus", occasion_bonus)
    return sink.snapshot_breakdown(total=score + occasion_bonus)


def run_quickpair_core(
    items: list[dict],
    base_item: dict,
    *,
    stagione: str,
    seed: str | None = None,
    occasion: str | None = None,
    selection: str = "best",
    exclude_bottom_ids: set[str] | None = None,
    multi_variant: bool = False,
    lang: str = "it",
    candidates_top: int = 25,
) -> QuickpairCoreResult:
    """Pure scoring/selection path for /quickpair (single variant; variants use same pool)."""
    import main as m

    t0 = time.perf_counter()
    timings: dict[str, float] = {}
    exclude_bottom_ids = exclude_bottom_ids or set()
    selection_l = (selection or "best").strip().lower()
    if selection_l not in ("best", "explore"):
        selection_l = "best"

    base = _prepare_item(base_item)
    stile_l = m.normalize_stile(base.get("stile"))
    stagione_l = m.normalize_stagione(stagione)
    base_id = item_id(base)

    prepared = [_prepare_item(it) for it in items]
    # same-style pool excluding base
    pool = [
        it for it in prepared
        if item_id(it) != base_id
        and it.get("stile") == stile_l
        and (not stagione_l or not it.get("stagione") or it.get("stagione") == stagione_l)
    ]

    topBase = [i for i in pool if i.get("categoria") == "topBase"]
    topLayer = [i for i in pool if i.get("categoria") == "topLayer"]
    bottom = [i for i in pool if i.get("categoria") == "bottom"]
    scarpe = [i for i in pool if i.get("categoria") == "scarpe"]
    pezzo = [i for i in pool if i.get("categoria") == "pezzoUnico"]

    counts = {
        "topBase": len(topBase),
        "topLayer": len(topLayer),
        "bottom": len(bottom),
        "scarpe": len(scarpe),
        "pezzoUnico": len(pezzo),
    }
    base_cat = base.get("categoria")

    if base_cat == "scarpe":
        has_min = (len(pezzo) >= 1) or (len(topBase) >= 1 and len(bottom) >= 1)
    elif base_cat == "topBase":
        has_min = (len(bottom) >= 1) and (len(scarpe) >= 1)
    elif base_cat == "bottom":
        has_min = (len(topBase) >= 1) and (len(scarpe) >= 1)
    elif base_cat == "pezzoUnico":
        has_min = len(scarpe) >= 1
    elif base_cat == "topLayer":
        has_min = (len(scarpe) >= 1) and (
            (len(pezzo) >= 1) or (len(topBase) >= 1 and len(bottom) >= 1)
        )
    else:
        has_min = False

    if not has_min:
        return QuickpairCoreResult(
            ok=False,
            error="FEW_ITEMS",
            error_payload={"counts": counts, "baseCategoria": base_cat},
            meta={"categoryCounts": counts},
            timings_ms={"total": (time.perf_counter() - t0) * 1000.0},
        )

    _TOP_N = m._QUICKPAIR_TOP_N_VARIANTS if multi_variant else m._QUICKPAIR_TOP_N_SINGLE
    _SCORE_MARGIN = 3.0
    _QUICKPAIR_DOMINANCE_GAP = 0.38
    top_candidates: list[tuple[float, dict]] = []
    rnd = random.Random(seed or str(time.time()))
    occasion_n = m._normalize_quickpair_occasion((occasion or "").strip() or None)

    def _occasion_bonus_qp(cand: dict) -> float:
        if not occasion_n:
            return 0.0
        return m._score_occasion_fit(
            top=cand.get("top"),
            bottom=cand.get("bottom"),
            piece=cand.get("piece"),
            layer=cand.get("layer"),
            shoes=cand.get("shoes"),
            occasion=occasion_n,
        )

    def _upd(candidate, score):
        adj = score + _occasion_bonus_qp(candidate)
        top_candidates.append((adj, candidate))
        top_candidates.sort(key=lambda x: x[0], reverse=True)
        del top_candidates[_TOP_N:]

    _QUICKPAIR_SHOE_K = 5

    def _rank_shoe_candidates(compat_s, score_one_shoe):
        import main as m

        uniform = _LAB_SHOE_ENUM_MODE == "uniform" or bool(
            m.outfit_enum_selection_enabled()
        )
        if uniform:
            lst = list(compat_s)
            rnd.shuffle(lst)
            return lst[: min(_QUICKPAIR_SHOE_K, len(lst))]
        if len(compat_s) <= _QUICKPAIR_SHOE_K:
            return list(compat_s)
        ranked = [(score_one_shoe(sh), sh) for sh in compat_s]
        ranked.sort(key=lambda x: x[0], reverse=True)
        return [sh for _, sh in ranked[:_QUICKPAIR_SHOE_K]]

    t_enum = time.perf_counter()

    if base_cat == "pezzoUnico":
        for sh in scarpe:
            if not m.are_compatible(m._color_for_compat(base), m._color_for_compat(sh)):
                continue
            compat_layers = [
                l for l in topLayer
                if m.are_compatible(m._color_for_compat(base), m._color_for_compat(l))
            ]
            layer, sc = m._best_layer_for_outfit(
                compat_layers,
                piece=base,
                shoes=sh,
                target_style=stile_l,
                target_season=stagione_l,
                base_item=base,
            )
            _upd({"base": base, "piece": base, "layer": layer, "shoes": sh, "top": None, "bottom": None}, sc)

    elif base_cat == "topBase":
        for b in (bottom if len(bottom) <= 25 else rnd.sample(bottom, 25)):
            if not m.are_compatible(m._color_for_compat(base), m._color_for_compat(b)):
                continue
            compat_l = [
                l for l in topLayer
                if m.are_compatible(m._color_for_compat(l), m._color_for_compat(base))
                or m.are_compatible(m._color_for_compat(l), m._color_for_compat(b))
            ]
            compat_s = [
                s for s in scarpe
                if m.are_compatible(m._color_for_compat(b), m._color_for_compat(s))
            ]
            if not compat_s:
                continue

            def _pre_shoe_topbase(shoe, _b=b):
                return m.outfit_score(
                    top=base,
                    bottom=_b,
                    shoes=shoe,
                    layer=None,
                    prefer_palette=None,
                    target_style=stile_l,
                    base_item=base,
                    apply_archetype=False,
                )

            for sh in _rank_shoe_candidates(compat_s, _pre_shoe_topbase):
                layer, sc = m._best_layer_for_outfit(
                    compat_l,
                    top=base,
                    bottom=b,
                    shoes=sh,
                    target_style=stile_l,
                    target_season=stagione_l,
                    base_item=base,
                )
                _upd(
                    {
                        "base": base,
                        "top": base,
                        "bottom": b,
                        "layer": layer,
                        "shoes": sh,
                        "piece": None,
                    },
                    sc,
                )

    elif base_cat == "bottom":
        for t in (topBase if len(topBase) <= 25 else rnd.sample(topBase, 25)):
            if not m.are_compatible(m._color_for_compat(t), m._color_for_compat(base)):
                continue
            compat_l = [
                l for l in topLayer
                if m.are_compatible(m._color_for_compat(l), m._color_for_compat(t))
                or m.are_compatible(m._color_for_compat(l), m._color_for_compat(base))
            ]
            compat_s = [
                s for s in scarpe
                if m.are_compatible(m._color_for_compat(base), m._color_for_compat(s))
            ]
            if not compat_s:
                continue

            def _pre_shoe_bottom(shoe, _t=t):
                return m.outfit_score(
                    top=_t,
                    bottom=base,
                    shoes=shoe,
                    layer=None,
                    prefer_palette=None,
                    target_style=stile_l,
                    base_item=base,
                    apply_archetype=False,
                )

            for sh in _rank_shoe_candidates(compat_s, _pre_shoe_bottom):
                layer, sc = m._best_layer_for_outfit(
                    compat_l,
                    top=t,
                    bottom=base,
                    shoes=sh,
                    target_style=stile_l,
                    target_season=stagione_l,
                    base_item=base,
                )
                _upd(
                    {
                        "base": base,
                        "top": t,
                        "bottom": base,
                        "layer": layer,
                        "shoes": sh,
                        "piece": None,
                    },
                    sc,
                )

    elif base_cat == "scarpe":
        scarpe_pool: list[tuple[float, dict]] = []
        for p in (pezzo if len(pezzo) <= 30 else rnd.sample(pezzo, 30)):
            if not m.are_compatible(m._color_for_compat(p), m._color_for_compat(base)):
                continue
            compat_layers = [
                l for l in topLayer
                if m.are_compatible(m._color_for_compat(p), m._color_for_compat(l))
            ]
            layer, sc = m._best_layer_for_outfit(
                compat_layers,
                piece=p,
                shoes=base,
                target_style=stile_l,
                target_season=stagione_l,
                base_item=base,
            )
            scarpe_pool.append((
                sc,
                {
                    "base": base,
                    "piece": p,
                    "layer": layer,
                    "shoes": base,
                    "top": None,
                    "bottom": None,
                },
            ))

        for t in (topBase if len(topBase) <= 20 else rnd.sample(topBase, 20)):
            for b in (bottom if len(bottom) <= 20 else rnd.sample(bottom, 20)):
                if not (
                    m.are_compatible(m._color_for_compat(t), m._color_for_compat(b))
                    or m.are_compatible(m._color_for_compat(b), m._color_for_compat(base))
                ):
                    continue
                compat_l = [
                    l for l in topLayer
                    if m.are_compatible(m._color_for_compat(l), m._color_for_compat(t))
                    or m.are_compatible(m._color_for_compat(l), m._color_for_compat(b))
                ]
                layer, sc = m._best_layer_for_outfit(
                    compat_l,
                    top=t,
                    bottom=b,
                    shoes=base,
                    target_style=stile_l,
                    target_season=stagione_l,
                    base_item=base,
                )
                scarpe_pool.append((
                    sc,
                    {
                        "base": base,
                        "top": t,
                        "bottom": b,
                        "layer": layer,
                        "shoes": base,
                        "piece": None,
                    },
                ))

        scarpe_pool.sort(key=lambda x: x[0], reverse=True)
        for sc, cand in scarpe_pool[:_TOP_N]:
            _upd(cand, sc)

    elif base_cat == "topLayer":
        for t in (topBase if len(topBase) <= 20 else rnd.sample(topBase, 20)):
            for b in (bottom if len(bottom) <= 20 else rnd.sample(bottom, 20)):
                compat_s = [
                    s for s in scarpe
                    if m.are_compatible(m._color_for_compat(b), m._color_for_compat(s))
                ]
                if not compat_s:
                    continue

                def _pre_shoe_tl_tb(shoe, _t=t, _b=b):
                    return m.outfit_score(
                        top=_t,
                        bottom=_b,
                        shoes=shoe,
                        layer=base,
                        prefer_palette=None,
                        target_style=stile_l,
                        base_item=base,
                        apply_archetype=False,
                    )

                for sh in _rank_shoe_candidates(compat_s, _pre_shoe_tl_tb):
                    sc = m.outfit_score(
                        top=t,
                        bottom=b,
                        shoes=sh,
                        layer=base,
                        target_style=stile_l,
                        base_item=base,
                        apply_archetype=True,
                    )
                    _upd(
                        {
                            "base": base,
                            "top": t,
                            "bottom": b,
                            "layer": base,
                            "shoes": sh,
                            "piece": None,
                        },
                        sc,
                    )

        for p in (pezzo if len(pezzo) <= 25 else rnd.sample(pezzo, 25)):
            compat_s = [
                s for s in scarpe
                if m.are_compatible(m._color_for_compat(p), m._color_for_compat(s))
            ]
            if not compat_s:
                continue

            def _pre_shoe_tl_piece(shoe, _p=p):
                return m.outfit_score(
                    piece=_p,
                    shoes=shoe,
                    layer=base,
                    prefer_palette=None,
                    target_style=stile_l,
                    base_item=base,
                    apply_archetype=False,
                )

            for sh in _rank_shoe_candidates(compat_s, _pre_shoe_tl_piece):
                sc = m.outfit_score(
                    piece=p,
                    shoes=sh,
                    layer=base,
                    target_style=stile_l,
                    base_item=base,
                    apply_archetype=True,
                )
                _upd(
                    {
                        "base": base,
                        "piece": p,
                        "layer": base,
                        "shoes": sh,
                        "top": None,
                        "bottom": None,
                    },
                    sc,
                )
    else:
        return QuickpairCoreResult(
            ok=False,
            error="UNSUPPORTED_CATEGORY",
            error_payload={"baseCategoria": base_cat},
            timings_ms={"total": (time.perf_counter() - t0) * 1000.0},
        )

    timings["enumeration"] = (time.perf_counter() - t_enum) * 1000.0

    if not top_candidates:
        return QuickpairCoreResult(
            ok=False,
            error="NO_COHERENT_OUTFIT",
            meta={"categoryCounts": counts},
            timings_ms={**timings, "total": (time.perf_counter() - t0) * 1000.0},
        )

    t_sel = time.perf_counter()

    if base_cat == "topBase":
        by_bottom: dict[str, tuple[float, dict]] = {}
        for sc, cand in top_candidates:
            bid = m._qp_item_id(cand.get("bottom"))
            prev = by_bottom.get(bid)
            if prev is None or sc > prev[0]:
                by_bottom[bid] = (sc, cand)
        top_candidates = sorted(by_bottom.values(), key=lambda x: x[0], reverse=True)

    best_score = top_candidates[0][0]
    filtered = [(s, c) for s, c in top_candidates if s >= best_score - _SCORE_MARGIN]

    pool_for_selection = filtered
    explore_exclude_fallback = False
    if selection_l == "explore" and exclude_bottom_ids:
        narrowed = [
            (s, c) for s, c in filtered
            if m._qp_item_id(c.get("bottom")) not in exclude_bottom_ids
        ]
        if narrowed:
            pool_for_selection = narrowed
        else:
            explore_exclude_fallback = True

    branch = m._qp_debug_selection_branch_label(
        pool_for_selection,
        _QUICKPAIR_DOMINANCE_GAP,
        selection=selection_l,
    )

    use_enum_sel = bool(m.outfit_enum_selection_enabled())
    if use_enum_sel:
        # Validated lab selection: weighted random on filtered (no dominance argmax).
        pool_for_selection = filtered
        if len(pool_for_selection) == 1:
            selected_score, best = pool_for_selection[0]
            selected_rank = 1
            branch = "weighted_random_filtered"
        else:
            rnd_sel = random.Random(f"sel-exp-qp:{seed or 'lab'}")
            scores = [float(s) for s, _ in pool_for_selection]
            mn = min(scores)
            weights = [s - mn + 0.1 for s in scores]
            idx = rnd_sel.choices(range(len(pool_for_selection)), weights=weights, k=1)[0]
            selected_score, best = pool_for_selection[idx]
            selected_rank = idx + 1
            branch = "weighted_random_filtered"
    elif len(pool_for_selection) == 1:
        selected_score, best = pool_for_selection[0]
        selected_rank = 1
    else:
        use_dominance = selection_l != "explore"
        uniq = sorted({s for s, _ in pool_for_selection}, reverse=True)
        if use_dominance and len(uniq) >= 2 and (uniq[0] - uniq[1]) >= _QUICKPAIR_DOMINANCE_GAP:
            selected_score, best = next((s, c) for s, c in pool_for_selection if s == uniq[0])
            selected_rank = 1
            branch = "dominance_gap_argmax"
        else:
            sc_list = [s for s, _ in pool_for_selection]
            mn = min(sc_list)
            weights = [s - mn + 0.1 for s in sc_list]
            idx = rnd.choices(range(len(pool_for_selection)), weights=weights, k=1)[0]
            selected_score, best = pool_for_selection[idx]
            selected_rank = idx + 1
            branch = "weighted_random" if selection_l == "best" else "explore_weighted_random"

    timings["selection"] = (time.perf_counter() - t_sel) * 1000.0

    occ_bonus = _occasion_bonus_qp(best)
    breakdown = _commit_breakdown(
        best,
        stile_l=stile_l,
        stagione_l=stagione_l,
        base=base,
        occasion_bonus=occ_bonus,
    )

    entry = m._qp_build_variant_entry(
        best,
        selected_score,
        base=base,
        base_cat=base_cat,
        lang=lang,
        stile_l=stile_l,
        variant=None,
    )

    debug_reason = (
        f"same_style_pool;base_cat={base_cat};"
        f"items={len(pool)};best_score={best_score:.4f};"
        f"topCandidates={len(filtered)};explorePool={len(pool_for_selection)};"
        f"exploreExcluded={len(exclude_bottom_ids)};exploreExcludeFallback={int(explore_exclude_fallback)};"
        f"selectedRank={selected_rank};"
        f"selection={selection_l};branch={branch}"
    )

    candidates_scored = []
    for i, (sc, cand) in enumerate(top_candidates[:candidates_top], start=1):
        parts = _cand_to_outfit_parts(cand)
        candidates_scored.append({
            "rank": i,
            "score": float(sc),
            "itemIds": outfit_item_ids(parts),
            "outfit": slim_outfit_parts(parts),
            "extra": {"baseId": item_id(cand.get("base"))},
        })

    timings["total"] = (time.perf_counter() - t0) * 1000.0
    selection_meta = {
        "branch": branch,
        "rank": selected_rank,
        "poolSize": len(top_candidates),
        "filteredSize": len(filtered),
        "margin": _SCORE_MARGIN,
        "dominanceGap": _QUICKPAIR_DOMINANCE_GAP,
        "exploreExcludeFallback": explore_exclude_fallback,
    }
    if use_enum_sel:
        selection_meta["mode"] = "enumeration_selection"

    return QuickpairCoreResult(
        ok=True,
        selected=best,
        selected_score=float(selected_score),
        selected_rank=selected_rank,
        best_score=float(best_score),
        styling_reason=entry.get("stylingReason"),
        description=entry.get("descrizione"),
        debug_reason=debug_reason,
        branch=branch,
        timings_ms=timings,
        meta={
            "categoryCounts": counts,
            "itemCount": len(pool),
            "baseCategoria": base_cat,
            "baseId": base_id,
            "seed": seed,
            "stile": stile_l,
        },
        selection=selection_meta,
        breakdown=breakdown,
        candidates_scored=candidates_scored,
        top_candidates=list(top_candidates),
        filtered=list(filtered),
        payload_fields={
            "base": slim_item(base),
            "suggestion": entry.get("suggestion"),
            "pezzoUnicoImage": entry.get("pezzoUnicoImage"),
            "topImage": entry.get("topImage"),
            "bottomImage": entry.get("bottomImage"),
            "topLayerImage": entry.get("topLayerImage"),
            "scarpeImage": entry.get("scarpeImage"),
            "outfit_for_log": entry.get("_outfit_for_log") or _cand_to_outfit_parts(best),
        },
    )
