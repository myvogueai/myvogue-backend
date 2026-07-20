"""Detector registry for Phase 1 diagnose."""

from __future__ import annotations

from typing import Callable

from engine_lab.analyzer.detectors.integrity import detect_integrity
from engine_lab.analyzer.detectors.rule_contradiction import detect_rule_contradiction
from engine_lab.analyzer.finding import Finding
from engine_lab.analyzer.index import RunIndex

DetectorFn = Callable[[RunIndex], list[Finding]]

PHASE1_DETECTORS: list[tuple[str, DetectorFn]] = [
    ("integrity", detect_integrity),
    ("rule_contradiction", detect_rule_contradiction),
]


def run_phase1_detectors(index: RunIndex) -> list[Finding]:
    findings: list[Finding] = []
    for _name, fn in PHASE1_DETECTORS:
        findings.extend(fn(index))
    return findings
