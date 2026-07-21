"""Write Daily Outfit ritual simulation reports."""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from engine_lab.daily_outfit.metrics import build_aggregate


def write_reports(
    *,
    out_dir: Path,
    cohort: dict[str, Any],
    day_summaries: list[dict[str, Any]],
) -> dict[str, str]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    agg = build_aggregate(day_summaries, cohort=cohort)
    agg_path = out_dir / "aggregate_report.json"
    agg_path.write_text(json.dumps(agg, ensure_ascii=False, indent=2), encoding="utf-8")

    md = _md_aggregate(agg, cohort)
    md_path = out_dir / "aggregate_report.md"
    md_path.write_text(md, encoding="utf-8")

    # Per-archetype rollups
    by_user: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for s in day_summaries:
        by_user[s["userId"]].append(s)

    users_dir = out_dir / "users"
    users_dir.mkdir(exist_ok=True)
    for uid, rows in by_user.items():
        urep = {
            "userId": uid,
            "archetype": rows[0]["archetype"],
            "days": len(rows),
            "terminals": _count(rows, "terminalState"),
            "retentionFlags": _count_list(rows, "retentionFlags"),
            "uxSignals": _count_list(rows, "uxSignals"),
            "technicalIssues": _count_list(rows, "technicalIssues"),
        }
        (users_dir / uid).mkdir(exist_ok=True)
        (users_dir / uid / "report.json").write_text(
            json.dumps(urep, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        (users_dir / uid / "report.md").write_text(_md_user(urep), encoding="utf-8")

    return {
        "aggregateReportJson": str(agg_path),
        "aggregateReportMd": str(md_path),
        "usersDir": str(users_dir),
    }


def _count(rows: list[dict[str, Any]], key: str) -> dict[str, int]:
    out: dict[str, int] = {}
    for r in rows:
        k = str(r.get(key))
        out[k] = out.get(k, 0) + 1
    return out


def _count_list(rows: list[dict[str, Any]], key: str) -> dict[str, int]:
    out: dict[str, int] = {}
    for r in rows:
        for v in r.get(key) or []:
            out[str(v)] = out.get(str(v), 0) + 1
    return out


def _md_user(rep: dict[str, Any]) -> str:
    lines = [
        f"# Ritual user — `{rep['userId']}`",
        "",
        f"- Archetype: **{rep['archetype']}**",
        f"- Days: {rep['days']}",
        "",
        "## Terminal states",
        "",
    ]
    for k, v in sorted((rep.get("terminals") or {}).items()):
        lines.append(f"- `{k}`: {v}")
    lines += ["", "## Retention flags", ""]
    rf = rep.get("retentionFlags") or {}
    if not rf:
        lines.append("_None_")
    else:
        for k, v in sorted(rf.items(), key=lambda x: -x[1]):
            lines.append(f"- `{k}`: {v}")
    lines += ["", "## UX signals", ""]
    ux = rep.get("uxSignals") or {}
    if not ux:
        lines.append("_None_")
    else:
        for k, v in sorted(ux.items(), key=lambda x: -x[1])[:20]:
            lines.append(f"- `{k}`: {v}")
    lines.append("")
    return "\n".join(lines)


def _md_aggregate(agg: dict[str, Any], cohort: dict[str, Any]) -> str:
    kpi = agg["kpi"]
    lines = [
        "# Daily Outfit ritual — aggregate lab report",
        "",
        f"- Schema: `{agg.get('schemaVersion')}`",
        f"- Users: **{cohort.get('users')}** · Days: **{cohort.get('days')}** · Seed: `{cohort.get('seed')}`",
        "",
        "## KPI",
        "",
        f"- Worn/saved rate: **{kpi['wornOrSavedRate']:.1%}**",
        f"- Skip rate: **{kpi['skipRate']:.1%}**",
        f"- Abandon rate: **{kpi['abandonRate']:.1%}**",
        f"- Wardrobe-blocked rate: **{kpi['blockedRate']:.1%}**",
        f"- Feedback close rate: **{kpi['feedbackCloseRate']:.1%}**",
        f"- Ready-but-unseen leak: **{kpi['readyUnseenLeakShare']:.1%}**",
        f"- Seen-without-feedback leak: **{kpi['noFeedbackLeakShare']:.1%}**",
        "",
        "## Terminal states",
        "",
    ]
    for k, v in sorted((agg.get("terminalStates") or {}).items(), key=lambda x: -x[1]):
        lines.append(f"- `{k}`: {v}")

    lines += ["", "## Findings (technical + UX + retention)", ""]
    findings = agg.get("findings") or []
    if not findings:
        lines.append("_No findings above heuristic thresholds._")
        lines.append("")
    else:
        for i, f in enumerate(findings, 1):
            lines.append(f"### {i}. [{f['severity']}] ({f['category']}) {f['title']}")
            lines.append("")
            lines.append(f"- Evidence: `{json.dumps(f.get('evidence'), ensure_ascii=False)}`")
            lines.append(f"- Recommendation: {f.get('recommendation')}")
            lines.append("")

    lines += ["", "## UX signal incidence (top)", ""]
    for k, v in list((agg.get("uxSignalIncidence") or {}).items())[:25]:
        lines.append(f"- `{k}`: {v}")

    lines += ["", "## By archetype (terminal states)", ""]
    for arch, terms in sorted((agg.get("byArchetype") or {}).items()):
        lines.append(f"### `{arch}`")
        lines.append("")
        for k, v in sorted(terms.items(), key=lambda x: -x[1]):
            lines.append(f"- `{k}`: {v}")
        lines.append("")

    lines += [
        "",
        "## Note",
        "",
        "This suite observes the V1 ritual state machine + outfit generation. "
        "Do not optimize production scoring until findings here are reviewed.",
        "",
    ]
    return "\n".join(lines)
