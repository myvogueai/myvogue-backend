"""Trait-driven action policy based on evidence-derived session quality."""

from __future__ import annotations

import random
from typing import Literal

from engine_lab.usersim.personas import Persona
from engine_lab.usersim.satisfaction import decision_from_session_quality
from engine_lab.usersim.state import UserState

Action = Literal[
    "skip",
    "outfit",
    "quickpair",
]


def should_open_today(state: UserState, day: int, rnd: random.Random) -> bool:
    """Open probability from engagement_base, weekend bias, and current engagement metric."""
    if state.churned:
        return False
    persona = state.persona
    traits = persona.traits
    weekday = day % 7
    is_weekend = weekday >= 5
    # weekend_bias < 1 → suppress weekdays
    day_factor = 1.0 if is_weekend else float(persona.weekend_bias)
    p = traits.engagement_base * day_factor * (0.55 + 0.45 * state.metrics.engagement)
    # High churn risk reduces opens (observable metric, not random emotion)
    p *= 1.0 - 0.5 * state.metrics.churn_risk
    return rnd.random() < max(0.02, min(0.98, p))


def choose_engine(persona: Persona, rnd: random.Random) -> Action:
    if persona.meta.get("preferQuickpair"):
        return "quickpair" if rnd.random() < 0.65 else "outfit"
    if persona.traits.fashion_interest > 0.7 and rnd.random() < 0.35:
        return "quickpair"
    return "outfit" if rnd.random() < 0.75 else "quickpair"


def decide_after_generation(
    *,
    session_quality: float,
    persona: Persona,
    session_regen_count: int,
    rnd: random.Random,
) -> str:
    return decision_from_session_quality(
        session_quality,
        persona.traits,
        session_regen_count=session_regen_count,
        rnd_roll=rnd.random(),
    )


def should_save(persona: Persona, session_quality: float, rnd: random.Random) -> bool:
    p = persona.traits.fashion_interest * 0.55 * session_quality
    return rnd.random() < p


def should_add_item(state: UserState, rnd: random.Random) -> bool:
    """Buy item when wardrobe coverage is low or fashion interest high + mild frustration."""
    traits = state.persona.traits
    coverage = 0.0
    if state.items:
        coverage = len(state.worn_item_ids()) / len(state.items)
    p = 0.02 * traits.fashion_interest
    if coverage < 0.35 and len(state.items) < 30:
        p += 0.04
    if state.metrics.frustration > 0.45 and traits.fashion_interest > 0.5:
        p += 0.03
    return rnd.random() < min(0.15, p)


def should_churn(state: UserState, day: int) -> tuple[bool, str | None]:
    """
    Churn only from thresholds on evidence-derived metrics / observable gaps.
    Reason is inferred later from evidence history.
    """
    persona = state.persona
    if state.metrics.frustration >= persona.churn_frustration_threshold:
        return True, None
    if state.metrics.churn_risk >= 0.85 and state.metrics.satisfaction < 0.40:
        return True, None
    if state.last_open_day is not None:
        gap = day - state.last_open_day
        if gap >= persona.churn_low_engagement_days and state.metrics.engagement < 0.35:
            return True, None
    if state.reject_streak >= 5 and state.metrics.frustration > 0.55:
        return True, None
    return False, None


def selection_mode(persona: Persona) -> str:
    return "explore" if persona.traits.exploration_drive >= 0.6 else "best"
