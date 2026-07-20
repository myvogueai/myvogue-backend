"""Event and metric schemas for the evidence-driven user simulator."""

from __future__ import annotations

from typing import Any, Literal

SCHEMA_VERSION = "usersim.event.v1"
METRICS_SCHEMA = "usersim.metrics.v1"

EventType = Literal[
    "sim_start",
    "day_start",
    "day_skip",
    "outfit_generate",
    "outfit_regenerate",
    "outfit_accept",
    "outfit_reject",
    "outfit_save",
    "outfit_leave",
    "quickpair_generate",
    "quickpair_regenerate",
    "quickpair_accept",
    "quickpair_reject",
    "quickpair_save",
    "item_add",
    "item_laundry",
    "item_clean",
    "metrics_update",
    "churn",
    "sim_end",
]

ChurnReason = Literal[
    "repetitive_outfits",
    "overused_shoes",
    "excessive_regenerations",
    "low_variety",
    "engine_failures",
    "ignored_wardrobe_frustration",
    "low_engagement",
    "perfectionism_unmet",
    "none",
]

# Deterministic evidence keys that may appear on events / metric deltas.
EVIDENCE_KEYS = (
    "engineOk",
    "engineError",
    "engineScore",
    "outfitSignature",
    "itemIds",
    "shoeId",
    "repeatOutfitCount14d",
    "shoeWearShare14d",
    "sessionRegenCount",
    "styleMatch",
    "comfortMatch",
    "wardrobeSize",
    "wardrobeCoverage",
    "daysSinceLastOpen",
    "rejectStreak",
    "acceptStreak",
    "uniqueOutfits14d",
    "activeDays14d",
    "ignoredItemCount",
    "ignoredItemShare",
    "traitWeights",
    "formula",
    "inputs",
    "reason",
)


def make_event(
    *,
    event_type: EventType,
    user_id: str,
    day: int,
    evidence: dict[str, Any] | None = None,
    metrics_after: dict[str, float] | None = None,
    deltas: dict[str, float] | None = None,
    run_id: str | None = None,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a timeline event. All metric changes must attach evidence + deltas."""
    ev: dict[str, Any] = {
        "schemaVersion": SCHEMA_VERSION,
        "type": event_type,
        "userId": user_id,
        "day": day,
        "evidence": evidence or {},
    }
    if run_id:
        ev["runId"] = run_id
    if deltas:
        ev["deltas"] = deltas
    if metrics_after:
        ev["metricsAfter"] = metrics_after
    if extra:
        ev.update(extra)
    return ev
