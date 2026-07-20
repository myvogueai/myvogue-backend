"""Finding schema for Engine Lab diagnose (lab.analyze.v1)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

from engine_lab.analyzer.evidence import (
    ConfidenceLevel,
    EvidencePack,
    EvidenceStrength,
    confidence_level_from_float,
)

ANALYZE_SCHEMA_VERSION = "lab.analyze.v1"

Severity = Literal["critical", "high", "medium", "low", "info"]
Category = Literal["integrity", "filter", "scoring", "coverage", "selection", "perf", "rule_contradiction"]

SEVERITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4}


@dataclass
class Finding:
    detector_id: str
    severity: Severity
    category: Category
    title: str
    hypothesis: str
    evidence: dict[str, Any] = field(default_factory=dict)
    repro: dict[str, Any] = field(default_factory=dict)
    confidence: float = 0.8
    confidence_level: ConfidenceLevel | None = None
    evidence_strength: EvidenceStrength | None = None
    suspected_function: str = ""
    evidence_pack: EvidencePack | None = None
    reproduction: dict[str, Any] = field(default_factory=dict)
    suggested_next: str = ""
    fingerprint: str = ""

    def to_dict(self) -> dict[str, Any]:
        level = self.confidence_level or confidence_level_from_float(self.confidence)
        strength = self.evidence_strength or "none"
        out: dict[str, Any] = {
            "detectorId": self.detector_id,
            "severity": self.severity,
            "category": self.category,
            "title": self.title,
            "hypothesis": self.hypothesis,
            "evidence": self.evidence,
            "repro": self.repro,
            "confidence": round(float(self.confidence), 4),
            "confidenceLevel": level,
            "evidenceStrength": strength,
            "suspectedFunction": self.suspected_function,
            "suggestedNext": self.suggested_next,
            "fingerprint": self.fingerprint or self._default_fingerprint(),
        }
        if self.evidence_pack is not None:
            out["evidencePack"] = self.evidence_pack.to_dict()
        if self.reproduction:
            out["reproduction"] = self.reproduction
        return out

    def _default_fingerprint(self) -> str:
        run_ids = self.evidence.get("runIds") or []
        if isinstance(run_ids, list) and run_ids:
            key = ",".join(sorted(str(x) for x in run_ids[:5]))
        else:
            key = str(self.evidence.get("summary") or self.title)[:120]
        return f"{self.detector_id}|{key}"


def severity_at_least(sev: str, threshold: Severity) -> bool:
    return SEVERITY_ORDER.get(sev, 99) <= SEVERITY_ORDER[threshold]
