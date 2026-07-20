"""Ingest diagnose findings into the Knowledge Base."""

from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from engine_lab.analyzer.finding import Finding
from engine_lab.analyzer.knowledge.identity import anomaly_id_for_finding
from engine_lab.analyzer.knowledge.store import KnowledgeBase


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


def make_batch_id(source_path: str, created_at: str | None = None) -> str:
    """Stable-ish batch id from source path + optional report timestamp."""
    base = Path(source_path).resolve().parent.name
    if base in ("", ".", "/"):
        base = Path(source_path).stem
    stamp = (created_at or _utcnow()).replace(":", "").replace("-", "")[:15]
    short = hashlib.sha256(str(Path(source_path).resolve()).encode("utf-8")).hexdigest()[:6]
    return f"{base}_{stamp}_{short}"


def _evidence_summary(finding_dict: dict[str, Any]) -> dict[str, Any]:
    evidence = finding_dict.get("evidence") or {}
    pack = finding_dict.get("evidencePack") or {}
    reproduction = finding_dict.get("reproduction") or {}
    return {
        "runIdCount": len(evidence.get("runIds") or []) if isinstance(evidence.get("runIds"), list) else 0,
        "count": evidence.get("count"),
        "scope": evidence.get("scope"),
        "colors": evidence.get("colors"),
        "engine": evidence.get("engine") or (finding_dict.get("repro") or {}).get("engine"),
        "confidenceLevel": finding_dict.get("confidenceLevel"),
        "evidenceStrength": finding_dict.get("evidenceStrength"),
        "suspectedFunction": finding_dict.get("suspectedFunction") or pack.get("suspectedFunction"),
        "reproductionStatus": reproduction.get("status") or evidence.get("reproductionStatus"),
        "reproScriptPath": pack.get("reproScriptPath"),
        "inputCount": len(pack.get("inputs") or []),
        "outputCount": len(pack.get("outputs") or []),
    }


def ingest_findings(
    kb: KnowledgeBase,
    findings: list[Finding] | list[dict[str, Any]],
    *,
    source_path: str,
    batch_id: str | None = None,
    report_created_at: str | None = None,
    mark_absent_resolved: bool = False,
) -> dict[str, Any]:
    """
    Upsert anomalies from a diagnose pass.

    Returns a knowledge diff: new / known / absent / severityChanges + enriched findings.
    """
    now = report_created_at or _utcnow()
    bid = batch_id or make_batch_id(source_path, now)

    enriched: list[dict[str, Any]] = []
    for item in findings:
        if isinstance(item, Finding):
            d = item.to_dict()
            kb_id, identity_key = anomaly_id_for_finding(item)
        else:
            d = dict(item)
            if not d.get("kbId") or not d.get("identityKey"):
                kb_id, identity_key = anomaly_id_for_finding(d)
            else:
                kb_id, identity_key = str(d["kbId"]), str(d["identityKey"])
        d["identityKey"] = identity_key
        d["kbId"] = kb_id
        enriched.append(d)

    seen_ids = {str(d["kbId"]) for d in enriched}
    new_ids: list[str] = []
    known_ids: list[str] = []
    severity_changes: list[dict[str, Any]] = []

    previously_open = {
        aid
        for aid, anom in kb.anomalies.items()
        if anom.get("status") in (None, "open")
    }

    for d in enriched:
        kb_id = str(d["kbId"])
        identity_key = str(d["identityKey"])
        existing = kb.anomalies.get(kb_id)
        occurrence = {
            "batchId": bid,
            "seenAt": now,
            "source": source_path,
            "confidence": d.get("confidence"),
            "confidenceLevel": d.get("confidenceLevel"),
            "evidenceStrength": d.get("evidenceStrength"),
            "severity": d.get("severity"),
            "evidenceSummary": _evidence_summary(d),
        }

        if existing is None:
            new_ids.append(kb_id)
            d["novelty"] = "new"
            kb.anomalies[kb_id] = {
                "id": kb_id,
                "identityKey": identity_key,
                "detectorId": d.get("detectorId"),
                "severity": d.get("severity"),
                "category": d.get("category"),
                "title": d.get("title"),
                "hypothesis": d.get("hypothesis"),
                "status": "open",
                "firstSeenAt": now,
                "lastSeenAt": now,
                "lastSeenBatchId": bid,
                "occurrenceCount": 1,
                "batches": [occurrence],
                "latestEvidence": d.get("evidence") or {},
                "latestEvidencePack": d.get("evidencePack") or {},
                "latestReproduction": d.get("reproduction") or {},
                "latestRepro": d.get("repro") or {},
                "confidenceLevel": d.get("confidenceLevel"),
                "evidenceStrength": d.get("evidenceStrength"),
                "suspectedFunction": d.get("suspectedFunction") or "",
                "suggestedNext": d.get("suggestedNext") or "",
                "fingerprint": d.get("fingerprint") or "",
            }
        else:
            known_ids.append(kb_id)
            d["novelty"] = "known"
            prev_sev = existing.get("severity")
            if prev_sev and prev_sev != d.get("severity"):
                severity_changes.append(
                    {
                        "kbId": kb_id,
                        "from": prev_sev,
                        "to": d.get("severity"),
                        "batchId": bid,
                    }
                )
                existing["severity"] = d.get("severity")
            existing["lastSeenAt"] = now
            existing["lastSeenBatchId"] = bid
            existing["occurrenceCount"] = int(existing.get("occurrenceCount") or 0) + 1
            existing["title"] = d.get("title") or existing.get("title")
            existing["hypothesis"] = d.get("hypothesis") or existing.get("hypothesis")
            existing["latestEvidence"] = d.get("evidence") or existing.get("latestEvidence")
            existing["latestEvidencePack"] = d.get("evidencePack") or existing.get("latestEvidencePack")
            existing["latestReproduction"] = d.get("reproduction") or existing.get("latestReproduction")
            existing["latestRepro"] = d.get("repro") or existing.get("latestRepro")
            existing["confidenceLevel"] = d.get("confidenceLevel") or existing.get("confidenceLevel")
            existing["evidenceStrength"] = d.get("evidenceStrength") or existing.get("evidenceStrength")
            existing["suspectedFunction"] = d.get("suspectedFunction") or existing.get("suspectedFunction")
            existing["suggestedNext"] = d.get("suggestedNext") or existing.get("suggestedNext")
            existing["fingerprint"] = d.get("fingerprint") or existing.get("fingerprint")
            if existing.get("status") == "resolved":
                existing["status"] = "open"
                existing["reopenedAt"] = now
            batches = existing.setdefault("batches", [])
            batches.append(occurrence)
            if len(batches) > 100:
                existing["batches"] = batches[-100:]

    absent_ids = sorted(previously_open - seen_ids)
    if mark_absent_resolved:
        for aid in absent_ids:
            anom = kb.anomalies.get(aid)
            if anom and anom.get("status") == "open":
                anom["status"] = "resolved"
                anom["resolvedAt"] = now
                anom["resolvedReason"] = "absent_from_batch"
                anom["resolvedBatchId"] = bid

    kb.batches[bid] = {
        "batchId": bid,
        "source": source_path,
        "diagnosedAt": now,
        "anomalyIds": sorted(seen_ids),
        "newIds": sorted(new_ids),
        "knownIds": sorted(known_ids),
        "absentIds": absent_ids,
        "severityChanges": severity_changes,
    }
    kb.save()

    return {
        "batchId": bid,
        "kbPath": str(kb.path),
        "new": sorted(new_ids),
        "known": sorted(known_ids),
        "absent": absent_ids,
        "severityChanges": severity_changes,
        "findings": enriched,
        "counts": {
            "new": len(new_ids),
            "known": len(known_ids),
            "absent": len(absent_ids),
            "severityChanges": len(severity_changes),
            "open": sum(1 for a in kb.anomalies.values() if a.get("status") == "open"),
            "total": len(kb.anomalies),
        },
    }
