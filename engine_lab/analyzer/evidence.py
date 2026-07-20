"""Evidence packs + Confidence / Evidence Strength calibration for lab findings."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

ConfidenceLevel = Literal["high", "medium", "low"]
EvidenceStrength = Literal["strong", "moderate", "weak", "none"]

CONFIDENCE_LEVEL_ORDER = {"high": 0, "medium": 1, "low": 2}
EVIDENCE_STRENGTH_ORDER = {"strong": 0, "moderate": 1, "weak": 2, "none": 3}


def confidence_level_from_float(confidence: float) -> ConfidenceLevel:
    c = float(confidence)
    if c >= 0.9:
        return "high"
    if c >= 0.75:
        return "medium"
    return "low"


def bump_confidence_level(level: ConfidenceLevel, *, up: bool) -> ConfidenceLevel:
    order = ["high", "medium", "low"]
    i = order.index(level)
    if up:
        return order[max(0, i - 1)]  # type: ignore[return-value]
    return order[min(len(order) - 1, i + 1)]  # type: ignore[return-value]


@dataclass
class EvidencePack:
    """Structured proof bundle attached to a finding after diagnose enrichment."""

    run_ids: list[str] = field(default_factory=list)
    inputs: list[dict[str, Any]] = field(default_factory=list)
    outputs: list[dict[str, Any]] = field(default_factory=list)
    suspected_function: str = ""
    logs: list[dict[str, Any]] = field(default_factory=list)
    repro_script_path: str = ""
    repro_script: str = ""
    detector_payload: dict[str, Any] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "runIds": list(self.run_ids),
            "inputs": list(self.inputs),
            "outputs": list(self.outputs),
            "suspectedFunction": self.suspected_function,
            "logs": list(self.logs),
            "reproScriptPath": self.repro_script_path,
            "reproScript": self.repro_script,
            "detectorPayload": dict(self.detector_payload),
            "notes": list(self.notes),
        }


def slim_outfit(outfit: dict[str, Any] | None) -> dict[str, Any] | None:
    if not isinstance(outfit, dict):
        return None
    out: dict[str, Any] = {}
    for slot in ("pezzoUnico", "top", "bottom", "layer", "shoes"):
        it = outfit.get(slot)
        if not isinstance(it, dict):
            out[slot] = None
            continue
        out[slot] = {
            "id": it.get("id") or it.get("docId"),
            "colore": it.get("colore"),
            "stile": it.get("stile"),
            "categoria": it.get("categoria"),
        }
    return out


def build_evidence_pack(
    *,
    finding_evidence: dict[str, Any],
    records_by_id: dict[str, dict[str, Any]],
    suspected_function: str,
    max_runs: int = 5,
) -> EvidencePack:
    """Collect input/output/logs for involved runs referenced by the finding."""
    raw_ids = finding_evidence.get("runIds") or []
    run_ids = [str(x) for x in raw_ids if x][:max_runs] if isinstance(raw_ids, list) else []

    inputs: list[dict[str, Any]] = []
    outputs: list[dict[str, Any]] = []
    logs: list[dict[str, Any]] = []
    notes: list[str] = []

    # Keep detector-specific keys (minus bulky samples) as payload.
    payload = {
        k: v
        for k, v in finding_evidence.items()
        if k not in ("samples",)
    }

    for rid in run_ids:
        rec = records_by_id.get(rid)
        if not rec:
            notes.append(f"run {rid} not found in batch index")
            continue
        req = rec.get("request") or {}
        inv = rec.get("inventory") or {}
        selected = rec.get("selected") or {}
        meta = rec.get("meta") or {}
        timings = rec.get("timingsMs") or {}

        inputs.append(
            {
                "runId": rid,
                "engine": rec.get("engine"),
                "request": dict(req),
                "inventory": {
                    "fixtureId": inv.get("fixtureId"),
                    "path": inv.get("path"),
                    "source": inv.get("source"),
                    "itemCount": inv.get("itemCount"),
                },
                "seed": req.get("seed") or meta.get("seed"),
            }
        )
        outputs.append(
            {
                "runId": rid,
                "ok": meta.get("ok"),
                "error": meta.get("error"),
                "score": selected.get("score"),
                "breakdown": selected.get("breakdown"),
                "outfit": slim_outfit(selected.get("outfit") if isinstance(selected.get("outfit"), dict) else None),
                "candidateCount": len(rec.get("candidates") or []),
                "selection": selected.get("selection"),
            }
        )
        logs.append(
            {
                "runId": rid,
                "meta": {
                    k: meta.get(k)
                    for k in ("ok", "error", "branch", "hostname", "seed", "stile", "stagione")
                    if k in meta or meta.get(k) is not None
                },
                "timingsMs": dict(timings) if isinstance(timings, dict) else {},
            }
        )

    if finding_evidence.get("scope") == "batch_static":
        notes.append("static batch-level policy finding (no per-run I/O required)")

    return EvidencePack(
        run_ids=run_ids,
        inputs=inputs,
        outputs=outputs,
        suspected_function=suspected_function,
        logs=logs,
        detector_payload=payload,
        notes=notes,
    )


def score_evidence_strength(
    pack: EvidencePack,
    *,
    reproduction_status: str,
) -> EvidenceStrength:
    """
    Evidence Strength = how solid the proof package is (independent of severity).

    - strong: live/static repro confirmed + I/O (or static probe) + script + suspect
    - moderate: confirmed offline OR partial pack with script/suspect
    - weak: detector assertion only / incomplete pack
    - none: empty
    """
    has_io = bool(pack.inputs and pack.outputs)
    has_script = bool(pack.repro_script or pack.repro_script_path)
    has_suspect = bool(pack.suspected_function)
    has_runs = bool(pack.run_ids)
    static = "static batch-level" in " ".join(pack.notes).lower() or pack.detector_payload.get("scope") == "batch_static"
    confirmed = reproduction_status in ("confirmed", "confirmed_static", "confirmed_offline")

    if not (has_io or has_runs or static or pack.detector_payload):
        return "none"

    if confirmed and has_script and has_suspect and (has_io or static):
        return "strong"
    if confirmed and (has_io or static or has_script):
        return "moderate"
    if has_io and has_suspect:
        return "moderate"
    if has_runs or static or pack.detector_payload:
        return "weak"
    return "none"


def calibrate_confidence_level(
    base_confidence: float,
    *,
    reproduction_status: str,
) -> ConfidenceLevel:
    """Confidence = how sure we are the anomaly is real, adjusted by reproduction."""
    level = confidence_level_from_float(base_confidence)
    if reproduction_status in ("confirmed", "confirmed_static"):
        return bump_confidence_level(level, up=True) if level != "high" else "high"
    if reproduction_status == "confirmed_offline":
        return level
    if reproduction_status in ("failed", "not_reproduced"):
        return bump_confidence_level(level, up=False)
    # skipped / error / unknown → keep base
    return level
