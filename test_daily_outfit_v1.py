"""Tests for Daily Outfit V1 FSM + lab suite smoke."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

os.environ.setdefault("ENGINE_LAB_OFFLINE", "1")

from engine_lab.daily_outfit import machine as fsm
from engine_lab.daily_outfit.personas import generate_ritual_personas
from engine_lab.daily_outfit.runner import run_daily_outfit_sim


def test_happy_path_worn():
    r = fsm.RitualState(user_id="u1", date="2026-03-01")
    assert fsm.apply_event(r, fsm.EVENING_WINDOW_OPEN).ok
    assert fsm.apply_event(r, fsm.SELECT_OCCASION, occasion="work").to_state == fsm.INTENT_CAPTURED
    assert fsm.apply_event(r, fsm.SCHEDULE_GEN).to_state == fsm.QUEUED
    assert fsm.apply_event(r, fsm.START_GEN).to_state == fsm.GENERATING
    assert fsm.apply_event(r, fsm.GEN_OK, suggestion_id="s1").to_state == fsm.READY
    assert fsm.apply_event(r, fsm.OPEN_APP_MORNING).to_state == fsm.MORNING_SURFACED
    assert fsm.apply_event(r, "mark_pending_feedback").to_state == fsm.PENDING_FEEDBACK
    assert fsm.apply_event(r, fsm.FEEDBACK_WORN).to_state == fsm.CLOSED_WORN


def test_passive_ignore_still_generates():
    r = fsm.RitualState(user_id="u1", date="2026-03-01")
    fsm.apply_event(r, fsm.EVENING_WINDOW_OPEN)
    fsm.apply_event(r, fsm.EVENING_TIMEOUT)
    assert r.state == fsm.INTENT_IGNORED
    fsm.apply_event(r, fsm.SCHEDULE_GEN)
    fsm.apply_event(r, fsm.START_GEN)
    fsm.apply_event(r, fsm.GEN_OK, suggestion_id="s1")
    assert r.state == fsm.READY
    assert fsm.effective_occasion(r) == fsm.DEFAULT_OCCASION


def test_notif_off_organic_open_ux_signal():
    r = fsm.RitualState(user_id="u1", date="2026-03-01", notif_enabled=False)
    fsm.apply_event(r, fsm.SCHEDULE_GEN)
    fsm.apply_event(r, fsm.START_GEN)
    fsm.apply_event(r, fsm.GEN_OK, suggestion_id="s1")
    tr = fsm.apply_event(r, fsm.OPEN_APP_MORNING)
    assert tr.ok
    assert "organic_open_notif_off" in tr.ux_signals


def test_change_occasion_after_surface_blocked():
    r = fsm.RitualState(user_id="u1", date="2026-03-01")
    for ev, kw in [
        (fsm.SELECT_OCCASION, {"occasion": "casual"}),
        (fsm.SCHEDULE_GEN, {}),
        (fsm.START_GEN, {}),
        (fsm.GEN_OK, {"suggestion_id": "s1"}),
        (fsm.OPEN_APP_MORNING, {}),
    ]:
        assert fsm.apply_event(r, ev, **kw).ok
    tr = fsm.apply_event(r, fsm.CHANGE_OCCASION, occasion="work")
    assert not tr.ok
    assert tr.error == "intent_locked"


def test_day_end_ready_unseen_is_abandon_not_skip():
    r = fsm.RitualState(user_id="u1", date="2026-03-01")
    fsm.apply_event(r, fsm.SCHEDULE_GEN)
    fsm.apply_event(r, fsm.START_GEN)
    fsm.apply_event(r, fsm.GEN_OK, suggestion_id="s1")
    tr = fsm.apply_event(r, fsm.DAY_END)
    assert tr.to_state == fsm.DAY_ABANDONED
    assert "ready_but_unseen_retention_leak" in tr.ux_signals


def test_wardrobe_blocked_path():
    r = fsm.RitualState(user_id="u1", date="2026-03-01")
    fsm.apply_event(r, fsm.SCHEDULE_GEN)
    fsm.apply_event(r, fsm.START_GEN)
    tr = fsm.apply_event(r, fsm.GEN_BLOCKED)
    assert tr.to_state == fsm.WARDROBE_BLOCKED
    assert "do_not_push_look_ready" in tr.ux_signals


def test_generate_ritual_personas_cover_archetypes():
    personas = generate_ritual_personas(8, seed=1)
    arches = {p.archetype for p in personas}
    assert "punctual" in arches
    assert "notif_off" in arches
    assert "incomplete_wardrobe" in arches
    assert "plan_changer" in arches


def test_save_after_worn_allowed():
    r = fsm.RitualState(user_id="u1", date="2026-03-01")
    for ev, kw in [
        (fsm.SELECT_OCCASION, {"occasion": "casual"}),
        (fsm.SCHEDULE_GEN, {}),
        (fsm.START_GEN, {}),
        (fsm.GEN_OK, {"suggestion_id": "s1"}),
        (fsm.OPEN_APP_MORNING, {}),
        (fsm.FEEDBACK_WORN, {}),
    ]:
        assert fsm.apply_event(r, ev, **kw).ok
    tr = fsm.apply_event(r, fsm.FEEDBACK_SAVED)
    assert tr.ok
    assert r.state == fsm.CLOSED_WORN
    assert r.meta.get("alsoSaved") is True


def test_lab_suite_smoke(tmp_path: Path):
    summary = run_daily_outfit_sim(users=8, days=5, seed=7, out_dir=tmp_path)
    assert summary["daySummaries"] == 40
    agg_path = Path(summary["paths"]["aggregateReportMd"])
    assert agg_path.exists()
    text = agg_path.read_text(encoding="utf-8")
    assert "Findings" in text
    assert "KPI" in text
    agg_json = json.loads(Path(summary["paths"]["aggregateReportJson"]).read_text(encoding="utf-8"))
    assert "findings" in agg_json
    assert agg_json["kpi"]["daysSimulated"] == 40


def test_feature_flag_default_off():
    # Import after env clear — module may already be loaded; check helper semantics.
    import main as m

    prev = m.DAILY_OUTFIT_V1
    try:
        m.DAILY_OUTFIT_V1 = False
        assert m.daily_outfit_v1_enabled() is False
        m.DAILY_OUTFIT_V1 = True
        assert m.daily_outfit_v1_enabled() is True
    finally:
        m.DAILY_OUTFIT_V1 = prev
