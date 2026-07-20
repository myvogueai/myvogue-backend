"""Cluster / dedup findings for report readability."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from engine_lab.analyzer.finding import SEVERITY_ORDER, Finding


def cluster_findings(findings: list[Finding]) -> list[dict[str, Any]]:
    """Group by detectorId + fingerprint; keep highest-severity representative."""
    buckets: dict[str, list[Finding]] = defaultdict(list)
    for f in findings:
        fp = f.fingerprint or f._default_fingerprint()
        buckets[f"{f.detector_id}|{fp}"].append(f)

    clusters: list[dict[str, Any]] = []
    for key, group in buckets.items():
        group_sorted = sorted(group, key=lambda x: SEVERITY_ORDER.get(x.severity, 99))
        rep = group_sorted[0]
        run_ids: list[str] = []
        for g in group:
            ids = (g.evidence or {}).get("runIds") or []
            if isinstance(ids, list):
                run_ids.extend(str(x) for x in ids)
        clusters.append(
            {
                "clusterId": key,
                "detectorId": rep.detector_id,
                "severity": rep.severity,
                "category": rep.category,
                "title": rep.title,
                "count": len(group),
                "runIds": sorted(set(run_ids))[:40],
                "representative": rep.to_dict(),
            }
        )

    clusters.sort(key=lambda c: (SEVERITY_ORDER.get(c["severity"], 99), -c["count"], c["detectorId"]))
    return clusters
