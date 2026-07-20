"""Compare knowledge / reports across batches."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from engine_lab.analyzer.knowledge.store import KnowledgeBase


def diff_batches(kb: KnowledgeBase, batch_a: str, batch_b: str) -> dict[str, Any]:
    """Compare two ingested batch snapshots inside the KB."""
    a = kb.batches.get(batch_a)
    b = kb.batches.get(batch_b)
    if not a:
        raise KeyError(f"Unknown batch: {batch_a}")
    if not b:
        raise KeyError(f"Unknown batch: {batch_b}")
    set_a = set(a.get("anomalyIds") or [])
    set_b = set(b.get("anomalyIds") or [])
    return {
        "batchA": batch_a,
        "batchB": batch_b,
        "onlyInA": sorted(set_a - set_b),
        "onlyInB": sorted(set_b - set_a),
        "inBoth": sorted(set_a & set_b),
        "counts": {
            "onlyInA": len(set_a - set_b),
            "onlyInB": len(set_b - set_a),
            "inBoth": len(set_a & set_b),
        },
    }


def diff_reports(report_a: str | Path, report_b: str | Path) -> dict[str, Any]:
    """Compare two report.json files by kbId (falls back to detectorId|fingerprint)."""
    a = json.loads(Path(report_a).read_text(encoding="utf-8"))
    b = json.loads(Path(report_b).read_text(encoding="utf-8"))

    def _keys(report: dict[str, Any]) -> dict[str, dict[str, Any]]:
        out: dict[str, dict[str, Any]] = {}
        for f in report.get("findings") or []:
            kid = f.get("kbId") or f"{f.get('detectorId')}|{f.get('fingerprint')}"
            out[str(kid)] = f
        return out

    ka, kb_map = _keys(a), _keys(b)
    only_a = sorted(set(ka) - set(kb_map))
    only_b = sorted(set(kb_map) - set(ka))
    both = sorted(set(ka) & set(kb_map))
    sev_changes = []
    for kid in both:
        sa, sb = ka[kid].get("severity"), kb_map[kid].get("severity")
        if sa != sb:
            sev_changes.append({"kbId": kid, "from": sa, "to": sb})
    return {
        "reportA": str(report_a),
        "reportB": str(report_b),
        "onlyInA": only_a,
        "onlyInB": only_b,
        "inBoth": both,
        "severityChanges": sev_changes,
        "counts": {
            "onlyInA": len(only_a),
            "onlyInB": len(only_b),
            "inBoth": len(both),
            "severityChanges": len(sev_changes),
        },
    }


def write_diff(diff: dict[str, Any], out_path: str | Path) -> Path:
    path = Path(out_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(diff, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path
