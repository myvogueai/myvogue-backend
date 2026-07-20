"""Integrity detectors — structural consistency of lab.v1 RunRecords."""

from __future__ import annotations

import math
from typing import Any

from engine_lab.analyzer.finding import Finding
from engine_lab.analyzer.index import RunIndex
from engine_lab.normalize import outfit_item_ids

_BREAKDOWN_TOL = 1e-3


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


def _item_sig(item_ids: dict[str, Any] | None) -> tuple:
    if not item_ids:
        return ()
    keys = ("pezzoUnico", "top", "bottom", "layer", "shoes")
    return tuple((k, item_ids.get(k)) for k in keys)


def _outfit_complete(outfit: dict[str, Any] | None) -> bool:
    if not outfit:
        return False
    shoes = outfit.get("shoes")
    piece = outfit.get("pezzoUnico")
    top = outfit.get("top")
    bottom = outfit.get("bottom")
    if not shoes:
        return False
    if piece:
        return True
    return bool(top and bottom)


def detect_integrity(index: RunIndex) -> list[Finding]:
    findings: list[Finding] = []

    for rec in index.records:
        meta = rec.get("meta") or {}
        selected = rec.get("selected") or {}
        ok = meta.get("ok")
        run_id = str(rec.get("runId") or "?")
        engine = str(rec.get("engine") or "?")
        repro = _repro(rec)

        score = selected.get("score")
        if ok is True:
            if score is None:
                findings.append(
                    Finding(
                        detector_id="integrity.ok_missing_score",
                        severity="critical",
                        category="integrity",
                        title="ok=true but selected.score is missing",
                        hypothesis="Adapter/core returned success without a numeric score.",
                        evidence={"runIds": [run_id], "engine": engine},
                        repro=repro,
                        confidence=0.95,
                        suggested_next=f"Inspect run {run_id} selected payload",
                    )
                )
            elif isinstance(score, float) and (math.isnan(score) or math.isinf(score)):
                findings.append(
                    Finding(
                        detector_id="integrity.invalid_score",
                        severity="critical",
                        category="integrity",
                        title="selected.score is NaN or Inf",
                        hypothesis="Numeric instability in scoring path (should never reach lab export).",
                        evidence={"runIds": [run_id], "engine": engine, "score": score},
                        repro=repro,
                        confidence=0.99,
                        suggested_next=f"Re-run seed from repro for {run_id}",
                    )
                )

            outfit = selected.get("outfit")
            if not outfit:
                findings.append(
                    Finding(
                        detector_id="integrity.ok_missing_outfit",
                        severity="critical",
                        category="integrity",
                        title="ok=true but selected.outfit is empty",
                        hypothesis="Success flag set without a concrete outfit selection.",
                        evidence={"runIds": [run_id], "engine": engine},
                        repro=repro,
                        confidence=0.95,
                        suggested_next=f"Inspect core result for {run_id}",
                    )
                )
            elif not _outfit_complete(outfit):
                findings.append(
                    Finding(
                        detector_id="integrity.incomplete_outfit",
                        severity="high",
                        category="integrity",
                        title="ok=true but outfit lacks required slots",
                        hypothesis=(
                            "Valid outfits need shoes and either pezzoUnico or top+bottom; "
                            "selection may have skipped structural validation."
                        ),
                        evidence={
                            "runIds": [run_id],
                            "engine": engine,
                            "slots": {
                                k: bool(outfit.get(k))
                                for k in ("pezzoUnico", "top", "bottom", "layer", "shoes")
                            },
                        },
                        repro=repro,
                        confidence=0.9,
                        suggested_next=f"Check _is_valid_outfit / core guards for {run_id}",
                    )
                )

            bd = selected.get("breakdown")
            if isinstance(bd, dict) and isinstance(score, (int, float)):
                components = [float(v) for k, v in bd.items() if k != "total" and isinstance(v, (int, float))]
                comp_sum = sum(components)
                total_field = bd.get("total")
                mismatches = []
                if abs(comp_sum - float(score)) > _BREAKDOWN_TOL:
                    mismatches.append({"kind": "sum_vs_score", "sum": comp_sum, "score": float(score)})
                if isinstance(total_field, (int, float)) and abs(float(total_field) - float(score)) > _BREAKDOWN_TOL:
                    mismatches.append(
                        {"kind": "total_vs_score", "total": float(total_field), "score": float(score)}
                    )
                if mismatches:
                    findings.append(
                        Finding(
                            detector_id="integrity.breakdown_mismatch",
                            severity="high",
                            category="integrity",
                            title="Score breakdown does not match selected.score",
                            hypothesis=(
                                "TraceSession snapshot / ScoreBreakdown total drifted from the "
                                "numeric score used for ranking."
                            ),
                            evidence={
                                "runIds": [run_id],
                                "engine": engine,
                                "mismatches": mismatches,
                                "componentSum": comp_sum,
                            },
                            repro=repro,
                            confidence=0.95,
                            suggested_next=f"Compare outfit_score return vs snapshot_breakdown for {run_id}",
                        )
                    )

            candidates = rec.get("candidates") or []
            if candidates and outfit:
                sel_ids = outfit_item_ids(outfit)
                sel_sig = _item_sig(sel_ids)
                found = False
                for cand in candidates:
                    c_ids = cand.get("itemIds")
                    if not c_ids and isinstance(cand.get("outfit"), dict):
                        c_ids = outfit_item_ids(cand["outfit"])
                    if _item_sig(c_ids) == sel_sig:
                        found = True
                        c_score = cand.get("score")
                        if (
                            isinstance(c_score, (int, float))
                            and isinstance(score, (int, float))
                            and abs(float(c_score) - float(score)) > _BREAKDOWN_TOL
                        ):
                            findings.append(
                                Finding(
                                    detector_id="integrity.selected_score_vs_candidate",
                                    severity="high",
                                    category="integrity",
                                    title="Selected outfit score differs from matching candidate",
                                    hypothesis=(
                                        "Selected score was recomputed or altered after candidate ranking."
                                    ),
                                    evidence={
                                        "runIds": [run_id],
                                        "engine": engine,
                                        "selectedScore": float(score),
                                        "candidateScore": float(c_score),
                                        "candidateRank": cand.get("rank"),
                                        "itemIds": sel_ids,
                                    },
                                    repro=repro,
                                    confidence=0.9,
                                    suggested_next=f"Diff scoring calls for selected vs candidate in {run_id}",
                                )
                            )
                        break
                if not found:
                    findings.append(
                        Finding(
                            detector_id="integrity.selected_not_in_candidates",
                            severity="high",
                            category="integrity",
                            title="Selected outfit not present in candidates list",
                            hypothesis=(
                                "Selection chose an outfit outside the exported candidate pool "
                                "(export bug or post-hoc mutation)."
                            ),
                            evidence={
                                "runIds": [run_id],
                                "engine": engine,
                                "selectedItemIds": sel_ids,
                                "candidateCount": len(candidates),
                            },
                            repro=repro,
                            confidence=0.85,
                            suggested_next=f"Verify candidates_scored export for {run_id}",
                        )
                    )

        if ok is False:
            # Failure is not itself a bug; surface only if error payload is empty.
            if not meta.get("error") and not (rec.get("meta") or {}).get("error"):
                findings.append(
                    Finding(
                        detector_id="integrity.fail_missing_error",
                        severity="medium",
                        category="integrity",
                        title="ok=false without error code",
                        hypothesis="Failed run lacks a stable error identifier for diagnosis.",
                        evidence={"runIds": [run_id], "engine": engine},
                        repro=repro,
                        confidence=0.8,
                        suggested_next=f"Ensure core sets error string on failure ({run_id})",
                    )
                )

    return findings
