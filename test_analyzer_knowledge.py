"""Tests for Engine Lab Knowledge Base (Phase 1.5)."""

from __future__ import annotations

import json
from pathlib import Path

from engine_lab.analyzer.diagnose import diagnose_batch
from engine_lab.analyzer.finding import Finding
from engine_lab.analyzer.knowledge.diff import diff_batches, diff_reports
from engine_lab.analyzer.knowledge.identity import anomaly_id_for_finding, compute_identity_key
from engine_lab.analyzer.knowledge.ingest import ingest_findings
from engine_lab.analyzer.knowledge.store import KnowledgeBase


def _finding(
    detector_id: str,
    *,
    title: str = "t",
    run_ids: list[str] | None = None,
    fingerprint: str = "",
    scope: str | None = None,
    count: int | None = None,
    severity: str = "high",
) -> Finding:
    evidence: dict = {"runIds": run_ids or []}
    if scope:
        evidence["scope"] = scope
    if count is not None:
        evidence["count"] = count
    return Finding(
        detector_id=detector_id,
        severity=severity,  # type: ignore[arg-type]
        category="rule_contradiction",
        title=title,
        hypothesis="h",
        evidence=evidence,
        repro={"fixtureId": "demo", "engine": "outfit", "seed": "1"},
        fingerprint=fingerprint,
    )


def test_identity_stable_across_run_ids():
    a = _finding("rule.selected_has_identical_color_pairs", run_ids=["r1", "r2"], count=2)
    b = _finding("rule.selected_has_identical_color_pairs", run_ids=["r9", "r8", "r7"], count=3)
    assert compute_identity_key(a) == compute_identity_key(b)
    assert anomaly_id_for_finding(a)[0] == anomaly_id_for_finding(b)[0]


def test_static_identity_distinct():
    static = _finding(
        "rule.same_color_hard_filter_vs_mono_bonus",
        fingerprint="rule.same_color_hard_filter_vs_mono_bonus|static",
        scope="batch_static",
    )
    other = _finding("rule.selected_has_identical_color_pairs", run_ids=["a", "b"], count=2)
    assert compute_identity_key(static) != compute_identity_key(other)
    assert compute_identity_key(static).endswith("|static")


def test_ingest_new_then_known(tmp_path: Path):
    kb_path = tmp_path / "kb.json"
    kb = KnowledgeBase(kb_path)
    f = _finding("rule.x", run_ids=["1", "2"], count=2)

    d1 = ingest_findings(kb, [f], source_path=str(tmp_path / "a" / "runs.ndjson"))
    assert d1["counts"]["new"] == 1
    assert d1["counts"]["known"] == 0
    assert d1["findings"][0]["novelty"] == "new"
    kid = d1["findings"][0]["kbId"]
    assert kid.startswith("KB-")

    kb2 = KnowledgeBase(kb_path)
    d2 = ingest_findings(kb2, [f], source_path=str(tmp_path / "b" / "runs.ndjson"))
    assert d2["counts"]["new"] == 0
    assert d2["counts"]["known"] == 1
    assert d2["findings"][0]["novelty"] == "known"
    assert d2["findings"][0]["kbId"] == kid
    anom = kb2.get(kid)
    assert anom is not None
    assert anom["occurrenceCount"] == 2
    assert len(anom["batches"]) == 2


def test_absent_detection(tmp_path: Path):
    kb_path = tmp_path / "kb.json"
    kb = KnowledgeBase(kb_path)
    f1 = _finding("rule.a", run_ids=["1", "2"], count=2)
    f2 = _finding("rule.b", run_ids=["3", "4"], count=2)
    ingest_findings(kb, [f1, f2], source_path=str(tmp_path / "b1" / "runs.ndjson"))
    kb = KnowledgeBase(kb_path)
    d = ingest_findings(kb, [f1], source_path=str(tmp_path / "b2" / "runs.ndjson"))
    assert d["counts"]["known"] == 1
    assert d["counts"]["absent"] == 1
    absent_detectors = {kb.get(i)["detectorId"] for i in d["absent"]}
    assert absent_detectors == {"rule.b"}


def test_diff_batches(tmp_path: Path):
    kb_path = tmp_path / "kb.json"
    kb = KnowledgeBase(kb_path)
    f1 = _finding("rule.a", run_ids=["1", "2"], count=2)
    f2 = _finding("rule.b", run_ids=["3", "4"], count=2)
    d1 = ingest_findings(kb, [f1, f2], source_path=str(tmp_path / "x" / "runs.ndjson"))
    kb = KnowledgeBase(kb_path)
    d2 = ingest_findings(kb, [f1], source_path=str(tmp_path / "y" / "runs.ndjson"))
    diff = diff_batches(kb, d1["batchId"], d2["batchId"])
    assert diff["counts"]["onlyInA"] == 1
    assert diff["counts"]["inBoth"] == 1


def test_diagnose_writes_kb_and_diff(tmp_path: Path):
    # Use an integrity anomaly so KB ingest still has findings after QA-01 retirement.
    outfit = {
        "top": {"id": "t", "categoria": "topBase", "nome": "t", "colore": "bianco", "stile": "casual"},
        "bottom": None,
        "shoes": None,
    }
    rec = {
        "schemaVersion": "lab.v1",
        "runId": "r1",
        "engine": "outfit",
        "request": {"stile": "casual", "stagione": "primavera", "seed": "s1"},
        "inventory": {"fixtureId": "demo", "path": "fixtures/x.json"},
        "selected": {
            "outfit": outfit,
            "score": 2.0,
            "breakdown": {
                "color_pair_top_bottom": 2.0,
                "total": 2.0,
            },
            "selection": {"rank": 1},
        },
        "candidates": [],
        "timingsMs": {"total": 1.0},
        "meta": {"ok": True, "error": None},
    }
    batch = tmp_path / "batch"
    batch.mkdir()
    (batch / "runs.ndjson").write_text(json.dumps(rec) + "\n", encoding="utf-8")
    kb_path = tmp_path / "lab_knowledge" / "kb.json"
    out1 = tmp_path / "out1"
    r1 = diagnose_batch(batch, out_dir=out1, kb_path=kb_path)
    assert (out1 / "report.json").exists()
    assert (out1 / "diff.json").exists()
    assert kb_path.exists()
    assert r1["knowledge"]["counts"]["new"] >= 1
    assert all(f.get("kbId") for f in r1["findings"])
    assert all(f.get("novelty") == "new" for f in r1["findings"])
    assert "rule.same_color_hard_filter_vs_mono_bonus" not in {
        f.get("detectorId") for f in r1["findings"]
    }

    out2 = tmp_path / "out2"
    r2 = diagnose_batch(batch, out_dir=out2, kb_path=kb_path)
    assert r2["knowledge"]["counts"]["new"] == 0
    assert r2["knowledge"]["counts"]["known"] >= 1
    assert all(f.get("novelty") == "known" for f in r2["findings"])

    ids1 = {f["kbId"] for f in r1["findings"]}
    ids2 = {f["kbId"] for f in r2["findings"]}
    assert ids1 == ids2

    diff = diff_reports(out1 / "report.json", out2 / "report.json")
    assert diff["counts"]["onlyInB"] == 0
    assert diff["counts"]["inBoth"] == len(ids1)
