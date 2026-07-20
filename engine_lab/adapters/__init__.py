"""Adapters: core results → RunRecord."""

from __future__ import annotations

from typing import Any
from uuid import uuid4

from engine_lab.normalize import slim_outfit_parts
from engine_lab.schema import RunRecord, ScoreBreakdown


def build_outfit_run_record(
    core,
    *,
    request: dict[str, Any],
    inventory: dict[str, Any],
    run_id: str | None = None,
    timings_extra: dict[str, float] | None = None,
    meta_extra: dict[str, Any] | None = None,
) -> RunRecord:
    rid = run_id or str(uuid4())
    timings = dict(core.timings_ms or {})
    if timings_extra:
        timings.update(timings_extra)

    breakdown = None
    if core.breakdown:
        breakdown = ScoreBreakdown.from_dict(core.breakdown, total=core.selected_score).to_dict()

    selected = {
        "outfit": slim_outfit_parts(core.selected) if core.selected else None,
        "score": core.selected_score,
        "breakdown": breakdown,
        "stylingReason": core.styling_reason,
        "description": core.description,
        "selection": core.selection,
    }

    meta = {
        "labEnabled": True,
        "ok": core.ok,
        "error": core.error,
        **(core.meta or {}),
        **(meta_extra or {}),
    }

    return RunRecord(
        engine="outfit",
        run_id=rid,
        request=request,
        inventory=inventory,
        selected=selected,
        candidates=list(core.candidates_scored or []),
        timings_ms=timings,
        meta=meta,
    )


def build_quickpair_run_record(
    core,
    *,
    request: dict[str, Any],
    inventory: dict[str, Any],
    run_id: str | None = None,
    timings_extra: dict[str, float] | None = None,
    meta_extra: dict[str, Any] | None = None,
) -> RunRecord:
    from engine_lab.engines.quickpair_core import _cand_to_outfit_parts

    rid = run_id or str(uuid4())
    timings = dict(core.timings_ms or {})
    if timings_extra:
        timings.update(timings_extra)

    breakdown = None
    if core.breakdown:
        breakdown = ScoreBreakdown.from_dict(core.breakdown, total=core.selected_score).to_dict()

    outfit = _cand_to_outfit_parts(core.selected) if core.selected else None
    selected = {
        "outfit": slim_outfit_parts(outfit) if outfit else None,
        "score": core.selected_score,
        "breakdown": breakdown,
        "stylingReason": core.styling_reason,
        "description": core.description,
        "debugReason": core.debug_reason,
        "selection": core.selection,
    }

    meta = {
        "labEnabled": True,
        "ok": core.ok,
        "error": core.error,
        "branch": core.branch,
        **(core.meta or {}),
        **(meta_extra or {}),
    }

    return RunRecord(
        engine="quickpair",
        run_id=rid,
        request=request,
        inventory=inventory,
        selected=selected,
        candidates=list(core.candidates_scored or []),
        timings_ms=timings,
        meta=meta,
    )
