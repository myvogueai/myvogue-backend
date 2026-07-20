"""Metrics for Synthetic Wardrobes benchmark reports (read-only; no engine changes)."""

from __future__ import annotations

import math
from collections import Counter
from typing import Any

# Human-readable labels (report + HTML)
CATEGORY_LABELS: dict[str, str] = {
    "topBase": "Top",
    "topLayer": "Layer",
    "bottom": "Bottom",
    "scarpe": "Shoes",
    "pezzoUnico": "Single-piece",
}

METRIC_DEFINITIONS: dict[str, str] = {
    "theoreticalCombinations": (
        "Upper bound of color-compatible outfit combinations for the wardrobe "
        "default style/season filter (combinatorial estimate; does not call the engine)."
    ),
    "validCombinations": (
        "Number of successful generations (ok=true) across outfit, refresh, "
        "QuickPair, and day-simulation runs."
    ),
    "displayedOutfits": (
        "Successful generations that produced a parseable outfit signature "
        "(at least one item slot filled)."
    ),
    "uniqueOutfits": "Number of distinct outfit signatures among displayed outfits.",
    "coveragePct": (
        "Share of wardrobe items that appear in at least one displayed outfit: "
        "used_items / wardrobe_size × 100."
    ),
    "varietyScore": (
        "uniqueOutfits / displayedOutfits × 100 (0–100). "
        "Label: Basso <40, Medio <70, Alto ≥70."
    ),
    "varietyIndex": "Legacy alias of varietyScore/100 (0–1).",
    "repetitionIndex": (
        "Share of displayed outfits that match the single most frequent signature "
        "(dominance of the top duplicate)."
    ),
    "entropy": (
        "Shannon entropy H = −Σ p_i log2(p_i) over outfit-signature frequencies. "
        "Higher ⇒ more uniform variety across distinct outfits."
    ),
    "entropyNormalized": (
        "H / log2(uniqueOutfits) when uniqueOutfits > 1; 1.0 means perfectly "
        "uniform over the observed unique set."
    ),
    "giniIndex": (
        "Gini coefficient of per-item usage counts (including zeros). "
        "0 = perfectly even use; 1 = a few items dominate."
    ),
    "identicalDuplicates": (
        "Count of displayed outfits whose signature equals another outfit "
        "(total − unique). Rate = identical / displayed."
    ),
    "nearIdenticalDuplicates": (
        "Pairs of displayed outfits that are not identical but share ≥75% of "
        "items: |A∩B| / max(|A|,|B|) ≥ 0.75."
    ),
}


def _item_id(it: dict | None) -> str | None:
    if not isinstance(it, dict):
        return None
    return str(it.get("id") or it.get("docId") or "") or None


def outfit_signature(outfit: dict | None) -> str | None:
    if not outfit:
        return None
    parts: list[str] = []
    for key in ("pezzoUnico", "top", "bottom", "layer", "shoes"):
        iid = _item_id(outfit.get(key))
        if iid:
            parts.append(f"{key}:{iid}")
    return "|".join(parts) if parts else None


def outfit_item_ids(outfit: dict | None) -> list[str]:
    if not outfit:
        return []
    out: list[str] = []
    for key in ("pezzoUnico", "top", "bottom", "layer", "shoes"):
        iid = _item_id(outfit.get(key))
        if iid:
            out.append(iid)
    return out


def variety_label(score_0_100: float) -> str:
    if score_0_100 < 40:
        return "Basso"
    if score_0_100 < 70:
        return "Medio"
    return "Alto"


def shannon_entropy(counts: Counter[str] | dict[str, int]) -> float:
    total = sum(counts.values())
    if total <= 0:
        return 0.0
    h = 0.0
    for c in counts.values():
        if c <= 0:
            continue
        p = c / total
        h -= p * math.log2(p)
    return h


def gini_index(values: list[float | int]) -> float:
    """Gini coefficient for non-negative values (0=equal, 1=unequal)."""
    if not values:
        return 0.0
    xs = sorted(float(v) for v in values)
    n = len(xs)
    total = sum(xs)
    if total <= 0:
        return 0.0
    weighted = sum((i + 1) * v for i, v in enumerate(xs))
    return (2.0 * weighted) / (n * total) - (n + 1) / n


def _item_overlap_ratio(ids_a: set[str], ids_b: set[str]) -> float:
    if not ids_a or not ids_b:
        return 0.0
    return len(ids_a & ids_b) / max(len(ids_a), len(ids_b))


def analyze_duplicates(
    signatures: list[str],
    outfit_id_sets: list[set[str]],
    *,
    near_threshold: float = 0.75,
) -> dict[str, Any]:
    shown = len(signatures)
    unique = len(set(signatures))
    identical_count = shown - unique
    identical_rate = (identical_count / shown) if shown else 0.0

    near_pairs = 0
    near_examples: list[dict[str, Any]] = []
    n = len(outfit_id_sets)
    for i in range(n):
        for j in range(i + 1, n):
            if signatures[i] == signatures[j]:
                continue
            ratio = _item_overlap_ratio(outfit_id_sets[i], outfit_id_sets[j])
            if ratio >= near_threshold:
                near_pairs += 1
                if len(near_examples) < 5:
                    near_examples.append(
                        {
                            "i": i,
                            "j": j,
                            "overlapPct": round(ratio * 100.0, 1),
                            "sharedItems": sorted(outfit_id_sets[i] & outfit_id_sets[j]),
                        }
                    )

    # Max possible pairs among shown outfits
    max_pairs = (shown * (shown - 1) // 2) if shown > 1 else 0
    near_rate = (near_pairs / max_pairs) if max_pairs else 0.0

    return {
        "identicalCount": identical_count,
        "identicalRatePct": round(identical_rate * 100.0, 2),
        "nearIdenticalPairCount": near_pairs,
        "nearIdenticalPairRatePct": round(near_rate * 100.0, 2),
        "nearIdenticalThreshold": near_threshold,
        "nearIdenticalExamples": near_examples,
        "duplicateRatePct": round(identical_rate * 100.0, 2),
    }


def _with_pct(counter: Counter[str] | dict[str, int]) -> list[dict[str, Any]]:
    total = sum(counter.values()) or 1
    rows = []
    for key, cnt in (
        counter.most_common() if isinstance(counter, Counter) else sorted(
            counter.items(), key=lambda x: (-x[1], x[0])
        )
    ):
        rows.append(
            {
                "key": key,
                "label": CATEGORY_LABELS.get(key, key),
                "count": cnt,
                "pct": round(100.0 * cnt / total, 2),
            }
        )
    return rows


def _guess_never_used_reason(
    it: dict,
    *,
    stile_default: str | None,
    stagione_default: str | None,
    usage: Counter[str],
    by_id: dict[str, dict],
) -> str | None:
    """Best-effort heuristic; never claims engine internals."""
    cat = it.get("categoria")
    stile = str(it.get("stile") or "")
    stagione = str(it.get("stagione") or "")

    # Dominant style/season among used items
    used_styles = Counter(
        str((by_id.get(i) or {}).get("stile") or "")
        for i in usage
        if (by_id.get(i) or {}).get("stile")
    )
    used_seasons = Counter(
        str((by_id.get(i) or {}).get("stagione") or "")
        for i in usage
        if (by_id.get(i) or {}).get("stagione")
    )
    top_style = used_styles.most_common(1)[0][0] if used_styles else stile_default
    top_season = used_seasons.most_common(1)[0][0] if used_seasons else stagione_default

    if cat == "topLayer":
        return "Layer opzionale: spesso escluso dalle combinazioni selezionate"
    if top_style and stile and stile != top_style and stile_default and stile != stile_default:
        return f"Stile '{stile}' poco allineato allo stile dominante '{top_style}'"
    if top_season and stagione and stagione != top_season:
        # mild — seasons rotate in day sim
        if stile_default and stile and stile != stile_default:
            return f"Stile '{stile}' diverso dal default '{stile_default}'"
    if stile_default and stile and stile != stile_default:
        return f"Stile '{stile}' diverso dal default del guardaroba ('{stile_default}')"
    if cat == "pezzoUnico":
        return "Pezzo unico: pool separato, meno frequentemente selezionato"
    return "Non selezionato nelle generazioni del benchmark (motivo motore non determinabile)"


def estimate_theoretical_outfits(items: list[dict], *, stile: str, stagione: str) -> dict[str, Any]:
    """Combinatorial upper bound using color compatibility (does not call the engine)."""
    import main as m

    stile_l = m.normalize_stile(stile)
    stagione_l = m.normalize_stagione(stagione)

    def _ok(it: dict) -> bool:
        if stile_l and m.normalize_stile(it.get("stile")) != stile_l:
            return False
        s = it.get("stagione")
        if stagione_l and s and m.normalize_stagione(s) != stagione_l:
            return False
        return True

    pool = [it for it in items if _ok(it)]
    tops = [it for it in pool if it.get("categoria") == "topBase"]
    bottoms = [it for it in pool if it.get("categoria") == "bottom"]
    layers = [it for it in pool if it.get("categoria") == "topLayer"]
    shoes = [it for it in pool if it.get("categoria") == "scarpe"]
    pezzi = [it for it in pool if it.get("categoria") == "pezzoUnico"]

    separates = 0
    for t in tops:
        for b in bottoms:
            if not m.are_compatible(m._color_for_compat(t), m._color_for_compat(b)):
                continue
            shoe_n = sum(
                1
                for sh in shoes
                if m.are_compatible(m._color_for_compat(b), m._color_for_compat(sh))
            )
            if shoe_n == 0:
                continue
            layer_n = sum(
                1
                for ly in layers
                if m.are_compatible(m._color_for_compat(ly), m._color_for_compat(t))
                or m.are_compatible(m._color_for_compat(ly), m._color_for_compat(b))
            )
            # with or without a layer
            separates += shoe_n * (1 + layer_n)

    pieces = 0
    for p in pezzi:
        shoe_n = sum(
            1
            for sh in shoes
            if m.are_compatible(m._color_for_compat(p), m._color_for_compat(sh))
        )
        if shoe_n == 0:
            continue
        layer_n = sum(
            1
            for ly in layers
            if m.are_compatible(m._color_for_compat(p), m._color_for_compat(ly))
        )
        pieces += shoe_n * (1 + layer_n)

    return {
        "filteredItemCount": len(pool),
        "categoryCounts": {
            "topBase": len(tops),
            "topLayer": len(layers),
            "bottom": len(bottoms),
            "scarpe": len(shoes),
            "pezzoUnico": len(pezzi),
        },
        "separatesCombos": separates,
        "pezzoUnicoCombos": pieces,
        "theoreticalPossible": separates + pieces,
    }


def build_wardrobe_metrics(
    *,
    wardrobe_id: str,
    wardrobe_name: str,
    items: list[dict],
    theoretical: dict[str, Any],
    generations: list[dict[str, Any]],
    stile_default: str | None = None,
    stagione_default: str | None = None,
) -> dict[str, Any]:
    """Aggregate metrics from outfit/refresh/quickpair/day generations."""
    by_id = {str(it.get("id") or it.get("docId")): it for it in items}
    usage: Counter[str] = Counter()
    color_usage: Counter[str] = Counter()
    cat_usage: Counter[str] = Counter()
    season_usage: Counter[str] = Counter()
    style_usage: Counter[str] = Counter()
    signatures: list[str] = []
    outfit_id_sets: list[set[str]] = []
    valid = 0
    shown = 0
    failed = 0
    by_kind: Counter[str] = Counter()
    scores: list[float] = []

    for gen in generations:
        by_kind[str(gen.get("kind") or "unknown")] += 1
        if not gen.get("ok"):
            failed += 1
            continue
        valid += 1
        outfit = gen.get("outfit")
        sig = outfit_signature(outfit)
        ids = outfit_item_ids(outfit)
        if sig:
            signatures.append(sig)
            outfit_id_sets.append(set(ids))
            shown += 1
        score = gen.get("score")
        if isinstance(score, (int, float)):
            scores.append(float(score))
        for iid in ids:
            usage[iid] += 1
            it = by_id.get(iid) or {}
            if it.get("colore"):
                color_usage[str(it["colore"])] += 1
            if it.get("categoria"):
                cat_usage[str(it["categoria"])] += 1
            if it.get("stagione"):
                season_usage[str(it["stagione"])] += 1
            if it.get("stile"):
                style_usage[str(it["stile"])] += 1

    unique_sigs = len(set(signatures))
    variety_index = (unique_sigs / shown) if shown else 0.0
    variety_score = round(variety_index * 100.0, 2)
    sig_counts = Counter(signatures)
    top_sig_share = (sig_counts.most_common(1)[0][1] / shown) if shown and sig_counts else 0.0
    repetition_index = top_sig_share

    worn_ids = set(usage.keys())
    wardrobe_ids = set(by_id.keys())
    coverage = (len(worn_ids & wardrobe_ids) / len(wardrobe_ids)) if wardrobe_ids else 0.0

    never_used_ids = sorted(wardrobe_ids - worn_ids)
    total_item_uses = sum(usage.values()) or 1

    def _item_row(iid: str, cnt: int) -> dict[str, Any]:
        it = by_id.get(iid) or {}
        return {
            "id": iid,
            "nome": it.get("nome"),
            "categoria": it.get("categoria"),
            "categoriaLabel": CATEGORY_LABELS.get(str(it.get("categoria") or ""), str(it.get("categoria") or "")),
            "colore": it.get("colore"),
            "stile": it.get("stile"),
            "stagione": it.get("stagione"),
            "count": cnt,
            "usagePct": round(100.0 * cnt / total_item_uses, 2),
        }

    most_used = [_item_row(iid, cnt) for iid, cnt in usage.most_common(10)]

    least_pairs: list[tuple[str, int]] = [(iid, 0) for iid in never_used_ids]
    least_pairs.extend((iid, usage[iid]) for iid in usage if usage[iid] > 0)
    least_pairs.sort(key=lambda x: (x[1], x[0]))
    least_used = [_item_row(iid, cnt) for iid, cnt in least_pairs[:10]]

    never_used = []
    for iid in never_used_ids:
        it = by_id.get(iid) or {}
        row = _item_row(iid, 0)
        row["reason"] = _guess_never_used_reason(
            it,
            stile_default=stile_default,
            stagione_default=stagione_default,
            usage=usage,
            by_id=by_id,
        )
        never_used.append(row)

    # Full per-item usage (for heatmap / HTML)
    item_usage_detail = []
    for iid, it in sorted(by_id.items(), key=lambda x: (-usage.get(x[0], 0), x[0])):
        item_usage_detail.append(_item_row(iid, usage.get(iid, 0)))

    usage_counts = [usage.get(iid, 0) for iid in wardrobe_ids]
    gini = gini_index(usage_counts)
    entropy = shannon_entropy(sig_counts)
    max_h = math.log2(unique_sigs) if unique_sigs > 1 else 0.0
    entropy_norm = (entropy / max_h) if max_h > 0 else (1.0 if unique_sigs == 1 and shown else 0.0)

    duplicates = analyze_duplicates(signatures, outfit_id_sets)

    color_rows = _with_pct(color_usage)
    cat_rows = _with_pct(cat_usage)
    # Ensure all standard categories appear (even if 0) for report consistency
    cat_present = {r["key"] for r in cat_rows}
    for ck, label in CATEGORY_LABELS.items():
        if ck not in cat_present:
            cat_rows.append({"key": ck, "label": label, "count": 0, "pct": 0.0})
    cat_rows.sort(key=lambda r: (-r["count"], r["key"]))

    season_rows = _with_pct(season_usage)
    style_rows = _with_pct(style_usage)

    theoretical_possible = theoretical.get("theoreticalPossible")

    return {
        "wardrobeId": wardrobe_id,
        "wardrobeName": wardrobe_name,
        "itemCount": len(items),
        # Clear names (+ legacy aliases)
        "theoreticalCombinations": theoretical_possible,
        "theoreticalPossible": theoretical_possible,
        "theoreticalDetail": theoretical,
        "validCombinations": valid,
        "validOutfits": valid,
        "failedGenerations": failed,
        "displayedOutfits": shown,
        "shownOutfits": shown,
        "uniqueOutfits": unique_sigs,
        "coveragePct": round(coverage * 100.0, 2),
        "wardrobeCoveragePct": round(coverage * 100.0, 2),
        "varietyScore": variety_score,
        "varietyLabel": variety_label(variety_score),
        "varietyIndex": round(variety_index, 4),
        "repetitionIndex": round(repetition_index, 4),
        "entropy": round(entropy, 4),
        "entropyNormalized": round(entropy_norm, 4),
        "giniIndex": round(gini, 4),
        "duplicates": duplicates,
        "meanScore": round(sum(scores) / len(scores), 4) if scores else None,
        "generationsByKind": dict(by_kind),
        "itemUsage": dict(usage),
        "itemUsageDetail": item_usage_detail,
        "top10MostUsed": most_used,
        "top10LeastUsed": least_used,
        "neverUsedCount": len(never_used),
        "neverUsedItems": never_used,
        "colorDistribution": dict(color_usage.most_common()),
        "colorUsage": color_rows,
        "categoryDistribution": dict(cat_usage.most_common()),
        "categoryUsage": cat_rows,
        "seasonDistribution": dict(season_usage.most_common()),
        "seasonUsage": season_rows,
        "styleDistribution": dict(style_usage.most_common()),
        "styleUsage": style_rows,
        "metricDefinitions": METRIC_DEFINITIONS,
    }
