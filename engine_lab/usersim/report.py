"""Write per-user and aggregate markdown/JSON reports."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from engine_lab.usersim.metrics import build_aggregate_report, build_user_report
from engine_lab.usersim.state import UserState


def _md_user(report: dict[str, Any]) -> str:
    sat = report["satisfaction"]
    ret = report["retention"]
    lines = [
        f"# User report — `{report['userId']}`",
        "",
        f"- Archetype: **{report['archetype']}**",
        f"- Evidence-driven replay match: **{sat.get('replayMatch')}**",
        "",
        "## Traits",
        "",
    ]
    for k, v in (report.get("traits") or {}).items():
        lines.append(f"- `{k}`: {v:.3f}" if isinstance(v, float) else f"- `{k}`: {v}")
    lines += [
        "",
        "## Satisfaction (reconstructible from events)",
        "",
        f"- Mean: **{sat['meanSatisfaction']}** (min={sat['minSatisfaction']}, max={sat['maxSatisfaction']})",
        f"- Trend slope: `{sat['trendSlope']}`",
        f"- Days with satisfaction < 0.4: {sat['daysBelow04']}",
        f"- Final metrics: `{json.dumps(sat['final'])}`",
        f"- Replayed final: `{json.dumps(sat['replayedFinal'])}`",
        "",
        "## Retention",
        "",
        f"- Active days: **{ret['activeDays']}** ({ret['activeDayShare']:.0%})",
        f"- Retained D7: {ret['retainedD7']} | D30: {ret['retainedD30']}",
        f"- Active in final week: {ret['activeInFinalWeek']}",
        f"- Churned: **{ret['churned']}**"
        + (f" on day {ret['churnDay']} — `{ret['churnReason']}`" if ret["churned"] else ""),
        "",
        "## UX issues",
        "",
    ]
    if not report["uxIssues"]:
        lines.append("_Nessun issue sopra soglia._")
    else:
        for iss in report["uxIssues"]:
            lines.append(f"### [{iss['severity']}] {iss['title']} (`{iss['id']}`)")
            lines.append("")
            lines.append(f"Evidence: `{json.dumps(iss['evidence'], ensure_ascii=False)}`")
            lines.append("")
    abd = report.get("abandonment") or {}
    if abd.get("churned"):
        lines += [
            "## Abandonment",
            "",
            f"- Reason: `{abd.get('reason')}`",
            f"- Day: {abd.get('day')}",
            f"- Supporting evidence: `{json.dumps(abd.get('evidence'), ensure_ascii=False)}`",
            "",
        ]
    lines += [
        "## Action counts",
        "",
    ]
    for k, v in sorted((report.get("actionCounts") or {}).items()):
        lines.append(f"- `{k}`: {v}")
    lines += [
        "",
        "## Metric change log (deltas + formula)",
        "",
        "Every row is an event that changed metrics; formulas and evidence keys allow full audit.",
        "",
    ]
    for ch in (report.get("metricChanges") or [])[:80]:
        if not ch.get("deltas") and ch.get("type") not in ("churn", "sim_start", "sim_end"):
            continue
        lines.append(
            f"- day={ch.get('day')} `{ch.get('type')}` deltas={ch.get('deltas')} "
            f"formula={(ch.get('formula') or '')[:90]}"
        )
    lines.append("")
    return "\n".join(lines)


def _md_aggregate(agg: dict[str, Any]) -> str:
    kpi = agg["kpi"]
    lines = [
        "# Aggregate user-simulation report",
        "",
        f"- Users: **{agg.get('userCount')}**",
        f"- Days: **{agg['days']}** | Seed: `{agg['seed']}`",
        f"- Evidence-driven: **{agg.get('evidenceDriven')}** | Replay all match: **{agg.get('replayAllMatch')}**",
        "",
        "## KPI",
        "",
        f"- Mean satisfaction: **{kpi['meanSatisfaction']}** (p50={kpi['satisfactionP50']}, p90={kpi['satisfactionP90']})",
        f"- Churn rate: **{kpi['churnRate']:.0%}**",
        f"- Retention D7: **{kpi['retentionD7']:.0%}** | D30: **{kpi['retentionD30']:.0%}**",
        f"- Active in final week: **{kpi['activeFinalWeekRate']:.0%}**",
        "",
        "## Churn by reason",
        "",
    ]
    if not agg.get("churnByReason"):
        lines.append("_Nessun churn._")
    else:
        for reason, n in sorted(agg["churnByReason"].items(), key=lambda x: -x[1]):
            lines.append(f"- `{reason}`: {n}")
    lines += ["", "## UX issue incidence", ""]
    for iss, n in sorted((agg.get("uxIssueIncidence") or {}).items(), key=lambda x: -x[1]):
        lines.append(f"- `{iss}`: {n}")
    lines += ["", "## By archetype", ""]
    for arch, row in sorted((agg.get("byArchetype") or {}).items()):
        lines.append(
            f"- **{arch}** (n={row['users']}): sat={row['meanSatisfaction']}, "
            f"churn={row['churnRate']:.0%}, activeDays={row['meanActiveDays']}, "
            f"issues={row['topIssues']}"
        )
    lines += [
        "",
        "## How to audit",
        "",
        "1. Open `events.ndjson` and filter by `userId`.",
        "2. Each `metrics_update`-bearing event includes `deltas`, `metricsAfter`, and `evidence.formula`.",
        "3. `satisfaction.replayMatch` verifies metrics are reconstructible via `replay_metrics(events)`.",
        "",
    ]
    return "\n".join(lines)


def write_reports(
    out_dir: Path,
    *,
    states: list[UserState],
    days: int,
    seed: int,
) -> dict[str, Any]:
    users_dir = out_dir / "users"
    users_dir.mkdir(parents=True, exist_ok=True)

    for st in states:
        urep = build_user_report(st, days=days)
        udir = users_dir / st.user_id
        udir.mkdir(parents=True, exist_ok=True)
        (udir / "report.json").write_text(
            json.dumps(urep, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        (udir / "report.md").write_text(_md_user(urep), encoding="utf-8")
        (udir / "timeline.json").write_text(
            json.dumps(st.events, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )

    agg = build_aggregate_report(states, days=days, seed=seed)
    (out_dir / "aggregate_report.json").write_text(
        json.dumps(agg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (out_dir / "aggregate_report.md").write_text(_md_aggregate(agg), encoding="utf-8")

    return {
        "meanSatisfaction": agg["kpi"]["meanSatisfaction"],
        "churnRate": agg["kpi"]["churnRate"],
        "retentionD7": agg["kpi"]["retentionD7"],
        "retentionD30": agg["kpi"]["retentionD30"],
        "replayAllMatch": agg["replayAllMatch"],
        "churnByReason": agg["churnByReason"],
        "uxIssueIncidence": agg["uxIssueIncidence"],
    }
