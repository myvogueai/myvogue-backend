"""Isolated monkeypatches for a single convergence factor each."""

from __future__ import annotations

import random
from contextlib import contextmanager
from typing import Any, Iterator


EXPERIMENT_META: dict[str, dict[str, str]] = {
    "baseline": {
        "factor": "none",
        "label": "Baseline (motore invariato)",
        "change": "Nessuna patch.",
    },
    "enumeration": {
        "factor": "enumeration",
        "label": "Enumerazione: scarpe uniformi",
        "change": (
            "Outfit: _pick_best_shoe_for_outfit → scelta uniforme tra compatibili. "
            "QuickPair: shortlist scarpe uniforme (hook _LAB_SHOE_ENUM_MODE=uniform) "
            "invece del rank per score. Scoring e selezione finale invariati."
        ),
    },
    "scoring": {
        "factor": "scoring",
        "label": "Scoring: peso scarpe ridotto",
        "change": (
            "Moltiplica ×0.35 i contributi _score_real_shoes e _score_shoes_layer_combo. "
            "Enumerazione e selezione invariate."
        ),
    },
    "selection": {
        "factor": "selection",
        "label": "Selezione: weighted random sul pool",
        "change": (
            "Dopo il core, ripesca l'outfit con weighted-random tra i candidati top "
            "(Outfit: top-25; QuickPair: filtered, senza dominance argmax). "
            "Enumerazione e formula score invariate."
        ),
    },
    "recent_ids": {
        "factor": "recent_ids",
        "label": "recent_ids: avoid hard (no fallback)",
        "change": (
            "Sostituisce avoid_recent soft (`or items`) con filtro hard: se una "
            "categoria resta vuota, resta vuota (può aumentare FEW_ITEMS). "
            "Scoring/enumerazione/selezione invariati."
        ),
    },
    "enumeration_selection": {
        "factor": "enumeration+selection",
        "label": "Combinato: enumerazione + selezione",
        "change": (
            "Applica insieme le patch enumeration (scarpe uniformi Outfit+QP) e "
            "selection (weighted random sul pool candidati). Scoring e recent_ids invariati."
        ),
    },
}


def _patch_enumeration():
    """Outfit: uniform shoe among compatible. QuickPair: uniform shortlist via lab hook."""
    import main as m
    import engine_lab.engines.quickpair_core as qc

    def _pick_uniform_shoe(compat_s, rnd, **_kwargs):
        if not compat_s:
            return None
        return rnd.choice(list(compat_s))

    return (
        ("main._pick_best_shoe_for_outfit", m, "_pick_best_shoe_for_outfit", _pick_uniform_shoe),
        (
            "quickpair_core._LAB_SHOE_ENUM_MODE",
            qc,
            "_LAB_SHOE_ENUM_MODE",
            "uniform",
        ),
    )


def _patch_scoring():
    import main as m

    orig_shoes = m._score_real_shoes
    orig_combo = m._score_shoes_layer_combo

    def _shoes_damped(*args, **kwargs):
        return float(orig_shoes(*args, **kwargs)) * 0.35

    def _combo_damped(*args, **kwargs):
        return float(orig_combo(*args, **kwargs)) * 0.35

    return (
        ("main._score_real_shoes", m, "_score_real_shoes", _shoes_damped),
        ("main._score_shoes_layer_combo", m, "_score_shoes_layer_combo", _combo_damped),
    )


def _patch_recent_ids():
    import main as m

    def avoid_recent_hard(items, recent_ids):
        if not recent_ids:
            return items
        return [
            it
            for it in items
            if (it.get("id") or it.get("docId")) not in recent_ids
        ]

    return (("main.avoid_recent", m, "avoid_recent", avoid_recent_hard),)


def _wrap_selection_outfit(orig_outfit):
    def wrapped(items, **kwargs):
        # Ask core for a wider top_k materialization via candidates_scored (always ≤25).
        kwargs = dict(kwargs)
        kwargs.setdefault("mode", "top_k")
        kwargs["max_outfits"] = max(int(kwargs.get("max_outfits") or 3), 3)
        result = orig_outfit(items, **kwargs)
        if not result.ok:
            return result
        cands = list(result.candidates_scored or [])
        if len(cands) <= 1:
            return result
        seed = kwargs.get("seed") or (result.meta or {}).get("seed") or "lab"
        rnd = random.Random(f"sel-exp:{seed}")
        scores = [float(c.get("score") or 0.0) for c in cands]
        mn = min(scores)
        weights = [s - mn + 0.1 for s in scores]
        pick = rnd.choices(cands, weights=weights, k=1)[0]
        # slim outfit is enough for lab wear / evidence
        result.selected = pick.get("outfit")
        result.selected_score = float(pick.get("score") or 0.0)
        result.selection = {
            **(result.selection or {}),
            "branch": "lab_weighted_random_candidates",
            "rank": int(pick.get("rank") or 0),
            "poolSize": (result.selection or {}).get("poolSize"),
            "filteredSize": len(cands),
            "experiment": "selection",
        }
        return result

    return wrapped


def _wrap_selection_quickpair(orig_qp):
    def wrapped(items, base_item, **kwargs):
        result = orig_qp(items, base_item, **kwargs)
        if not result.ok:
            return result
        pool = list(result.filtered or result.top_candidates or [])
        if len(pool) <= 1:
            return result
        seed = kwargs.get("seed") or (result.meta or {}).get("seed") or "lab"
        rnd = random.Random(f"sel-exp-qp:{seed}")
        scores = [float(s) for s, _ in pool]
        mn = min(scores)
        weights = [s - mn + 0.1 for s in scores]
        idx = rnd.choices(range(len(pool)), weights=weights, k=1)[0]
        selected_score, best = pool[idx]
        result.selected = best
        result.selected_score = float(selected_score)
        result.selected_rank = idx + 1
        result.branch = "lab_weighted_random_filtered"
        result.selection = {
            **(result.selection or {}),
            "branch": "lab_weighted_random_filtered",
            "rank": idx + 1,
            "filteredSize": len(pool),
            "experiment": "selection",
        }
        return result

    return wrapped


def _patch_selection():
    import engine_lab.engines.outfit_core as oc
    import engine_lab.engines.quickpair_core as qc

    return (
        (
            "outfit_core.run_outfit_core",
            oc,
            "run_outfit_core",
            _wrap_selection_outfit(oc.run_outfit_core),
        ),
        (
            "quickpair_core.run_quickpair_core",
            qc,
            "run_quickpair_core",
            _wrap_selection_quickpair(qc.run_quickpair_core),
        ),
    )


def _patch_enumeration_selection():
    """Combine enumeration then selection (order matters for wrappers)."""
    return tuple(_patch_enumeration()) + tuple(_patch_selection())


def _apply_patches(specs: tuple) -> list[tuple[Any, str, Any]]:
    """Apply patches; return list of (module, attr, original) for restore."""
    restored: list[tuple[Any, str, Any]] = []
    for _name, mod, attr, replacement in specs:
        original = getattr(mod, attr)
        setattr(mod, attr, replacement)
        restored.append((mod, attr, original))

    needs_outfit = any(attr == "run_outfit_core" for _, _, attr, _ in specs)
    needs_qp = any(attr == "run_quickpair_core" for _, _, attr, _ in specs)
    if needs_outfit or needs_qp:
        import engine_lab.usersim.runner as ur

        if needs_outfit:
            import engine_lab.engines.outfit_core as oc

            restored.append((ur, "run_outfit_core", ur.run_outfit_core))
            ur.run_outfit_core = oc.run_outfit_core
        if needs_qp:
            import engine_lab.engines.quickpair_core as qc

            restored.append((ur, "run_quickpair_core", ur.run_quickpair_core))
            ur.run_quickpair_core = qc.run_quickpair_core
    return restored


@contextmanager
def experiment_context(experiment_id: str) -> Iterator[dict[str, str]]:
    """Activate a single-factor patch (or none for baseline).

    Forces production OUTFIT_ENUM_SELECTION off so lab patches remain the
    sole control of enum/selection during A/B runs.
    """
    if experiment_id not in EXPERIMENT_META:
        raise ValueError(f"Unknown experiment: {experiment_id}")

    import main as m

    meta = EXPERIMENT_META[experiment_id]
    builders = {
        "baseline": lambda: (),
        "enumeration": _patch_enumeration,
        "scoring": _patch_scoring,
        "selection": _patch_selection,
        "recent_ids": _patch_recent_ids,
        "enumeration_selection": _patch_enumeration_selection,
    }
    specs = builders[experiment_id]()
    prev_flag = bool(getattr(m, "OUTFIT_ENUM_SELECTION", False))
    m.OUTFIT_ENUM_SELECTION = False
    stack = _apply_patches(specs) if specs else []
    try:
        yield meta
    finally:
        for mod, attr, original in reversed(stack):
            setattr(mod, attr, original)
        m.OUTFIT_ENUM_SELECTION = prev_flag
