"""Tests for Engine Lab QA pipeline (lab infrastructure only)."""

from __future__ import annotations

import json
from pathlib import Path

from engine_lab.qa import run_qa_pipeline, write_findings_by_severity


def test_write_findings_ordered_by_severity(tmp_path: Path):
    report = {
        "createdAt": "2026-01-01T00:00:00+00:00",
        "source": "x",
        "metrics": {"runs": 2, "ok": 2},
        "summary": {
            "findingCount": 2,
            "gateFail": True,
            "bySeverity": {"high": 1, "medium": 1},
        },
        "findings": [
            {
                "severity": "medium",
                "title": "m",
                "detectorId": "rule.b",
                "category": "rule_contradiction",
                "confidence": 0.8,
                "confidenceLevel": "medium",
                "evidenceStrength": "weak",
            },
            {
                "severity": "high",
                "title": "h",
                "detectorId": "rule.a",
                "category": "rule_contradiction",
                "confidence": 0.9,
                "confidenceLevel": "high",
                "evidenceStrength": "strong",
                "suspectedFunction": "main.are_compatible",
            },
        ],
    }
    path = write_findings_by_severity(report, tmp_path / "findings.md")
    text = path.read_text(encoding="utf-8")
    assert "Findings by Severity" in text
    # high before medium
    assert text.index("[high]") < text.index("[medium]")


def test_run_qa_pipeline_end_to_end(tmp_path: Path):
    out = tmp_path / "qa"
    result = run_qa_pipeline(
        out_dir=out,
        fixtures=["fixtures/inventories/*.json"],
        engine="both",
        runs=2,
        seed_base=7,
        no_kb=True,
        no_reproduce=True,  # keep test fast; evidence packs still written
    )
    assert result["ok"] is True
    assert (out / "runs.ndjson").exists()
    assert (out / "report.json").exists()
    assert (out / "report.md").exists()
    assert (out / "findings.md").exists()
    assert (out / "qa_summary.json").exists()
    assert result["findingCount"] is not None
    assert Path(result["findingsMd"]).exists()
    findings_md = Path(result["findingsMd"]).read_text(encoding="utf-8")
    assert "Findings by Severity" in findings_md
    summary = json.loads((out / "qa_summary.json").read_text(encoding="utf-8"))
    assert summary["paths"]["findings"]
