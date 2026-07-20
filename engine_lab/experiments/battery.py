"""Run baseline + single-factor experiments and compare KPIs."""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from engine_lab.experiments.kpis import delta, extract_kpis
from engine_lab.experiments.patches import EXPERIMENT_META, experiment_context

EXPERIMENT_IDS = (
    "baseline",
    "enumeration",
    "scoring",
    "selection",
    "recent_ids",
    "enumeration_selection",
)

# Primary metrics for the comparison table (lower is better unless noted)
COMPARE_KEYS = (
    ("meanTopShoeShare", "Share scarpa top (↓ meglio)", True, "rate"),
    ("overusedShoeUsers", "% utenti scarpe overused (↓)", True, "rate"),
    ("meanTopSignatureShare", "Share signature top (↓)", True, "rate"),
    ("repetitiveUsers", "% utenti outfit ripetitivi (↓)", True, "rate"),
    ("meanVarietyRatio", "Varietà unique/activeDays (↑)", False, "rate"),
    ("lowVarietyUsers", "% utenti bassa varietà (↓)", True, "rate"),
    ("failRate", "Fail rate run (↓)", True, "rate"),
    ("churnRate", "Churn rate (↓)", True, "rate"),
    ("meanSatisfaction", "Soddisfazione media (↑)", False, "rate"),
    ("retentionD30", "Retention D30 (↑)", False, "rate"),
    ("scoreMean", "Score selected mean (↑ qualità)", False, "score"),
    ("scoreP10", "Score selected p10 (↑)", False, "score"),
    ("scoreP50", "Score selected p50 (↑)", False, "score"),
    ("scoreP90", "Score selected p90 (↑)", False, "score"),
    ("acceptedScoreMean", "Score accepted mean (↑)", False, "score"),
    ("acceptedScoreP50", "Score accepted p50 (↑)", False, "score"),
)


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


def _fmt(v: Any, kind: str = "rate") -> str:
    if v is None:
        return "—"
    if isinstance(v, float):
        if kind == "score":
            return f"{v:.3f}"
        if abs(v) <= 1:
            return f"{v:.1%}"
        return f"{v:.4f}"
    return str(v)


def _fmt_delta(v: float | None, kind: str) -> str:
    if v is None:
        return "—"
    if kind == "score":
        return f"{v:+.3f}"
    return f"{v * 100:+.1f}pp"


def build_comparison_table(
    results: dict[str, dict[str, Any]],
    *,
    baseline_id: str = "baseline",
) -> str:
    exp_order = [eid for eid in EXPERIMENT_IDS if eid in results]
    # include any unexpected ids
    for eid in results:
        if eid not in exp_order:
            exp_order.append(eid)

    base = results[baseline_id]["kpis"]
    others = [eid for eid in exp_order if eid != baseline_id]
    headers = ["Metrica", "Baseline"] + [
        EXPERIMENT_META.get(eid, {}).get("factor", eid) for eid in others
    ]
    lines = [
        "# Experiment battery — confronto KPI",
        "",
        f"- Created: `{_utcnow()}`",
        f"- Users × days × seed: **{base.get('users')} × {base.get('days')} × {base.get('seed')}**",
        "",
        "Patch lab-only (monkeypatch); nessun fix permanente al motore.",
        "",
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(["---"] * len(headers)) + " |",
    ]

    for key, label, lower_better, kind in COMPARE_KEYS:
        row = [label, _fmt(base.get(key), kind)]
        for eid in others:
            k = results[eid]["kpis"]
            d = delta(base, k, key)
            cell = _fmt(k.get(key), kind)
            if d is not None:
                thresh = 0.15 if kind == "score" else 0.01
                if lower_better:
                    arrow = " ✓" if d < -thresh else (" ✗" if d > thresh else "")
                else:
                    arrow = " ✓" if d > thresh else (" ✗" if d < -thresh else "")
                cell += f" ({_fmt_delta(d, kind)}{arrow})"
            row.append(cell)
        lines.append("| " + " | ".join(row) + " |")

    lines += ["", "## Legenda patch", ""]
    for eid in exp_order:
        meta = EXPERIMENT_META.get(eid) or {"factor": eid, "change": ""}
        lines.append(f"- **{eid}** (`{meta['factor']}`): {meta['change']}")

    lines += ["", "## Qualità score (selected)", ""]
    for eid in exp_order:
        sd = results[eid]["kpis"].get("selectedScore") or {}
        ad = results[eid]["kpis"].get("acceptedScore") or {}
        lines.append(
            f"- **{eid}**: selected n={sd.get('n')} mean={sd.get('mean')} "
            f"p10={sd.get('p10')} p50={sd.get('p50')} p90={sd.get('p90')} | "
            f"accepted n={ad.get('n')} mean={ad.get('mean')} p50={ad.get('p50')}"
        )

    if baseline_id in results and others:
        lines += ["", "## Delta vs baseline (sintesi)", ""]
        for eid in others:
            k = results[eid]["kpis"]
            lines.append(
                f"- **{eid}**: Δ variety={_fmt_delta(delta(base, k, 'meanVarietyRatio'), 'rate')}, "
                f"Δ shoeShare={_fmt_delta(delta(base, k, 'meanTopShoeShare'), 'rate')}, "
                f"Δ repetitive={_fmt_delta(delta(base, k, 'repetitiveUsers'), 'rate')}, "
                f"Δ scoreMean={_fmt_delta(delta(base, k, 'scoreMean'), 'score')}, "
                f"Δ fail={_fmt_delta(delta(base, k, 'failRate'), 'rate')}, "
                f"Δ churn={_fmt_delta(delta(base, k, 'churnRate'), 'rate')}"
            )

    lines += ["", "## Fail errors per esperimento", ""]
    for eid in exp_order:
        fe = results[eid]["kpis"].get("failErrors") or {}
        lines.append(
            f"- **{eid}**: `{fe}` (failRate={_fmt(results[eid]['kpis'].get('failRate'))})"
        )

    lines.append("")
    return "\n".join(lines)


def run_experiment_battery(
    *,
    users: int = 30,
    days: int = 90,
    seed: int = 42,
    out_dir: str | Path = "lab_out/experiments_30x90",
    experiments: tuple[str, ...] | None = None,
) -> dict[str, Any]:
    from engine_lab.usersim.runner import run_usersim

    out_root = Path(out_dir)
    out_root.mkdir(parents=True, exist_ok=True)
    exp_ids = tuple(experiments) if experiments else EXPERIMENT_IDS
    results: dict[str, dict[str, Any]] = {}
    t0 = time.perf_counter()

    for eid in exp_ids:
        exp_out = out_root / eid
        print(f"[experiments] running {eid} → {exp_out} ...", flush=True)
        with experiment_context(eid) as meta:
            summary = run_usersim(users=users, days=days, seed=seed, out_dir=exp_out)
        kpis = extract_kpis(exp_out)
        results[eid] = {
            "meta": meta,
            "summary": {
                "ok": summary.get("ok"),
                "elapsedSec": summary.get("elapsedSec"),
                "churnedUsers": summary.get("churnedUsers"),
                "meanSatisfaction": summary.get("meanSatisfaction"),
            },
            "kpis": kpis,
            "outDir": str(exp_out.resolve()),
        }
        (exp_out / "experiment_meta.json").write_text(
            json.dumps({"id": eid, **meta, "kpis": kpis}, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        print(
            f"[experiments] {eid} done: shoeShare={kpis.get('meanTopShoeShare')} "
            f"variety={kpis.get('meanVarietyRatio')} scoreMean={kpis.get('scoreMean')} "
            f"churn={kpis.get('churnRate')} fail={kpis.get('failRate')}",
            flush=True,
        )

    table_md = build_comparison_table(results)
    (out_root / "comparison.md").write_text(table_md, encoding="utf-8")

    matrix = {
        "schemaVersion": "usersim.experiments.v1",
        "createdAt": _utcnow(),
        "users": users,
        "days": days,
        "seed": seed,
        "elapsedSec": round(time.perf_counter() - t0, 3),
        "experiments": {
            eid: {
                "meta": results[eid]["meta"],
                "kpis": results[eid]["kpis"],
                "outDir": results[eid]["outDir"],
            }
            for eid in exp_ids
        },
        "deltasVsBaseline": {
            eid: {
                key: delta(results["baseline"]["kpis"], results[eid]["kpis"], key)
                for key, *_ in COMPARE_KEYS
            }
            for eid in exp_ids
            if eid != "baseline" and "baseline" in results
        },
    }
    (out_root / "comparison.json").write_text(
        json.dumps(matrix, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return matrix
