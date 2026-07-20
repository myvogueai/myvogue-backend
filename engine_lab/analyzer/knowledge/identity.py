"""
Stable identity for findings — independent of ephemeral runIds.

Permanent anomaly IDs are content-addressable: KB-{sha256(identityKey)[:12]}.
Same logical anomaly → same ID across batches and machines.
"""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any

from engine_lab.analyzer.finding import Finding

KB_ID_PREFIX = "KB-"


def _canon(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (str, int, float, bool)):
        return str(value)
    try:
        return json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)
    except TypeError:
        return str(value)


def _as_dict(finding: Finding | dict[str, Any]) -> dict[str, Any]:
    if isinstance(finding, Finding):
        return finding.to_dict()
    return dict(finding)


def _fixture_hint(d: dict[str, Any]) -> str:
    repro = d.get("repro") or {}
    if repro.get("fixtureId"):
        return str(repro["fixtureId"])
    evidence = d.get("evidence") or {}
    samples = evidence.get("samples") or []
    fixtures: set[str] = set()
    if isinstance(samples, list):
        for s in samples:
            if not isinstance(s, dict):
                continue
            r = s.get("repro") or {}
            if r.get("fixtureId"):
                fixtures.add(str(r["fixtureId"]))
    if fixtures:
        return ",".join(sorted(fixtures))
    return ""


def compute_identity_key(finding: Finding | dict[str, Any]) -> str:
    """
    Deterministic key for cross-batch matching.

    Prefer detector-level identity for aggregated findings; include fixture/engine
    and structural evidence for per-run integrity issues. Never use runIds.
    """
    d = _as_dict(finding)
    detector = str(d.get("detectorId") or "unknown")
    evidence = d.get("evidence") or {}
    repro = d.get("repro") or {}
    fp = str(d.get("fingerprint") or "")

    if fp.endswith("|static") or evidence.get("scope") == "batch_static":
        return f"{detector}|static"

    run_ids = evidence.get("runIds") or []
    aggregated = (
        evidence.get("scope") == "batch_static"
        or evidence.get("count") is not None
        or (isinstance(run_ids, list) and len(run_ids) > 1)
        or evidence.get("batchRuns") is not None
    )

    parts = [detector]
    fixture = _fixture_hint(d)
    engine = repro.get("engine") or evidence.get("engine")
    if engine:
        parts.append(f"engine={engine}")
    if fixture:
        parts.append(f"fixture={fixture}")

    if aggregated:
        # Class-level anomaly: stable across batches (ignore ephemeral colors/run mix).
        return detector

    # Per-run / structural
    for key in ("mismatches", "slots", "selectedItemIds", "itemIds"):
        if key in evidence:
            parts.append(f"{key}={_canon(evidence[key])}")
    title = str(d.get("title") or "").strip().lower()
    title = re.sub(r"\s+", " ", title)
    if title:
        parts.append(f"title={title[:80]}")
    return "|".join(parts)


def anomaly_id_for_key(identity_key: str) -> str:
    digest = hashlib.sha256(identity_key.encode("utf-8")).hexdigest()[:12]
    return f"{KB_ID_PREFIX}{digest}"


def anomaly_id_for_finding(finding: Finding | dict[str, Any]) -> tuple[str, str]:
    key = compute_identity_key(finding)
    return anomaly_id_for_key(key), key
