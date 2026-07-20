"""Tests for Engine Lab Phase 1 diagnose (no scoring/generation changes)."""

from __future__ import annotations

import json
import math
from pathlib import Path

from engine_lab.analyzer.cluster import cluster_findings
from engine_lab.analyzer.detectors.integrity import detect_integrity
from engine_lab.analyzer.detectors.rule_contradiction import detect_rule_contradiction
from engine_lab.analyzer.diagnose import diagnose_batch
from engine_lab.analyzer.finding import Finding
from engine_lab.analyzer.index import RunIndex
from engine_lab.analyzer.oracles.color_policy import (
    hard_filter_rejects_identical,
    identical_color_pairs,
    is_monochrome_outfit,
)


def _run(
    *,
    run_id: str = "r1",
    engine: str = "outfit",
    ok: bool = True,
    score: float | None = 10.0,
    breakdown: dict | None = None,
    outfit: dict | None = None,
    candidates: list | None = None,
    error: str | None = None,
    request: dict | None = None,
) -> dict:
    if breakdown is None and score is not None:
        breakdown = {
            "color_pair_top_bottom": score,
            "total": score,
        }
    return {
        "schemaVersion": "lab.v1",
        "runId": run_id,
        "engine": engine,
        "request": request or {"stile": "casual", "stagione": "primavera", "seed": "s1"},
        "inventory": {"fixtureId": "demo", "path": "fixtures/x.json"},
        "selected": {
            "outfit": outfit,
            "score": score,
            "breakdown": breakdown,
            "selection": {"rank": 1, "branch": "test"},
        },
        "candidates": candidates if candidates is not None else [],
        "timingsMs": {"total": 1.0},
        "meta": {"ok": ok, "error": error},
    }


def _piece(pid: str, colore: str, stile: str = "casual", cat: str = "topBase") -> dict:
    return {
        "id": pid,
        "categoria": cat,
        "nome": pid,
        "colore": colore,
        "stile": stile,
        "stagione": "primavera",
        "pattern": None,
    }


def test_oracle_identical_color_allowed():
    # Product policy: monochrome allowed — hard filter must not reject C↔C.
    assert hard_filter_rejects_identical("nero", "nero") is False
    assert hard_filter_rejects_identical("nero", "bianco") is False
    outfit = {
        "top": _piece("t", "nero"),
        "bottom": _piece("b", "nero", cat="bottom"),
        "shoes": _piece("s", "nero", cat="scarpe"),
    }
    assert is_monochrome_outfit(outfit)
    pairs = identical_color_pairs(outfit)
    assert len(pairs) == 3


def test_integrity_breakdown_mismatch():
    rec = _run(
        score=10.0,
        breakdown={"color_pair_top_bottom": 5.0, "total": 10.0},
        outfit={
            "top": _piece("t", "bianco"),
            "bottom": _piece("b", "blu", cat="bottom"),
            "shoes": _piece("s", "bianco", cat="scarpe"),
        },
        candidates=[
            {
                "rank": 1,
                "score": 10.0,
                "itemIds": {"pezzoUnico": None, "top": "t", "bottom": "b", "layer": None, "shoes": "s"},
            }
        ],
    )
    findings = detect_integrity(RunIndex(records=[rec]))
    ids = {f.detector_id for f in findings}
    assert "integrity.breakdown_mismatch" in ids


def test_integrity_invalid_score():
    rec = _run(
        score=float("nan"),
        breakdown={"color_pair_top_bottom": 1.0, "total": 1.0},
        outfit={
            "top": _piece("t", "bianco"),
            "bottom": _piece("b", "blu", cat="bottom"),
            "shoes": _piece("s", "bianco", cat="scarpe"),
        },
    )
    findings = detect_integrity(RunIndex(records=[rec]))
    assert any(f.detector_id == "integrity.invalid_score" for f in findings)
    assert any(math.isnan(f.evidence.get("score", 0)) or f.detector_id == "integrity.invalid_score" for f in findings)


def test_integrity_incomplete_outfit():
    rec = _run(
        score=1.0,
        breakdown={"color_pair_top_bottom": 1.0, "total": 1.0},
        outfit={"top": _piece("t", "bianco"), "bottom": None, "shoes": None},
    )
    findings = detect_integrity(RunIndex(records=[rec]))
    assert any(f.detector_id == "integrity.incomplete_outfit" for f in findings)


def test_rule_qa01_not_emitted_when_policies_aligned():
    findings = detect_rule_contradiction(RunIndex(records=[]))
    ids = {f.detector_id for f in findings}
    assert "rule.same_color_hard_filter_vs_mono_bonus" not in ids


def test_rule_identical_color_pairs_not_flagged_as_contradiction():
    # Monochrome selected outfits are allowed — not a rule contradiction.
    outfit = {
        "top": _piece("t", "nero"),
        "bottom": _piece("b", "nero", cat="bottom"),
        "shoes": _piece("s", "nero", cat="scarpe"),
    }
    rec = _run(
        score=3.0,
        breakdown={
            "color_pair_top_bottom": 1.0,
            "visual_balance": 0.8,
            "total": 3.0,
        },
        outfit=outfit,
        candidates=[
            {
                "rank": 1,
                "score": 3.0,
                "itemIds": {"pezzoUnico": None, "top": "t", "bottom": "b", "layer": None, "shoes": "s"},
                "outfit": outfit,
            }
        ],
    )
    findings = detect_rule_contradiction(RunIndex(records=[rec]))
    ids = {f.detector_id for f in findings}
    assert "rule.selected_has_identical_color_pairs" not in ids
    assert "rule.monochrome_selected_vs_hard_filter" not in ids
    assert "rule.candidates_have_identical_color_pairs" not in ids


def test_diagnose_writes_report(tmp_path: Path):
    outfit = {
        "top": _piece("t", "bianco"),
        "bottom": _piece("b", "blu", cat="bottom"),
        "shoes": _piece("s", "bianco", cat="scarpe"),
    }
    rec = _run(
        score=2.0,
        breakdown={"color_pair_top_bottom": 1.0, "color_pair_bottom_shoes": 1.0, "total": 2.0},
        outfit=outfit,
        candidates=[
            {
                "rank": 1,
                "score": 2.0,
                "itemIds": {"pezzoUnico": None, "top": "t", "bottom": "b", "layer": None, "shoes": "s"},
                "outfit": outfit,
            }
        ],
    )
    ndjson = tmp_path / "runs.ndjson"
    ndjson.write_text(json.dumps(rec) + "\n", encoding="utf-8")
    report = diagnose_batch(tmp_path, out_dir=tmp_path / "out", no_kb=True)
    assert (tmp_path / "out" / "report.json").exists()
    assert (tmp_path / "out" / "report.md").exists()
    assert report["schemaVersion"] == "lab.analyze.v1"
    md = (tmp_path / "out" / "report.md").read_text(encoding="utf-8")
    assert "Engine Lab Diagnose Report" in md
    # QA-01 must not reappear when monochrome policy is aligned.
    detector_ids = {f.get("detectorId") for f in report.get("findings") or []}
    assert "rule.same_color_hard_filter_vs_mono_bonus" not in detector_ids


def test_cluster_dedup():
    a = Finding(
        detector_id="integrity.x",
        severity="high",
        category="integrity",
        title="t",
        hypothesis="h",
        evidence={"runIds": ["1"]},
        fingerprint="integrity.x|1",
    )
    b = Finding(
        detector_id="integrity.x",
        severity="high",
        category="integrity",
        title="t",
        hypothesis="h",
        evidence={"runIds": ["1"]},
        fingerprint="integrity.x|1",
    )
    clusters = cluster_findings([a, b])
    assert len(clusters) == 1
    assert clusters[0]["count"] == 2
