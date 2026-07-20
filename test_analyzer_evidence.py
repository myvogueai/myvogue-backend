"""Tests for Engine Lab evidence packs, confidence/evidence strength, and auto-reproduce."""

from __future__ import annotations

import json
from pathlib import Path

from engine_lab.analyzer.evidence import (
    calibrate_confidence_level,
    confidence_level_from_float,
    score_evidence_strength,
)
from engine_lab.analyzer.evidence import EvidencePack
from engine_lab.analyzer.diagnose import diagnose_batch
from engine_lab.analyzer.finding import Finding
from engine_lab.analyzer.index import RunIndex
from engine_lab.analyzer.reproduce import (
    anomaly_holds_on_record,
    enrich_findings_with_evidence,
    generate_repro_script,
)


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


def _run(
    *,
    run_id: str = "r1",
    ok: bool = True,
    score: float | None = 10.0,
    breakdown: dict | None = None,
    outfit: dict | None = None,
    candidates: list | None = None,
    inventory_path: str = "fixtures/inventories/demo_casual_spring.json",
    request: dict | None = None,
) -> dict:
    if breakdown is None and score is not None:
        breakdown = {"color_pair_top_bottom": score, "total": score}
    return {
        "schemaVersion": "lab.v1",
        "runId": run_id,
        "engine": "outfit",
        "request": request or {"stile": "casual", "stagione": "primavera", "seed": "42-0"},
        "inventory": {
            "fixtureId": "demo_casual_spring",
            "path": inventory_path,
            "source": "fixture",
        },
        "selected": {
            "outfit": outfit,
            "score": score,
            "breakdown": breakdown,
            "selection": {"rank": 1},
        },
        "candidates": candidates if candidates is not None else [],
        "timingsMs": {"total": 1.2},
        "meta": {"ok": ok, "hostname": "test-host"},
    }


def test_confidence_level_from_float():
    assert confidence_level_from_float(0.95) == "high"
    assert confidence_level_from_float(0.8) == "medium"
    assert confidence_level_from_float(0.5) == "low"


def test_calibrate_confidence_bumps_on_confirm():
    assert calibrate_confidence_level(0.8, reproduction_status="confirmed") == "high"
    assert calibrate_confidence_level(0.95, reproduction_status="failed") == "medium"
    assert calibrate_confidence_level(0.8, reproduction_status="confirmed_offline") == "medium"


def test_evidence_strength_strong_when_confirmed_with_pack():
    pack = EvidencePack(
        run_ids=["r1"],
        inputs=[{"runId": "r1"}],
        outputs=[{"runId": "r1"}],
        suspected_function="main.are_compatible",
        repro_script_path="evidence/repro_x.py",
        repro_script="repro_x.py",
    )
    assert score_evidence_strength(pack, reproduction_status="confirmed") == "strong"
    empty = EvidencePack()
    assert score_evidence_strength(empty, reproduction_status="skipped") == "none"


def test_anomaly_holds_style_rule():
    outfit = {
        "top": _piece("t", "nero", stile="casual"),
        "bottom": _piece("b", "nero", stile="casual", cat="bottom"),
        "shoes": _piece("s", "nero", stile="casual", cat="scarpe"),
    }
    rec = _run(
        score=3.0,
        breakdown={"color_pair_top_bottom": 1.0, "style_mismatch": 0.0, "total": 3.0},
        outfit=outfit,
        request={"stile": "elegante", "stagione": "autunno", "seed": "s1"},
    )
    assert anomaly_holds_on_record("rule.style_target_ignored_without_mismatch", rec) is True
    # Retired C↔C contradiction detectors no longer hold as anomalies.
    assert anomaly_holds_on_record("rule.selected_has_identical_color_pairs", rec) is False


def test_enrich_builds_pack_and_script(tmp_path: Path):
    outfit = {
        "top": _piece("t", "nero", stile="casual"),
        "bottom": _piece("b", "nero", stile="casual", cat="bottom"),
        "shoes": _piece("s", "nero", stile="casual", cat="scarpe"),
    }
    rec = _run(
        score=3.0,
        breakdown={"color_pair_top_bottom": 1.0, "style_mismatch": 0.0, "total": 3.0},
        outfit=outfit,
        request={"stile": "elegante", "stagione": "autunno", "seed": "42-0"},
        inventory_path=str(Path("fixtures/inventories/demo_sparse_elegant.json").resolve())
        if Path("fixtures/inventories/demo_sparse_elegant.json").exists()
        else "fixtures/inventories/demo_sparse_elegant.json",
    )
    finding = Finding(
        detector_id="rule.style_target_ignored_without_mismatch",
        severity="medium",
        category="rule_contradiction",
        title="style",
        hypothesis="h",
        evidence={"runIds": ["r1"], "count": 1},
        repro={
            "engine": "outfit",
            "runId": "r1",
            "seed": "42-0",
            "inventoryPath": rec["inventory"]["path"],
            "request": rec["request"],
        },
        confidence=0.75,
        fingerprint="rule.style_target_ignored_without_mismatch|r1",
    )
    index = RunIndex(records=[rec])
    enrich_findings_with_evidence([finding], index, evidence_dir=tmp_path / "evidence", reproduce=True)

    assert finding.suspected_function
    assert finding.evidence_pack is not None
    assert finding.evidence_pack.inputs
    assert finding.evidence_pack.outputs
    assert finding.confidence_level in ("high", "medium", "low")
    assert finding.evidence_strength in ("strong", "moderate", "weak", "none")
    assert finding.reproduction.get("status") in (
        "confirmed",
        "confirmed_offline",
        "not_reproduced",
        "failed",
        "skipped",
    )
    assert finding.evidence_pack.repro_script_path
    assert Path(finding.evidence_pack.repro_script_path).exists()
    script = Path(finding.evidence_pack.repro_script_path).read_text(encoding="utf-8")
    assert "DETECTOR_ID" in script or "anomaly_holds" in script


def test_static_finding_repro_script():
    finding = Finding(
        detector_id="rule.same_color_hard_filter_vs_mono_bonus",
        severity="high",
        category="rule_contradiction",
        title="static",
        hypothesis="h",
        evidence={"runIds": [], "scope": "batch_static"},
        repro={"probe": "x"},
        confidence=0.95,
        fingerprint="rule.same_color_hard_filter_vs_mono_bonus|static",
    )
    pack = EvidencePack(suspected_function="main.are_compatible", notes=["static batch-level"])
    script = generate_repro_script(finding, pack, {"status": "confirmed_static"})
    assert "hard_filter_rejects_identical" in script
    assert "are_compatible" in script


def test_diagnose_writes_evidence_dir(tmp_path: Path):
    # Integrity finding so evidence packs/scripts are still produced after QA-01 retirement.
    outfit = {"top": _piece("t", "bianco"), "bottom": None, "shoes": None}
    rec = _run(
        score=2.0,
        breakdown={"color_pair_top_bottom": 2.0, "total": 2.0},
        outfit=outfit,
    )
    ndjson = tmp_path / "runs.ndjson"
    ndjson.write_text(json.dumps(rec) + "\n", encoding="utf-8")
    out = tmp_path / "out"
    report = diagnose_batch(tmp_path, out_dir=out, no_kb=True, reproduce=True)

    assert report["phase"] == "1.6-evidence"
    assert (out / "report.json").exists()
    assert (out / "evidence").is_dir()
    detector_ids = {f.get("detectorId") for f in report.get("findings") or []}
    assert "rule.same_color_hard_filter_vs_mono_bonus" not in detector_ids
    assert "integrity.incomplete_outfit" in detector_ids
    scripts = list((out / "evidence").glob("repro_*.py"))
    assert scripts, "expected at least one repro script"
    findings = report["findings"]
    assert findings
    f0 = findings[0]
    assert "confidenceLevel" in f0
    assert "evidenceStrength" in f0
    assert "suspectedFunction" in f0
    assert "evidencePack" in f0 or (f0.get("evidence") or {}).get("pack")
    assert report["summary"].get("byConfidenceLevel")
    assert report["summary"].get("byEvidenceStrength")
    md = (out / "report.md").read_text(encoding="utf-8")
    assert "Confidence & Evidence" in md
    assert "Evidence:" in md or "evidence" in md.lower()


def test_finding_to_dict_includes_levels():
    f = Finding(
        detector_id="integrity.x",
        severity="high",
        category="integrity",
        title="t",
        hypothesis="h",
        confidence=0.92,
        confidence_level="high",
        evidence_strength="moderate",
        suspected_function="main.foo",
    )
    d = f.to_dict()
    assert d["confidenceLevel"] == "high"
    assert d["evidenceStrength"] == "moderate"
    assert d["suspectedFunction"] == "main.foo"
