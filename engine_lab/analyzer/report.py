"""Build report.json + report.md from diagnose results."""

from __future__ import annotations

import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from engine_lab.analyzer.finding import ANALYZE_SCHEMA_VERSION, Finding, SEVERITY_ORDER, severity_at_least
from engine_lab.analyzer.summary import summarize_runs


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


def build_report(
    *,
    source_path: str,
    records: list[dict[str, Any]],
    findings: list[Finding],
    clusters: list[dict[str, Any]],
    phase: str = "1-diagnose",
    knowledge: dict[str, Any] | None = None,
    finding_dicts: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    by_sev = Counter(f.severity for f in findings)
    by_cat = Counter(f.category for f in findings)
    metrics = summarize_runs(records)
    finding_payload = finding_dicts if finding_dicts is not None else [f.to_dict() for f in findings]

    by_conf = Counter((f.confidence_level or "low") for f in findings)
    by_ev = Counter((f.evidence_strength or "none") for f in findings)
    by_repro = Counter(str((f.reproduction or {}).get("status") or "unknown") for f in findings)
    summary: dict[str, Any] = {
        "findingCount": len(findings),
        "clusterCount": len(clusters),
        "bySeverity": dict(by_sev),
        "byCategory": dict(by_cat),
        "byConfidenceLevel": dict(by_conf),
        "byEvidenceStrength": dict(by_ev),
        "reproduction": dict(by_repro),
        "gateFail": any(severity_at_least(f.severity, "high") for f in findings),
    }
    if knowledge:
        counts = knowledge.get("counts") or {}
        summary["knowledge"] = {
            "batchId": knowledge.get("batchId"),
            "new": counts.get("new", 0),
            "known": counts.get("known", 0),
            "absent": counts.get("absent", 0),
            "open": counts.get("open", 0),
            "total": counts.get("total", 0),
        }

    report: dict[str, Any] = {
        "schemaVersion": ANALYZE_SCHEMA_VERSION,
        "phase": phase,
        "createdAt": _utcnow(),
        "source": source_path,
        "metrics": metrics,
        "summary": summary,
        "findings": finding_payload,
        "clusters": clusters,
    }
    if knowledge:
        report["knowledge"] = {
            "batchId": knowledge.get("batchId"),
            "kbPath": knowledge.get("kbPath"),
            "new": knowledge.get("new"),
            "known": knowledge.get("known"),
            "absent": knowledge.get("absent"),
            "severityChanges": knowledge.get("severityChanges"),
            "counts": knowledge.get("counts"),
        }
    return report


def render_markdown(report: dict[str, Any]) -> str:
    summary = report.get("summary") or {}
    metrics = report.get("metrics") or {}
    knowledge = report.get("knowledge") or {}
    lines: list[str] = [
        "# Engine Lab Diagnose Report",
        "",
        f"- Schema: `{report.get('schemaVersion')}`",
        f"- Phase: `{report.get('phase')}`",
        f"- Source: `{report.get('source')}`",
        f"- Created: `{report.get('createdAt')}`",
        f"- Runs: **{metrics.get('runs', 0)}** (ok={metrics.get('ok', 0)})",
        f"- Findings: **{summary.get('findingCount', 0)}** · Clusters: **{summary.get('clusterCount', 0)}**",
        f"- Gate fail (≥ high): **{summary.get('gateFail')}**",
        "",
    ]

    if knowledge:
        counts = knowledge.get("counts") or {}
        lines.extend(
            [
                "## Knowledge Base",
                "",
                f"- Batch: `{knowledge.get('batchId')}`",
                f"- KB: `{knowledge.get('kbPath')}`",
                f"- New: **{counts.get('new', 0)}** · Known: **{counts.get('known', 0)}** · "
                f"Absent: **{counts.get('absent', 0)}**",
                f"- Open anomalies in KB: **{counts.get('open', 0)}** / {counts.get('total', 0)}",
                "",
            ]
        )
        new_ids = knowledge.get("new") or []
        if new_ids:
            lines.append("### New anomalies")
            lines.append("")
            for kid in new_ids[:20]:
                lines.append(f"- `{kid}`")
            lines.append("")
        known_ids = knowledge.get("known") or []
        if known_ids:
            lines.append("### Known (seen before)")
            lines.append("")
            for kid in known_ids[:20]:
                lines.append(f"- `{kid}`")
            lines.append("")
        absent = knowledge.get("absent") or []
        if absent:
            lines.append("### Absent (open in KB, not in this batch)")
            lines.append("")
            for kid in absent[:20]:
                lines.append(f"- `{kid}`")
            lines.append("")

    lines.extend(["## Severity", ""])
    by_sev = summary.get("bySeverity") or {}
    if by_sev:
        for sev in ("critical", "high", "medium", "low", "info"):
            if sev in by_sev:
                lines.append(f"- `{sev}`: {by_sev[sev]}")
    else:
        lines.append("- (none)")

    lines.extend(["", "## Confidence & Evidence", ""])
    by_conf = summary.get("byConfidenceLevel") or {}
    by_ev = summary.get("byEvidenceStrength") or {}
    by_repro = summary.get("reproduction") or {}
    if by_conf:
        lines.append("- Confidence levels: " + ", ".join(f"`{k}`={v}" for k, v in by_conf.items()))
    if by_ev:
        lines.append("- Evidence strength: " + ", ".join(f"`{k}`={v}" for k, v in by_ev.items()))
    if by_repro:
        lines.append("- Reproduction: " + ", ".join(f"`{k}`={v}" for k, v in by_repro.items()))
    if not (by_conf or by_ev or by_repro):
        lines.append("- (none)")

    lines.extend(["", "## Top findings", ""])
    findings = list(report.get("findings") or [])
    findings.sort(key=lambda f: SEVERITY_ORDER.get(f.get("severity"), 99))
    if not findings:
        lines.append("_No findings._")
    else:
        for i, f in enumerate(findings[:25], start=1):
            novelty = f.get("novelty")
            nov = f" · `{novelty}`" if novelty else ""
            kb_id = f.get("kbId")
            kb_bit = f" · `{kb_id}`" if kb_id else ""
            lines.append(f"### {i}. [{f.get('severity')}] {f.get('title')}{nov}")
            lines.append("")
            lines.append(f"- Detector: `{f.get('detectorId')}`{kb_bit}")
            if f.get("identityKey"):
                lines.append(f"- Identity: `{f.get('identityKey')}`")
            lines.append(f"- Category: `{f.get('category')}`")
            lines.append(
                f"- Confidence: **{f.get('confidenceLevel') or '?'}** ({f.get('confidence')}) · "
                f"Evidence: **{f.get('evidenceStrength') or '?'}**"
            )
            suspect = f.get("suspectedFunction") or ""
            if suspect:
                lines.append(f"- Suspected function: `{suspect}`")
            repro_status = (f.get("reproduction") or {}).get("status")
            if repro_status:
                lines.append(f"- Reproduction: `{repro_status}`")
            lines.append(f"- Hypothesis: {f.get('hypothesis')}")
            pack = f.get("evidencePack") or {}
            run_ids = pack.get("runIds") or (f.get("evidence") or {}).get("runIds") or []
            if run_ids:
                shown = ", ".join(f"`{r}`" for r in run_ids[:6])
                extra = f" (+{len(run_ids) - 6})" if len(run_ids) > 6 else ""
                lines.append(f"- Involved runs: {shown}{extra}")
            if pack.get("inputs"):
                lines.append(f"- Evidence inputs: {len(pack['inputs'])} · outputs: {len(pack.get('outputs') or [])}")
            script = pack.get("reproScriptPath") or pack.get("reproScript") or ""
            if script:
                lines.append(f"- Repro script: `{script}`")
            repro = f.get("repro") or {}
            if repro:
                lines.append(f"- Repro meta: `{json.dumps(repro, ensure_ascii=False)}`")
            nxt = f.get("suggestedNext") or ""
            if nxt:
                lines.append(f"- Next: {nxt}")
            lines.append("")

    lines.extend(["## Clusters", ""])
    clusters = report.get("clusters") or []
    if not clusters:
        lines.append("_No clusters._")
    else:
        for c in clusters[:20]:
            lines.append(
                f"- `{c.get('severity')}` · `{c.get('detectorId')}` · n={c.get('count')} — {c.get('title')}"
            )

    lines.append("")
    return "\n".join(lines)


def write_report(report: dict[str, Any], out_dir: str | Path) -> tuple[Path, Path]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    json_path = out / "report.json"
    md_path = out / "report.md"
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    md_path.write_text(render_markdown(report), encoding="utf-8")
    return json_path, md_path
