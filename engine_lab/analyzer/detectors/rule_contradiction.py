"""Rule-contradiction detectors — policy conflicts without mutating the engine."""

from __future__ import annotations

from typing import Any

from engine_lab.analyzer.finding import Finding
from engine_lab.analyzer.index import RunIndex
from engine_lab.analyzer.oracles.color_policy import static_same_color_contradiction


def _repro(rec: dict[str, Any]) -> dict[str, Any]:
    inv = rec.get("inventory") or {}
    req = rec.get("request") or {}
    return {
        "engine": rec.get("engine"),
        "runId": rec.get("runId"),
        "seed": req.get("seed") or (rec.get("meta") or {}).get("seed"),
        "fixtureId": inv.get("fixtureId"),
        "inventoryPath": inv.get("path"),
        "request": {k: req.get(k) for k in ("stile", "stagione", "baseId", "selection", "lang") if k in req},
    }


def detect_rule_contradiction(index: RunIndex) -> list[Finding]:
    findings: list[Finding] = []

    # QA-01 regression guard: only emit if hard filter and mono scoring diverge again.
    policy = static_same_color_contradiction()
    if policy is not None:
        findings.append(
            Finding(
                detector_id="rule.same_color_hard_filter_vs_mono_bonus",
                severity="high",
                category="rule_contradiction",
                title="Hard color filter rejects C↔C while scoring rewards monochrome",
                hypothesis=(
                    "are_compatible rejects identical colors while visual_balance / "
                    "color_relation still reward intentional monochrome — policy drift."
                ),
                evidence={
                    "runIds": [],
                    "scope": "batch_static",
                    "policy": policy,
                    "batchRuns": index.n,
                },
                repro={
                    "probe": (
                        "python -c \"from main import are_compatible; "
                        "print(are_compatible('nero','nero'))\""
                    ),
                    "expectFalse": True,
                    "scoringComments": (policy.get("monoScoring") or {}).get("comments"),
                },
                confidence=0.95,
                suggested_next=(
                    "Product policy: monochrome allowed. Restore are_compatible early-return "
                    "for identical normalized colors."
                ),
                fingerprint="rule.same_color_hard_filter_vs_mono_bonus|static",
            )
        )

    # Style mismatch only when base_item is scored — flag selected pieces all off-target
    # with style_mismatch == 0 and a clear request stile (medium, empirical).
    style_hits: list[dict[str, Any]] = []
    for rec in index.ok_records():
        req = rec.get("request") or {}
        target = (req.get("stile") or (rec.get("meta") or {}).get("stile") or "").strip().lower()
        if not target:
            continue
        selected = rec.get("selected") or {}
        outfit = selected.get("outfit")
        if not isinstance(outfit, dict):
            continue
        styles = []
        for slot in ("pezzoUnico", "top", "bottom", "layer", "shoes"):
            it = outfit.get(slot)
            if isinstance(it, dict) and it.get("stile"):
                styles.append(str(it.get("stile")).strip().lower())
        if not styles:
            continue
        if all(s == target for s in styles):
            continue
        if any(s == target for s in styles):
            continue
        bd = selected.get("breakdown") or {}
        sm = bd.get("style_mismatch", 0.0)
        if isinstance(sm, (int, float)) and float(sm) == 0.0:
            style_hits.append(
                {
                    "runId": str(rec.get("runId")),
                    "engine": rec.get("engine"),
                    "targetStile": target,
                    "pieceStiles": styles,
                    "style_mismatch": sm,
                    "repro": _repro(rec),
                }
            )

    if style_hits:
        findings.append(
            Finding(
                detector_id="rule.style_target_ignored_without_mismatch",
                severity="medium",
                category="rule_contradiction",
                title="Request stile differs from all pieces but style_mismatch is 0",
                hypothesis=(
                    "style_mismatch penalty applies only when base_item stile ≠ target; "
                    "outfit-level stile drift can bypass that penalty entirely."
                ),
                evidence={
                    "runIds": [h["runId"] for h in style_hits],
                    "count": len(style_hits),
                    "samples": style_hits[:8],
                },
                repro=style_hits[0].get("repro") or {},
                confidence=0.75,
                suggested_next="Confirm whether outfit path passes base_item into outfit_score.",
            )
        )

    return findings
