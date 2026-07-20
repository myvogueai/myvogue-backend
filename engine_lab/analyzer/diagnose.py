"""Orchestrate Phase 1 diagnose over a lab batch (+ optional Knowledge Base)."""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any

from engine_lab.analyzer.cluster import cluster_findings
from engine_lab.analyzer.detectors import run_phase1_detectors
from engine_lab.analyzer.finding import Finding, severity_at_least
from engine_lab.analyzer.index import RunIndex, resolve_ndjson
from engine_lab.analyzer.knowledge.diff import write_diff
from engine_lab.analyzer.knowledge.ingest import ingest_findings
from engine_lab.analyzer.knowledge.store import KnowledgeBase, default_kb_path
from engine_lab.analyzer.report import build_report, write_report
from engine_lab.analyzer.reproduce import enrich_findings_with_evidence


def diagnose_batch(
    batch_or_ndjson: str | Path,
    *,
    out_dir: str | Path | None = None,
    gate_severity: str = "high",
    kb_path: str | Path | None = None,
    no_kb: bool = False,
    mark_absent_resolved: bool = False,
    reproduce: bool = True,
) -> dict[str, Any]:
    ndjson = resolve_ndjson(batch_or_ndjson)
    dest = Path(out_dir) if out_dir else ndjson.parent
    index = RunIndex.from_ndjson(ndjson)
    findings: list[Finding] = run_phase1_detectors(index)
    for f in findings:
        if not f.fingerprint:
            f.fingerprint = f._default_fingerprint()

    # Auto-reproduce + evidence packs (input/output/logs/scripts + Confidence/Evidence Strength)
    enrich_findings_with_evidence(
        findings,
        index,
        evidence_dir=dest / "evidence",
        reproduce=reproduce,
    )

    clusters = cluster_findings(findings)

    knowledge: dict[str, Any] | None = None
    enriched_dicts: list[dict[str, Any]] | None = None
    if not no_kb:
        kb = KnowledgeBase(kb_path or default_kb_path())
        knowledge = ingest_findings(
            kb,
            findings,
            source_path=str(ndjson),
            mark_absent_resolved=mark_absent_resolved,
        )
        enriched_dicts = knowledge.get("findings")

    report = build_report(
        source_path=str(ndjson),
        records=index.records,
        findings=findings,
        clusters=clusters,
        phase="1.6-evidence",
        knowledge=knowledge,
        finding_dicts=enriched_dicts,
    )

    json_path, md_path = write_report(report, dest)
    paths: dict[str, str] = {
        "json": str(json_path),
        "md": str(md_path),
        "evidence": str(dest / "evidence"),
    }
    if knowledge:
        diff_path = write_diff(
            {
                "batchId": knowledge.get("batchId"),
                "kbPath": knowledge.get("kbPath"),
                "new": knowledge.get("new"),
                "known": knowledge.get("known"),
                "absent": knowledge.get("absent"),
                "severityChanges": knowledge.get("severityChanges"),
                "counts": knowledge.get("counts"),
            },
            dest / "diff.json",
        )
        paths["diff"] = str(diff_path)
        paths["kb"] = str(knowledge.get("kbPath") or "")

    report["_paths"] = paths

    gate = gate_severity  # type: ignore[assignment]
    report["summary"]["gateFail"] = any(
        severity_at_least(f.severity, gate) for f in findings  # type: ignore[arg-type]
    )
    report["summary"]["byConfidenceLevel"] = dict(
        Counter(f.confidence_level or "low" for f in findings)
    )
    report["summary"]["byEvidenceStrength"] = dict(
        Counter(f.evidence_strength or "none" for f in findings)
    )
    report["summary"]["reproduction"] = dict(
        Counter(str((f.reproduction or {}).get("status") or "unknown") for f in findings)
    )
    return report
