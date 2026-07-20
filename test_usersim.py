"""Tests for evidence-driven virtual-user simulator."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

os.environ.setdefault("ENGINE_LAB_OFFLINE", "1")

from engine_lab.usersim.personas import BehavioralProfile, generate_personas
from engine_lab.usersim.satisfaction import (
    EvidenceBundle,
    MetricState,
    decision_from_session_quality,
    evaluate_generation,
    evaluate_reject,
    infer_churn_reason,
    replay_metrics,
)
from engine_lab.usersim.schema import make_event
from engine_lab.usersim.wardrobe import generate_wardrobe


def test_generate_personas_and_wardrobes():
    personas = generate_personas(3, seed=7)
    assert len(personas) == 3
    assert len({p.user_id for p in personas}) == 3
    for p in personas:
        items = generate_wardrobe(p, seed=99)
        cats = {it["categoria"] for it in items}
        assert "scarpe" in cats
        assert "topBase" in cats
        assert "bottom" in cats
        assert len(items) >= 8


def test_generation_deltas_are_deterministic_and_evidenced():
    traits = BehavioralProfile(
        patience=0.3,
        fashion_interest=0.8,
        regen_propensity=0.9,
        repetition_tolerance=0.1,
        comfort_vs_style=0.7,
        exploration_drive=0.5,
        engagement_base=0.7,
        frustration_sensitivity=0.9,
    )
    metrics = MetricState()
    evidence = EvidenceBundle(
        engine_ok=True,
        engine_score=4.0,
        outfit_signature="a|b",
        item_ids=["a", "b"],
        shoe_id="sh1",
        repeat_outfit_count_14d=3,
        shoe_wear_share_14d=0.6,
        session_regen_count=2,
        style_match=0.2,
        comfort_match=0.2,
        wardrobe_size=20,
        ignored_item_share=0.6,
    )
    u1 = evaluate_generation(metrics, traits, evidence)
    u2 = evaluate_generation(metrics, traits, evidence)
    assert u1.deltas == u2.deltas
    assert "formula" in u1.evidence
    assert "sessionQuality" in u1.evidence
    assert u1.session_quality < 0.55  # repetition + low score → weaker quality


def test_low_repetition_tolerance_hurts_more_than_high():
    low = BehavioralProfile(
        patience=0.5,
        fashion_interest=0.5,
        regen_propensity=0.5,
        repetition_tolerance=0.1,
        comfort_vs_style=0.5,
        exploration_drive=0.5,
        engagement_base=0.5,
        frustration_sensitivity=0.8,
    )
    high = BehavioralProfile(
        patience=0.5,
        fashion_interest=0.5,
        regen_propensity=0.5,
        repetition_tolerance=0.9,
        comfort_vs_style=0.5,
        exploration_drive=0.5,
        engagement_base=0.5,
        frustration_sensitivity=0.8,
    )
    evidence = EvidenceBundle(
        engine_ok=True,
        engine_score=10.0,
        outfit_signature="x",
        repeat_outfit_count_14d=3,
        shoe_wear_share_14d=0.5,
        session_regen_count=0,
        style_match=0.8,
        comfort_match=0.8,
        wardrobe_size=15,
    )
    m = MetricState()
    q_low = evaluate_generation(m, low, evidence).session_quality
    q_high = evaluate_generation(m, high, evidence).session_quality
    assert q_low < q_high


def test_decision_regen_respects_patience_cap():
    impatient = BehavioralProfile(
        patience=0.1,
        fashion_interest=0.5,
        regen_propensity=1.0,
        repetition_tolerance=0.5,
        comfort_vs_style=0.5,
        exploration_drive=0.5,
        engagement_base=0.5,
        frustration_sensitivity=0.5,
    )
    # max_regen = int(1 + 0.1*3 + 1.0*2) = int(1+0.3+2)=3
    # With session_regen_count already at 3, mid quality should not regenerate
    d = decision_from_session_quality(0.5, impatient, session_regen_count=3, rnd_roll=0.0)
    assert d in ("accept", "reject", "leave")
    assert d != "regenerate"


def test_replay_metrics_from_events():
    traits = BehavioralProfile(
        patience=0.4,
        fashion_interest=0.6,
        regen_propensity=0.5,
        repetition_tolerance=0.3,
        comfort_vs_style=0.5,
        exploration_drive=0.4,
        engagement_base=0.6,
        frustration_sensitivity=0.7,
    )
    metrics = MetricState()
    evidence = EvidenceBundle(engine_ok=False, engine_error="FEW_ITEMS", wardrobe_size=5)
    upd = evaluate_generation(metrics, traits, evidence)
    events = [
        make_event(
            event_type="outfit_generate",
            user_id="u",
            day=1,
            evidence=upd.evidence,
            deltas=upd.deltas,
            metrics_after=upd.metrics_after,
        )
    ]
    metrics = MetricState.from_dict(upd.metrics_after)
    rej = evaluate_reject(
        metrics,
        traits,
        EvidenceBundle(engine_ok=True, engine_score=3.0, session_regen_count=2, reject_streak=2),
    )
    events.append(
        make_event(
            event_type="outfit_reject",
            user_id="u",
            day=1,
            evidence=rej.evidence,
            deltas=rej.deltas,
            metrics_after=rej.metrics_after,
        )
    )
    replayed = replay_metrics(events)
    assert replayed.to_dict() == MetricState.from_dict(rej.metrics_after).to_dict()


def test_infer_churn_reason_prefers_repetition_evidence():
    metrics = MetricState(satisfaction=0.3, frustration=0.8, engagement=0.4, churn_risk=0.7)
    history = [
        {
            "evidence": {
                "repeatOutfitCount14d": 5,
                "shoeWearShare14d": 0.2,
                "sessionRegenCount": 1,
                "engineOk": True,
                "uniqueOutfits14d": 2,
                "activeDays14d": 10,
            }
        }
    ]
    reason, support = infer_churn_reason(history, metrics)
    assert reason == "repetitive_outfits"
    assert support["repeatOutfitCount14d"] == 5


def test_usersim_short_run(tmp_path: Path):
    from engine_lab.usersim.runner import run_usersim

    out = tmp_path / "sim"
    summary = run_usersim(users=2, days=5, seed=42, out_dir=out)
    assert summary["ok"] is True
    assert (out / "events.ndjson").exists()
    assert (out / "runs.ndjson").exists()
    assert (out / "cohort.json").exists()
    assert (out / "aggregate_report.md").exists()
    assert summary.get("replayAllMatch") is True

    # Seed reproducibility: same seed → same churn count / mean sat
    out2 = tmp_path / "sim2"
    summary2 = run_usersim(users=2, days=5, seed=42, out_dir=out2)
    assert summary["churnedUsers"] == summary2["churnedUsers"]
    assert summary["meanSatisfaction"] == summary2["meanSatisfaction"]

    # Events carry deltas+formula when metrics change
    lines = (out / "events.ndjson").read_text(encoding="utf-8").strip().splitlines()
    events = [json.loads(x) for x in lines]
    metric_events = [e for e in events if e.get("deltas")]
    assert metric_events
    assert any((e.get("evidence") or {}).get("formula") for e in metric_events)
