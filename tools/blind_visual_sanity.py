"""
One-off blind visual sanity check: baseline vs enumeration+selection.

Does NOT modify the engine or Engine Lab packages. Reuses existing
run_outfit_core + experiment_context("enumeration_selection") patches.

Output (under lab_out/visual_sanity_blind/):
  - blind_report.md   (Outfit 1 / Outfit 2 only — no A/B labels)
  - answer_key.md     (which side was baseline vs enum+selection)
  - tech_report.md    (score/variety/shoes/coverage + incoherence flags)
  - pairs.json        (raw machine-readable pairs)
"""

from __future__ import annotations

import json
import random
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

OUT_DIR = ROOT / "lab_out" / "visual_sanity_blind"
TEST_USER_ID = "LYVA0KexDIRnIwROWDsuDdTAdEl2"
PLACEHOLDER_IMG = "https://placehold.co/600x800/png?text=MyVogue+Primavera"

# Same 24-item primavera benchmark wardrobe as seed_test_items.py
_BENCHMARK_SPECS: list[tuple[str, str, str, str]] = [
    ("Camicia bianca Oxford", "topBase", "bianco", "elegante"),
    ("Camicia azzurra popeline", "topBase", "azzurro", "elegante"),
    ("T-shirt bianca premium", "topBase", "bianco", "casual"),
    ("Polo beige", "topBase", "beige", "casual"),
    ("T-shirt nera basic", "topBase", "nero", "streetwear"),
    ("Felpa grigio chiaro", "topBase", "grigio", "sportivo"),
    ("Blazer navy leggero", "topLayer", "navy", "elegante"),
    ("Trench beige", "topLayer", "beige", "elegante"),
    ("Giacca denim chiara", "topLayer", "azzurro", "casual"),
    ("Bomber verde oliva", "topLayer", "verde oliva", "streetwear"),
    ("Cardigan grigio", "topLayer", "grigio", "casual"),
    ("Pantalone chino beige", "bottom", "beige", "casual"),
    ("Pantalone nero sartoriale", "bottom", "nero", "elegante"),
    ("Jeans blu dritto", "bottom", "blu", "casual"),
    ("Gonna midi nera", "bottom", "nero", "elegante"),
    ("Pantalone grigio elegante", "bottom", "grigio", "elegante"),
    ("Cargo verde oliva", "bottom", "verde oliva", "streetwear"),
    ("Mocassini cognac", "scarpe", "cognac", "elegante"),
    ("Sneakers bianche minimal", "scarpe", "bianco", "casual"),
    ("Derby nere", "scarpe", "nero", "elegante"),
    ("Sneakers blu", "scarpe", "blu", "streetwear"),
    ("Running grigie", "scarpe", "grigio", "sportivo"),
    ("Vestito nero midi", "pezzoUnico", "nero", "elegante"),
    ("Abito beige leggero", "pezzoUnico", "beige", "casual"),
]

# 20 scenarios: identical A/B inputs within each row; seed/stile vary across rows.
SCENARIOS: list[dict[str, Any]] = [
    {"id": i + 1, "stile": stile, "stagione": "primavera", "seed": f"visual-sanity-{i+1:02d}", "lang": "it"}
    for i, stile in enumerate(
        [
            "casual", "casual", "casual", "casual", "casual",
            "elegante", "elegante", "elegante", "elegante", "elegante",
            "casual", "casual", "casual", "casual", "casual",
            "elegante", "elegante", "elegante", "casual", "elegante",
        ]
    )
]


def _benchmark_items() -> list[dict]:
    items: list[dict] = []
    for i, (nome, categoria, colore, stile) in enumerate(_BENCHMARK_SPECS, start=1):
        doc_id = f"pv_bench_{i:02d}"
        items.append(
            {
                "docId": doc_id,
                "id": doc_id,
                "nome": nome,
                "categoria": categoria,
                "colore": colore,
                "stile": stile,
                "stagione": "primavera",
                "imageUrl": PLACEHOLDER_IMG,
                "userId": TEST_USER_ID,
                "seedTag": "primavera_benchmark_v1",
                "isDirty": False,
            }
        )
    return items


def _try_firestore_items() -> tuple[list[dict], str] | None:
    try:
        from engine_lab.inventory.firestore import FirestoreInventoryLoader

        bundle = FirestoreInventoryLoader(
            TEST_USER_ID, stagione="primavera"
        ).load()
        if not bundle.items:
            return None
        # Prefer benchmark-tagged items if present
        tagged = [it for it in bundle.items if it.get("seedTag") == "primavera_benchmark_v1"]
        items = tagged or bundle.items
        if len(items) < 8:
            return None
        return items, "firestore"
    except Exception:
        return None


def _slot_items(outfit: dict | None) -> list[dict]:
    if not outfit:
        return []
    out: list[dict] = []
    for key in ("pezzoUnico", "top", "bottom", "layer", "shoes"):
        it = outfit.get(key)
        if isinstance(it, dict) and (it.get("id") or it.get("nome")):
            out.append(it)
    return out


def _item_ids(outfit: dict | None) -> list[str]:
    return [str(it.get("id") or it.get("docId") or "") for it in _slot_items(outfit)]


def _shoe_id(outfit: dict | None) -> str | None:
    if not outfit:
        return None
    sh = outfit.get("shoes")
    if isinstance(sh, dict):
        return str(sh.get("id") or sh.get("docId") or "") or None
    return None


def _rebuild_copy(outfit: dict | None, *, stile: str, lang: str) -> tuple[str | None, str | None]:
    """Rebuild reason/description from the actual selected outfit.

    The lab selection patch may swap `selected` without refreshing copy fields.
    """
    if not outfit:
        return None, None
    import main as m

    reason = m._build_styling_reason(
        {
            "pezzoUnico": outfit.get("pezzoUnico"),
            "top": outfit.get("top"),
            "bottom": outfit.get("bottom"),
            "layer": outfit.get("layer"),
            "shoes": outfit.get("shoes"),
        },
        target_style=stile,
        lang=lang,
    )
    descr_parts = []
    if outfit.get("pezzoUnico"):
        p = outfit["pezzoUnico"]
        descr_parts.append(f"pezzo unico: {p['nome']} {m.normalize_color(p.get('colore'))}")
    else:
        if outfit.get("top"):
            t = outfit["top"]
            descr_parts.append(f"top: {t['nome']} {m.normalize_color(t.get('colore'))}")
        if outfit.get("bottom"):
            b = outfit["bottom"]
            descr_parts.append(f"bottom: {b['nome']} {m.normalize_color(b.get('colore'))}")
    if outfit.get("layer"):
        l = outfit["layer"]
        descr_parts.append(f"strato: {l['nome']} {m.normalize_color(l.get('colore'))}")
    if outfit.get("shoes"):
        s = outfit["shoes"]
        descr_parts.append(f"scarpe: {s['nome']} {m.normalize_color(s.get('colore'))}")
    description = m.fallback_description(descr_parts, lang)
    return reason, description


def _extract(result, *, stile: str, lang: str) -> dict[str, Any]:
    outfit = result.selected if result.ok else None
    reason, description = _rebuild_copy(outfit, stile=stile, lang=lang)
    return {
        "ok": bool(result.ok),
        "error": result.error,
        "score": float(result.selected_score) if result.selected_score is not None else None,
        "stylingReason": reason or result.styling_reason,
        "description": description or result.description,
        "selection": dict(result.selection or {}),
        "breakdown": dict(result.breakdown or {}) if result.breakdown else None,
        "outfit": outfit,
        "itemIds": _item_ids(outfit),
        "shoeId": _shoe_id(outfit),
        "colors": [str(it.get("colore") or "") for it in _slot_items(outfit)],
    }


def _run_baseline(items: list[dict], scenario: dict) -> dict[str, Any]:
    import engine_lab.engines.outfit_core as oc

    result = oc.run_outfit_core(
        items,
        stile=scenario["stile"],
        stagione=scenario["stagione"],
        seed=scenario["seed"],
        lang=scenario["lang"],
        mode="top_k",
    )
    return _extract(result, stile=scenario["stile"], lang=scenario["lang"])


def _run_enum_selection(items: list[dict], scenario: dict) -> dict[str, Any]:
    import engine_lab.engines.outfit_core as oc
    from engine_lab.experiments.patches import experiment_context

    with experiment_context("enumeration_selection"):
        result = oc.run_outfit_core(
            items,
            stile=scenario["stile"],
            stagione=scenario["stagione"],
            seed=scenario["seed"],
            lang=scenario["lang"],
            mode="top_k",
        )
    return _extract(result, stile=scenario["stile"], lang=scenario["lang"])


def _incoherence_flags(outfit: dict | None) -> list[str]:
    if not outfit:
        return ["missing_outfit"]
    import main as m

    flags: list[str] = []
    slots = _slot_items(outfit)
    if not any(outfit.get(k) for k in ("pezzoUnico", "top")):
        flags.append("no_top_or_piece")
    if not outfit.get("pezzoUnico") and not outfit.get("bottom"):
        flags.append("no_bottom")
    if not outfit.get("shoes"):
        flags.append("no_shoes")

    pairs = []
    if outfit.get("pezzoUnico") and outfit.get("shoes"):
        pairs.append(("piece", "shoes", outfit["pezzoUnico"], outfit["shoes"]))
    if outfit.get("top") and outfit.get("bottom"):
        pairs.append(("top", "bottom", outfit["top"], outfit["bottom"]))
    if outfit.get("bottom") and outfit.get("shoes"):
        pairs.append(("bottom", "shoes", outfit["bottom"], outfit["shoes"]))
    if outfit.get("top") and outfit.get("layer"):
        pairs.append(("top", "layer", outfit["top"], outfit["layer"]))
    if outfit.get("bottom") and outfit.get("layer"):
        pairs.append(("bottom", "layer", outfit["bottom"], outfit["layer"]))

    for a, b, ia, ib in pairs:
        c1 = m._color_for_compat(ia)
        c2 = m._color_for_compat(ib)
        if not m.are_compatible(c1, c2):
            flags.append(f"incompatible_colors:{a}-{b}({c1}/{c2})")
    return flags


def _fmt_piece(it: dict | None, label: str) -> list[str]:
    if not it:
        return []
    nome = it.get("nome") or "?"
    colore = it.get("colore") or "?"
    stile = it.get("stile") or "?"
    img = it.get("imageUrl") or PLACEHOLDER_IMG
    return [
        f"- **{label}:** {nome} — colore `{colore}`, stile `{stile}`",
        f"  - ![{nome}]({img})",
    ]


def _fmt_outfit_block(label: str, data: dict[str, Any]) -> str:
    lines = [f"### {label}", ""]
    if not data.get("ok"):
        lines.append(f"*Generazione fallita:* `{data.get('error')}`")
        lines.append("")
        return "\n".join(lines)

    outfit = data.get("outfit") or {}
    lines.append("**Capi**")
    for key, lab in (
        ("pezzoUnico", "Pezzo unico"),
        ("top", "Top"),
        ("bottom", "Bottom"),
        ("layer", "Layer"),
        ("shoes", "Scarpe"),
    ):
        lines.extend(_fmt_piece(outfit.get(key), lab))
    lines.append("")
    colors = ", ".join(data.get("colors") or []) or "—"
    score = data.get("score")
    score_s = f"{score:.3f}" if isinstance(score, (int, float)) else "—"
    lines.append(f"- **Colori:** {colors}")
    lines.append(f"- **Score:** {score_s}")
    reason = data.get("stylingReason") or "—"
    lines.append(f"- **Motivazione:** {reason}")
    if data.get("description"):
        lines.append(f"- **Descrizione:** {data['description']}")
    lines.append("")
    return "\n".join(lines)


def _unique_ratio(ids: list[str | None]) -> float:
    clean = [x for x in ids if x]
    if not clean:
        return 0.0
    return len(set(clean)) / len(clean)


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    loaded = _try_firestore_items()
    if loaded:
        items, source = loaded
    else:
        items, source = _benchmark_items(), "benchmark_seed_specs"

    by_id = {str(it.get("id") or it.get("docId")): it for it in items}

    pairs: list[dict[str, Any]] = []
    answer_lines = [
        "# Answer key — blind visual sanity",
        "",
        "Correspondeza Outfit 1 / Outfit 2 ↔ algoritmo.",
        "",
        f"- Inventory source: `{source}`",
        f"- Items: **{len(items)}**",
        f"- Generated: {datetime.now(timezone.utc).isoformat()}",
        "",
    ]
    blind_lines = [
        "# Blind visual sanity check",
        "",
        "Per ogni scenario confronta **Outfit 1** e **Outfit 2** e annota quale preferisci.",
        "Il report non indica quale algoritmo ha prodotto quale outfit.",
        "",
        f"- Armadio: `{source}` ({len(items)} capi, stagione `primavera`)",
        f"- Scenari: **{len(SCENARIOS)}**",
        f"- Motore: Outfit (baseline vs enumeration+selection via lab patch, senza modifiche permanenti)",
        "",
        "---",
        "",
    ]

    shuffle_rng = random.Random("blind-order-v1")

    for sc in SCENARIOS:
        baseline = _run_baseline(items, sc)
        enum_sel = _run_enum_selection(items, sc)

        # Attach imageUrl from inventory if slimmed away
        for side in (baseline, enum_sel):
            outfit = side.get("outfit") or {}
            for key in ("pezzoUnico", "top", "bottom", "layer", "shoes"):
                it = outfit.get(key)
                if isinstance(it, dict) and not it.get("imageUrl"):
                    src = by_id.get(str(it.get("id") or ""))
                    if src and src.get("imageUrl"):
                        it["imageUrl"] = src["imageUrl"]

        order = ["baseline", "enumeration_selection"]
        shuffle_rng.shuffle(order)
        outfit_1 = baseline if order[0] == "baseline" else enum_sel
        outfit_2 = baseline if order[1] == "baseline" else enum_sel

        pair = {
            "scenarioId": sc["id"],
            "request": {
                "stile": sc["stile"],
                "stagione": sc["stagione"],
                "seed": sc["seed"],
                "lang": sc["lang"],
                "occasion": sc["stile"],
                "meteo": "n/a",
            },
            "order": order,
            "baseline": baseline,
            "enumeration_selection": enum_sel,
            "outfit1_algo": order[0],
            "outfit2_algo": order[1],
            "flags": {
                "baseline": _incoherence_flags(baseline.get("outfit")),
                "enumeration_selection": _incoherence_flags(enum_sel.get("outfit")),
            },
        }
        pairs.append(pair)

        blind_lines.append(f"## Scenario {sc['id']}")
        blind_lines.append("")
        blind_lines.append(
            f"*Contesto (identico per entrambe):* stile `{sc['stile']}`, "
            f"stagione `{sc['stagione']}`, seed `{sc['seed']}`"
        )
        blind_lines.append("")
        blind_lines.append(_fmt_outfit_block("Outfit 1", outfit_1))
        blind_lines.append(_fmt_outfit_block("Outfit 2", outfit_2))
        blind_lines.append("---")
        blind_lines.append("")

        answer_lines.append(f"## Scenario {sc['id']}")
        answer_lines.append("")
        answer_lines.append(f"- Outfit 1 = **{order[0]}**")
        answer_lines.append(f"- Outfit 2 = **{order[1]}**")
        answer_lines.append("")

    # --- tech report ---
    base_scores = [p["baseline"]["score"] for p in pairs if p["baseline"]["score"] is not None]
    enum_scores = [
        p["enumeration_selection"]["score"]
        for p in pairs
        if p["enumeration_selection"]["score"] is not None
    ]
    score_deltas = []
    for p in pairs:
        b, e = p["baseline"]["score"], p["enumeration_selection"]["score"]
        if b is not None and e is not None:
            score_deltas.append(e - b)

    base_shoes = [p["baseline"]["shoeId"] for p in pairs]
    enum_shoes = [p["enumeration_selection"]["shoeId"] for p in pairs]
    base_ids = [iid for p in pairs for iid in p["baseline"]["itemIds"]]
    enum_ids = [iid for p in pairs for iid in p["enumeration_selection"]["itemIds"]]

    base_sigs = ["|".join(p["baseline"]["itemIds"]) for p in pairs if p["baseline"]["ok"]]
    enum_sigs = [
        "|".join(p["enumeration_selection"]["itemIds"])
        for p in pairs
        if p["enumeration_selection"]["ok"]
    ]

    wardrobe_ids = {str(it.get("id") or it.get("docId")) for it in items}
    shoe_pool = {
        str(it.get("id") or it.get("docId"))
        for it in items
        if it.get("categoria") == "scarpe"
    }

    base_cov = len(set(base_ids) & wardrobe_ids) / max(1, len(wardrobe_ids))
    enum_cov = len(set(enum_ids) & wardrobe_ids) / max(1, len(wardrobe_ids))
    base_shoe_cov = len(set(x for x in base_shoes if x) & shoe_pool) / max(1, len(shoe_pool))
    enum_shoe_cov = len(set(x for x in enum_shoes if x) & shoe_pool) / max(1, len(shoe_pool))

    regressions: list[str] = []
    incoherent: list[str] = []
    for p in pairs:
        sid = p["scenarioId"]
        b_flags = p["flags"]["baseline"]
        e_flags = p["flags"]["enumeration_selection"]
        if e_flags and not b_flags:
            regressions.append(
                f"Scenario {sid}: enum+selection ha flag incoerenza {e_flags} "
                f"(baseline pulito)"
            )
        if e_flags:
            incoherent.append(f"Scenario {sid} [enumeration_selection]: {e_flags}")
        if b_flags:
            incoherent.append(f"Scenario {sid} [baseline]: {b_flags}")
        b_sc, e_sc = p["baseline"]["score"], p["enumeration_selection"]["score"]
        if b_sc is not None and e_sc is not None and (e_sc - b_sc) < -1.5:
            regressions.append(
                f"Scenario {sid}: score enum+selection {e_sc:.3f} vs baseline {b_sc:.3f} "
                f"(Δ={e_sc - b_sc:.3f})"
            )
        if p["baseline"]["ok"] and not p["enumeration_selection"]["ok"]:
            regressions.append(
                f"Scenario {sid}: enum+selection fallita ({p['enumeration_selection']['error']}) "
                f"mentre baseline ok"
            )

    def _mean(xs: list[float]) -> float | None:
        return sum(xs) / len(xs) if xs else None

    tech = [
        "# Technical report — blind visual sanity",
        "",
        f"- Generated: {datetime.now(timezone.utc).isoformat()}",
        f"- Inventory: `{source}` ({len(items)} items)",
        f"- Scenarios: {len(pairs)}",
        "",
        "## Score",
        "",
        f"- Baseline mean score: {_mean(base_scores):.3f}" if base_scores else "- Baseline mean score: n/a",
        f"- Enum+selection mean score: {_mean(enum_scores):.3f}" if enum_scores else "- Enum+selection mean score: n/a",
        (
            f"- Mean Δ (enum − baseline): {_mean(score_deltas):.3f}"
            if score_deltas
            else "- Mean Δ: n/a"
        ),
        (
            f"- Δ min / max: {min(score_deltas):.3f} / {max(score_deltas):.3f}"
            if score_deltas
            else ""
        ),
        "",
        "## Varietà outfit (firma capi)",
        "",
        f"- Baseline unique outfits: {len(set(base_sigs))} / {len(base_sigs)} "
        f"(ratio {_unique_ratio(base_sigs):.2f})",
        f"- Enum+selection unique outfits: {len(set(enum_sigs))} / {len(enum_sigs)} "
        f"(ratio {_unique_ratio(enum_sigs):.2f})",
        "",
        "## Utilizzo scarpe",
        "",
        f"- Baseline unique shoes used: {len(set(x for x in base_shoes if x))} "
        f"(coverage pool {base_shoe_cov:.0%})",
        f"- Enum+selection unique shoes used: {len(set(x for x in enum_shoes if x))} "
        f"(coverage pool {enum_shoe_cov:.0%})",
        f"- Baseline shoe counts: {dict(Counter(x for x in base_shoes if x))}",
        f"- Enum+selection shoe counts: {dict(Counter(x for x in enum_shoes if x))}",
        "",
        "## Copertura guardaroba",
        "",
        f"- Baseline distinct items / wardrobe: {len(set(base_ids))} / {len(wardrobe_ids)} "
        f"({base_cov:.0%})",
        f"- Enum+selection distinct items / wardrobe: {len(set(enum_ids))} / {len(wardrobe_ids)} "
        f"({enum_cov:.0%})",
        "",
        "## Outfit palesemente incoerenti",
        "",
    ]
    if incoherent:
        tech.extend(f"- {line}" for line in incoherent)
    else:
        tech.append("- Nessuno rilevato dalle regole di compatibilità colore / slot obbligatori.")
    tech.extend(["", "## Regressioni rilevate", ""])
    if regressions:
        tech.extend(f"- {line}" for line in regressions)
    else:
        tech.append("- Nessuna regressione automatica rilevata (soglia Δ score < −1.5 o fallimento solo enum).")
    tech.extend(
        [
            "",
            "## Per-scenario score Δ",
            "",
            "| Scenario | Stile | Baseline | Enum+sel | Δ |",
            "|---:|---|---:|---:|---:|",
        ]
    )
    for p in pairs:
        b, e = p["baseline"]["score"], p["enumeration_selection"]["score"]
        b_s = f"{b:.3f}" if b is not None else "—"
        e_s = f"{e:.3f}" if e is not None else "—"
        d_s = f"{e - b:.3f}" if b is not None and e is not None else "—"
        tech.append(
            f"| {p['scenarioId']} | {p['request']['stile']} | {b_s} | {e_s} | {d_s} |"
        )
    tech.append("")

    (OUT_DIR / "blind_report.md").write_text("\n".join(blind_lines), encoding="utf-8")
    (OUT_DIR / "answer_key.md").write_text("\n".join(answer_lines), encoding="utf-8")
    (OUT_DIR / "tech_report.md").write_text("\n".join(tech), encoding="utf-8")

    # JSON: keep outfits serializable
    def _json_safe(obj: Any) -> Any:
        if isinstance(obj, dict):
            return {k: _json_safe(v) for k, v in obj.items()}
        if isinstance(obj, list):
            return [_json_safe(v) for v in obj]
        if isinstance(obj, (str, int, float, bool)) or obj is None:
            return obj
        return str(obj)

    payload = {
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "inventorySource": source,
        "itemCount": len(items),
        "userId": TEST_USER_ID,
        "pairs": _json_safe(pairs),
    }
    (OUT_DIR / "pairs.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print(f"Wrote reports to {OUT_DIR}")
    print(f"  inventory={source} items={len(items)} scenarios={len(pairs)}")
    if base_scores and enum_scores:
        print(
            f"  mean_score baseline={_mean(base_scores):.3f} "
            f"enum+sel={_mean(enum_scores):.3f} "
            f"delta={_mean(score_deltas):.3f}"
        )
    print(
        f"  unique_outfits baseline={len(set(base_sigs))}/{len(base_sigs)} "
        f"enum+sel={len(set(enum_sigs))}/{len(enum_sigs)}"
    )
    print(
        f"  unique_shoes baseline={len(set(x for x in base_shoes if x))} "
        f"enum+sel={len(set(x for x in enum_shoes if x))}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
