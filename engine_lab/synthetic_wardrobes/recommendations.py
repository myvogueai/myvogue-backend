"""Automatic observations for Synthetic Wardrobes benchmark reports."""

from __future__ import annotations

from typing import Any

from engine_lab.synthetic_wardrobes.metrics import CATEGORY_LABELS


def build_recommendations(metrics: dict[str, Any]) -> list[str]:
    """Rule-based observations (Italian); no engine changes."""
    notes: list[str] = []
    coverage = float(metrics.get("coveragePct") or metrics.get("wardrobeCoveragePct") or 0)
    variety = float(metrics.get("varietyScore") or 0)
    variety_label = metrics.get("varietyLabel") or ""
    gini = float(metrics.get("giniIndex") or 0)
    entropy = float(metrics.get("entropy") or 0)
    entropy_n = float(metrics.get("entropyNormalized") or 0)
    dup = metrics.get("duplicates") or {}
    identical_rate = float(dup.get("identicalRatePct") or dup.get("duplicateRatePct") or 0)
    near_rate = float(dup.get("nearIdenticalPairRatePct") or 0)
    never_n = int(metrics.get("neverUsedCount") or 0)
    item_count = int(metrics.get("itemCount") or 0)
    repetition = float(metrics.get("repetitionIndex") or 0)

    # Coverage
    if coverage < 50:
        notes.append(f"Coverage molto bassa ({coverage:.1f}%): il motore usa meno della metà del guardaroba.")
    elif coverage < 70:
        notes.append(f"Coverage inferiore al 70% ({coverage:.1f}%).")
    elif coverage >= 90:
        notes.append(f"Coverage elevata ({coverage:.1f}%): buon utilizzo del guardaroba.")

    if never_n > 0:
        notes.append(f"{never_n} capi su {item_count} non vengono mai utilizzati.")

    # Never-used by category
    never_items = metrics.get("neverUsedItems") or []
    by_cat: dict[str, int] = {}
    for row in never_items:
        cat = str(row.get("categoria") or "unknown")
        by_cat[cat] = by_cat.get(cat, 0) + 1
    for cat, n in sorted(by_cat.items(), key=lambda x: -x[1]):
        label = CATEGORY_LABELS.get(cat, cat)
        if n >= 3:
            notes.append(f"Molti {label.lower()} non vengono mai utilizzati ({n}).")

    # Variety
    if variety_label == "Alto" or variety >= 70:
        notes.append(f"La varietà è alta (Variety Score {variety:.0f}/100).")
    elif variety_label == "Basso" or variety < 40:
        notes.append(f"Varietà bassa (Variety Score {variety:.0f}/100): pochi outfit distinti.")
    else:
        notes.append(f"Varietà media (Variety Score {variety:.0f}/100 — {variety_label}).")

    # Duplicates / repetition
    if identical_rate >= 25:
        notes.append(f"Elevata ripetizione degli outfit (duplicate rate {identical_rate:.1f}%).")
    elif identical_rate >= 10:
        notes.append(f"Ripetizione moderata degli outfit identici ({identical_rate:.1f}%).")
    if near_rate >= 5:
        notes.append(
            f"Molte coppie quasi identiche (≥75% stessi capi): {near_rate:.1f}% delle coppie possibili."
        )
    if repetition >= 0.2:
        notes.append(
            f"Un singolo outfit domina il ranking (share top signature {repetition * 100:.1f}%)."
        )

    # Gini / uniformity
    if gini >= 0.55:
        notes.append(f"Gini alto ({gini:.2f}): pochi capi dominano il guardaroba.")
    elif gini <= 0.25:
        notes.append(f"Distribuzione molto uniforme (Gini {gini:.2f}).")
    else:
        notes.append(f"Distribuzione utilizzo moderatamente sbilanciata (Gini {gini:.2f}).")

    # Entropy
    if entropy_n >= 0.9 and entropy > 0:
        notes.append(f"Entropia elevata (H={entropy:.2f}, normalizzata {entropy_n:.2f}): buona diversità degli outfit.")
    elif entropy_n < 0.6 and metrics.get("uniqueOutfits", 0) > 1:
        notes.append(
            f"Entropia contenuta (H={entropy:.2f}, normalizzata {entropy_n:.2f}): "
            "la massa si concentra su pochi outfit."
        )

    # Color dominance
    colors = metrics.get("colorUsage") or []
    if colors:
        top = colors[0]
        if float(top.get("pct") or 0) >= 30:
            notes.append(
                f"Il colore '{top.get('key')}' domina gli outfit ({top.get('pct'):.1f}% degli utilizzi colore)."
            )
        # ignored colors: present in wardrobe but never used
        wardrobe_colors = {
            str(r.get("colore"))
            for r in (metrics.get("itemUsageDetail") or [])
            if r.get("colore")
        }
        used_colors = {str(r.get("key")) for r in colors}
        ignored = sorted(c for c in wardrobe_colors - used_colors if c)
        if ignored:
            sample = ", ".join(f"'{c}'" for c in ignored[:5])
            extra = f" (+{len(ignored) - 5})" if len(ignored) > 5 else ""
            notes.append(f"Colori praticamente ignorati: {sample}{extra}.")

    # Shoes / category skew
    cats = {r["key"]: r for r in (metrics.get("categoryUsage") or [])}
    shoes = cats.get("scarpe")
    if shoes and float(shoes.get("pct") or 0) > 0:
        # Check if one shoe item dominates
        shoe_rows = [
            r
            for r in (metrics.get("itemUsageDetail") or [])
            if r.get("categoria") == "scarpe" and int(r.get("count") or 0) > 0
        ]
        if shoe_rows:
            top_shoe = max(shoe_rows, key=lambda r: int(r.get("count") or 0))
            shoe_total = sum(int(r.get("count") or 0) for r in shoe_rows) or 1
            share = 100.0 * int(top_shoe.get("count") or 0) / shoe_total
            if share >= 40:
                notes.append(
                    f"Le scarpe '{top_shoe.get('nome')}' dominano il ranking "
                    f"({share:.0f}% degli utilizzi scarpe)."
                )

    layers = cats.get("topLayer")
    if layers is not None and int(layers.get("count") or 0) == 0:
        notes.append("Nessun layer utilizzato nelle generazioni del benchmark.")

    if not notes:
        notes.append("Nessuna anomalia rilevante rispetto alle soglie del laboratorio.")

    return notes
