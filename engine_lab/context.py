"""TraceSession via contextvars — records score contributions without changing math."""

from __future__ import annotations

import time
from contextlib import contextmanager
from contextvars import ContextVar, Token
from typing import Any, Iterator

_current: ContextVar["TraceSession | None"] = ContextVar("engine_lab_trace", default=None)

# Stable contribution keys for outfit_score (+ extras applied outside it).
BREAKDOWN_KEYS = (
    "color_pair_piece_shoes",
    "color_pair_top_bottom",
    "color_pair_bottom_shoes",
    "color_pair_top_layer",
    "color_pair_bottom_layer",
    "color_pair_piece_layer",
    "palette_bias",
    "shoes",
    "toplayer",
    "shoes_layer_combo",
    "formality_tune",
    "visual_balance",
    "base_item_fit",
    "style_mismatch",
    "archetype_bonus",
    "pattern_penalty",
    "occasion_bonus",
    "variant_axis_bonus",
    "overlap_penalty",
)


class TraceSession:
    """Active lab sink for one generation run."""

    def __init__(self, *, run_id: str | None = None) -> None:
        self.run_id = run_id
        self.contributions: dict[str, float] = {}
        self.last_breakdown: dict[str, float] = {}
        self.timings_ms: dict[str, float] = {}
        self.meta: dict[str, Any] = {}
        self.selection: dict[str, Any] = {}
        self.candidates: list[dict[str, Any]] = []
        self.reason_signals: dict[str, Any] = {}
        # When True, the next outfit_score call copies its parts into contributions.
        self.commit_next_score: bool = False
        self._marks: dict[str, float] = {}
        self._token: Token | None = None

    @staticmethod
    def current() -> "TraceSession | None":
        return _current.get()

    def add(self, key: str, value: float) -> None:
        self.contributions[key] = self.contributions.get(key, 0.0) + float(value)

    def set_contribution(self, key: str, value: float) -> None:
        self.contributions[key] = float(value)

    def adopt_breakdown(self, parts: dict[str, float]) -> None:
        """Replace session contributions with a single outfit_score call's parts."""
        self.contributions = {k: float(v) for k, v in parts.items()}
        self.last_breakdown = dict(self.contributions)

    def mark(self, name: str) -> None:
        self._marks[name] = time.perf_counter()

    def measure(self, name: str, start_mark: str | None = None) -> float:
        end = time.perf_counter()
        if start_mark and start_mark in self._marks:
            ms = (end - self._marks[start_mark]) * 1000.0
        elif name in self._marks:
            ms = (end - self._marks[name]) * 1000.0
        else:
            ms = 0.0
        self.timings_ms[name] = self.timings_ms.get(name, 0.0) + ms
        return ms

    def snapshot_breakdown(self, total: float | None = None) -> dict[str, float]:
        out: dict[str, float] = {k: float(self.contributions.get(k, 0.0)) for k in BREAKDOWN_KEYS}
        for k, v in self.contributions.items():
            if k not in out:
                out[k] = float(v)
        components = [v for k, v in out.items() if k != "total"]
        computed = sum(components)
        out["total"] = float(total) if total is not None else computed
        return out


@contextmanager
def trace_session(run_id: str | None = None) -> Iterator[TraceSession]:
    session = TraceSession(run_id=run_id)
    token = _current.set(session)
    session._token = token
    try:
        session.mark("total")
        yield session
    finally:
        session.measure("total", "total")
        _current.reset(token)


def record(key: str, value: float) -> None:
    """No-op when no TraceSession is active (production default)."""
    sink = TraceSession.current()
    if sink is not None:
        sink.add(key, value)
