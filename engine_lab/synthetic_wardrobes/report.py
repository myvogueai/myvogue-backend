"""Markdown / JSON reports for Synthetic Wardrobes benchmark."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from engine_lab.synthetic_wardrobes.metrics import CATEGORY_LABELS, METRIC_DEFINITIONS
from engine_lab.synthetic_wardrobes.recommendations import build_recommendations


def _pct(x: float | None) -> str:
    if x is None:
        return "—"
    return f"{float(x):.1f}%"


def _bar(count: int, max_count: int, width: int = 12) -> str:
    if max_count <= 0 or count <= 0:
        return ""
    n = max(1, round(width * count / max_count))
    return "█" * n


def _fmt_item_row(row: dict[str, Any], *, with_pct: bool = True) -> str:
    pct = f" ({row.get('usagePct')}%)" if with_pct else ""
    color = f", {row.get('colore')}" if row.get("colore") else ""
    return (
        f"`{row.get('id')}` — {row.get('nome')} "
        f"({row.get('categoriaLabel') or row.get('categoria')}{color}) "
        f"× **{row.get('count')}**{pct}"
    )


def build_usage_heatmap_md(metrics: dict[str, Any]) -> list[str]:
    """Textual Markdown heatmap of item usage by category."""
    detail = list(metrics.get("itemUsageDetail") or [])
    if not detail:
        return ["_n/a_"]

    max_count = max(int(r.get("count") or 0) for r in detail) or 1
    order = ["scarpe", "bottom", "topBase", "topLayer", "pezzoUnico"]
    by_cat: dict[str, list[dict[str, Any]]] = {k: [] for k in order}
    for row in detail:
        cat = str(row.get("categoria") or "")
        by_cat.setdefault(cat, []).append(row)

    lines: list[str] = []
    for cat in order + [c for c in by_cat if c not in order]:
        rows = by_cat.get(cat) or []
        if not rows:
            continue
        rows = sorted(rows, key=lambda r: (-int(r.get("count") or 0), str(r.get("nome") or "")))
        label = CATEGORY_LABELS.get(cat, cat)
        lines.append(f"### {label}")
        lines.append("")
        lines.append("```")
        for row in rows:
            cnt = int(row.get("count") or 0)
            bar = _bar(cnt, max_count)
            name = row.get("nome") or row.get("id")
            lines.append(f"{bar:<12} {name} ({cnt})")
        lines.append("```")
        lines.append("")
    return lines


def write_wardrobe_report_md(path: Path, result: dict[str, Any]) -> None:
    m = result.get("metrics") or {}
    recs = build_recommendations(m)
    dup = m.get("duplicates") or {}
    defs = m.get("metricDefinitions") or METRIC_DEFINITIONS

    coverage = m.get("coveragePct", m.get("wardrobeCoveragePct"))
    variety = m.get("varietyScore")
    variety_label = m.get("varietyLabel")
    gini = m.get("giniIndex")
    entropy = m.get("entropy")
    entropy_n = m.get("entropyNormalized")
    dup_rate = dup.get("duplicateRatePct", dup.get("identicalRatePct"))

    lines: list[str] = [
        f"# Synthetic Wardrobe — {m.get('wardrobeName') or result.get('wardrobeId')}",
        "",
        f"- Wardrobe id: `{result.get('wardrobeId')}`",
        f"- Created: `{result.get('createdAt')}`",
        f"- Generations: **{result.get('generationCount')}**",
        f"- Config: `{json.dumps(result.get('config') or {}, ensure_ascii=False)}`",
        "",
        "# Executive Summary",
        "",
        f"- **Coverage**: {_pct(coverage)} "
        f"({m.get('neverUsedCount', 0)} never used / {m.get('itemCount')} items)",
        f"- **Variety**: {variety}/100 ({variety_label}) "
        f"[legacy index={m.get('varietyIndex')}]",
        f"- **Gini**: {gini} (0=uniforme, 1=pochi capi dominano)",
        f"- **Entropy**: {entropy} (normalizzata={entropy_n})",
        f"- **Duplicate rate**: {_pct(dup_rate)} "
        f"(identici={dup.get('identicalCount')}; "
        f"coppie quasi-identiche={dup.get('nearIdenticalPairCount')})",
        "",
        "# Outfit Statistics",
        "",
        f"| Metrica | Valore |",
        f"|---|---:|",
        f"| Theoretical combinations | {m.get('theoreticalCombinations', m.get('theoreticalPossible'))} |",
        f"| Valid combinations | {m.get('validCombinations', m.get('validOutfits'))} |",
        f"| Failed generations | {m.get('failedGenerations')} |",
        f"| Displayed outfits | {m.get('displayedOutfits', m.get('shownOutfits'))} |",
        f"| Unique outfits | {m.get('uniqueOutfits')} |",
        f"| Coverage % | {_pct(coverage)} |",
        f"| Variety Score (0–100) | {variety} ({variety_label}) |",
        f"| Repetition index | {m.get('repetitionIndex')} |",
        f"| Mean score | {m.get('meanScore')} |",
        "",
        "## Come si calcolano le metriche",
        "",
    ]
    for key, desc in defs.items():
        lines.append(f"- **{key}**: {desc}")

    lines.extend(["", "## Generazioni per tipo", ""])
    for k, v in (m.get("generationsByKind") or {}).items():
        lines.append(f"- `{k}`: {v}")

    td = m.get("theoreticalDetail") or {}
    lines.extend(
        [
            "",
            "## Dettaglio teorico",
            "",
            f"- Separates combos: {td.get('separatesCombos')}",
            f"- PezzoUnico combos: {td.get('pezzoUnicoCombos')}",
            f"- Category counts (filtered): `{td.get('categoryCounts')}`",
            "",
            "# Category Usage",
            "",
            "| Category | Count | % |",
            "|---|---:|---:|",
        ]
    )
    for row in m.get("categoryUsage") or []:
        lines.append(
            f"| {row.get('label') or row.get('key')} | {row.get('count')} | {_pct(row.get('pct'))} |"
        )

    lines.extend(["", "# Color Usage", "", "| Color | Count | % |", "|---|---:|---:|"])
    for row in m.get("colorUsage") or []:
        lines.append(f"| {row.get('key')} | {row.get('count')} | {_pct(row.get('pct'))} |")
    if not (m.get("colorUsage") or []):
        lines.append("| — | — | — |")

    lines.extend(["", "# Season Usage", "", "| Season | Count | % |", "|---|---:|---:|"])
    for row in m.get("seasonUsage") or []:
        lines.append(f"| {row.get('key')} | {row.get('count')} | {_pct(row.get('pct'))} |")
    if not (m.get("seasonUsage") or []):
        lines.append("| — | — | — |")

    lines.extend(["", "# Style Usage", "", "| Style | Count | % |", "|---|---:|---:|"])
    for row in m.get("styleUsage") or []:
        lines.append(f"| {row.get('key')} | {row.get('count')} | {_pct(row.get('pct'))} |")
    if not (m.get("styleUsage") or []):
        lines.append("| — | — | — |")

    lines.extend(["", "# Most Used Items", "", "TOP 10 MOST USED", ""])
    most = m.get("top10MostUsed") or []
    if most:
        for i, row in enumerate(most, start=1):
            lines.append(f"{i}. {_fmt_item_row(row)}")
    else:
        lines.append("_n/a_")

    lines.extend(["", "# Least Used Items", "", "TOP 10 LEAST USED", ""])
    least = m.get("top10LeastUsed") or []
    if least:
        for i, row in enumerate(least, start=1):
            lines.append(f"{i}. {_fmt_item_row(row)}")
    else:
        lines.append("_n/a_")

    lines.extend(
        [
            "",
            "# Never Used Items",
            "",
            f"Numero: **{m.get('neverUsedCount', 0)}**",
            "",
            "| Id | Nome | Categoria | Colore | Motivo (euristica) |",
            "|---|---|---|---|---|",
        ]
    )
    never = m.get("neverUsedItems") or []
    if never:
        for row in never:
            lines.append(
                f"| `{row.get('id')}` | {row.get('nome')} | "
                f"{row.get('categoriaLabel') or row.get('categoria')} | "
                f"{row.get('colore')} | {row.get('reason') or '—'} |"
            )
    else:
        lines.append("| — | Tutti i capi usati almeno una volta | — | — | — |")

    lines.extend(
        [
            "",
            "# Duplicate Analysis",
            "",
            f"- Outfit identici (count): **{dup.get('identicalCount')}** "
            f"({_pct(dup.get('identicalRatePct'))})",
            f"- Outfit quasi identici — coppie con overlap ≥75%: "
            f"**{dup.get('nearIdenticalPairCount')}** "
            f"({_pct(dup.get('nearIdenticalPairRatePct'))} delle coppie possibili)",
            f"- Soglia near-identical: **{dup.get('nearIdenticalThreshold', 0.75)}**",
            "",
        ]
    )
    examples = dup.get("nearIdenticalExamples") or []
    if examples:
        lines.append("Esempi near-identical:")
        lines.append("")
        for ex in examples:
            lines.append(
                f"- pair ({ex.get('i')}, {ex.get('j')}): overlap {ex.get('overlapPct')}% "
                f"— shared `{ex.get('sharedItems')}`"
            )
        lines.append("")

    lines.extend(["# Usage Heatmap", ""])
    lines.extend(build_usage_heatmap_md(m))

    lines.extend(["# Recommendations", ""])
    for note in recs:
        lines.append(f"- {note}")
    lines.append("")

    path.write_text("\n".join(lines), encoding="utf-8")


def write_aggregate_report_md(path: Path, summary: dict[str, Any]) -> None:
    lines = [
        "# Synthetic Wardrobes — Aggregate report",
        "",
        f"- Created: `{summary.get('createdAt')}`",
        f"- Out: `{summary.get('outDir')}`",
        f"- Wardrobes: {', '.join(f'`{w}`' for w in (summary.get('wardrobes') or []))}",
        "",
        "# Executive Summary",
        "",
        "| Wardrobe | Items | Theoretical | Valid | Displayed | Unique | Coverage | Variety | Gini | Entropy | Dup% |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in summary.get("results") or []:
        m = row.get("metrics") or {}
        dup = m.get("duplicates") or {}
        variety = m.get("varietyScore")
        label = m.get("varietyLabel")
        lines.append(
            f"| {m.get('wardrobeName') or row.get('wardrobeId')} "
            f"| {m.get('itemCount')} "
            f"| {m.get('theoreticalCombinations', m.get('theoreticalPossible'))} "
            f"| {m.get('validCombinations', m.get('validOutfits'))} "
            f"| {m.get('displayedOutfits', m.get('shownOutfits'))} "
            f"| {m.get('uniqueOutfits')} "
            f"| {_pct(m.get('coveragePct', m.get('wardrobeCoveragePct')))} "
            f"| {variety}/100 ({label}) "
            f"| {m.get('giniIndex')} "
            f"| {m.get('entropy')} "
            f"| {_pct(dup.get('duplicateRatePct'))} |"
        )

    lines.extend(
        [
            "",
            "## Metric glossary",
            "",
            "- **Theoretical combinations**: upper bound color-compatible combos (no engine call).",
            "- **Valid combinations**: successful generations (ok=true).",
            "- **Displayed outfits**: generations with a parseable outfit signature.",
            "- **Coverage %**: used items / wardrobe size × 100.",
            "- **Variety Score**: unique/displayed × 100 (Basso/Medio/Alto).",
            "- **Gini**: inequality of item usage (0=even, 1=skewed).",
            "- **Entropy**: Shannon entropy of outfit-signature distribution.",
            "- **Dup%**: identical outfit rate among displayed.",
            "",
            "# Recommendations (per wardrobe)",
            "",
        ]
    )
    for row in summary.get("results") or []:
        m = row.get("metrics") or {}
        name = m.get("wardrobeName") or row.get("wardrobeId")
        lines.append(f"## {name}")
        lines.append("")
        for note in build_recommendations(m):
            lines.append(f"- {note}")
        lines.append("")

    lines.append("# Detail links")
    lines.append("")
    for row in summary.get("results") or []:
        lines.append(f"- Markdown: `{row.get('reportMd')}`")
        if row.get("reportHtml"):
            lines.append(f"- HTML: `{row.get('reportHtml')}`")
    if summary.get("aggregateHtml"):
        lines.append(f"- Aggregate HTML: `{summary.get('aggregateHtml')}`")
    lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def write_reports(out_dir: Path, payload: dict[str, Any], *, aggregate: bool = False) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    if aggregate:
        enriched = {
            **payload,
            "results": [
                {
                    **row,
                    "recommendations": build_recommendations(row.get("metrics") or {}),
                }
                for row in (payload.get("results") or [])
            ],
        }
        (out_dir / "aggregate_report.json").write_text(
            json.dumps(enriched, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        write_aggregate_report_md(out_dir / "aggregate_report.md", enriched)
        return

    # Attach recommendations into JSON for HTML / consumers
    m = payload.get("metrics") or {}
    payload = {
        **payload,
        "recommendations": build_recommendations(m),
    }
    (out_dir / "report.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    write_wardrobe_report_md(out_dir / "report.md", payload)
