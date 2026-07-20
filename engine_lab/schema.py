"""Shared RunRecord schema for outfit + quickpair lab runs."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Literal
from uuid import uuid4

from engine_lab import ENGINE_VERSION, SCHEMA_VERSION

EngineName = Literal["outfit", "quickpair"]


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class ScoreBreakdown:
    color_pair_piece_shoes: float = 0.0
    color_pair_top_bottom: float = 0.0
    color_pair_bottom_shoes: float = 0.0
    color_pair_top_layer: float = 0.0
    color_pair_bottom_layer: float = 0.0
    color_pair_piece_layer: float = 0.0
    palette_bias: float = 0.0
    shoes: float = 0.0
    toplayer: float = 0.0
    shoes_layer_combo: float = 0.0
    formality_tune: float = 0.0
    visual_balance: float = 0.0
    base_item_fit: float = 0.0
    style_mismatch: float = 0.0
    archetype_bonus: float = 0.0
    pattern_penalty: float = 0.0
    occasion_bonus: float = 0.0
    variant_axis_bonus: float = 0.0
    overlap_penalty: float = 0.0
    total: float = 0.0

    @classmethod
    def from_dict(cls, d: dict[str, float] | None, *, total: float | None = None) -> "ScoreBreakdown":
        raw = dict(d or {})
        known = {f.name for f in cls.__dataclass_fields__.values()}  # type: ignore[attr-defined]
        kwargs = {k: float(raw.get(k, 0.0)) for k in known if k != "total"}
        components_sum = sum(kwargs.values())
        kwargs["total"] = float(total) if total is not None else float(raw.get("total", components_sum))
        return cls(**kwargs)

    def to_dict(self) -> dict[str, float]:
        return asdict(self)


@dataclass
class CandidateRef:
    rank: int
    score: float
    item_ids: dict[str, str | None]
    breakdown: dict[str, float] | None = None
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "rank": self.rank,
            "score": self.score,
            "itemIds": self.item_ids,
        }
        if self.breakdown is not None:
            out["breakdown"] = self.breakdown
        if self.extra:
            out["extra"] = self.extra
        return out


@dataclass
class RunRecord:
    engine: EngineName
    request: dict[str, Any]
    inventory: dict[str, Any]
    selected: dict[str, Any]
    candidates: list[dict[str, Any]]
    timings_ms: dict[str, float]
    meta: dict[str, Any]
    schema_version: str = SCHEMA_VERSION
    run_id: str = field(default_factory=lambda: str(uuid4()))
    engine_version: str = ENGINE_VERSION
    created_at: str = field(default_factory=_utcnow_iso)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schemaVersion": self.schema_version,
            "runId": self.run_id,
            "engine": self.engine,
            "engineVersion": self.engine_version,
            "createdAt": self.created_at,
            "request": self.request,
            "inventory": self.inventory,
            "selected": self.selected,
            "candidates": self.candidates,
            "timingsMs": self.timings_ms,
            "meta": self.meta,
        }
