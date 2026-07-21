"""Ritual personas for Daily Outfit lab simulations."""

from __future__ import annotations

import random
from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True)
class RitualPersona:
    """Behavioral knobs for the daily ritual (not mood RNG)."""

    user_id: str
    archetype: str
    # Probabilities / thresholds in [0, 1]
    evening_open_p: float
    select_occasion_p: float  # given evening open
    change_occasion_p: float  # mid-cycle plan change
    morning_open_p: float
    push_tap_p: float  # if notif on and look ready
    feedback_worn_p: float
    feedback_skip_p: float
    feedback_save_p: float
    notif_enabled: bool
    wardrobe_complete: bool
    wardrobe_size: int
    preferred_occasion: str
    preferred_stile: str
    notes: str = ""
    meta: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["userId"] = d.pop("user_id")
        return d


_ARCHETYPES: dict[str, dict[str, Any]] = {
    "punctual": {
        "evening_open_p": 0.85,
        "select_occasion_p": 0.90,
        "change_occasion_p": 0.05,
        "morning_open_p": 0.95,
        "push_tap_p": 0.85,
        "feedback_worn_p": 0.70,
        "feedback_skip_p": 0.20,
        "feedback_save_p": 0.25,
        "notif_enabled": True,
        "wardrobe_complete": True,
        "wardrobe_size": 22,
        "preferred_occasion": "work",
        "preferred_stile": "casual",
        "notes": "Opens evening + morning; gives feedback.",
    },
    "distracted": {
        "evening_open_p": 0.25,
        "select_occasion_p": 0.30,
        "change_occasion_p": 0.10,
        "morning_open_p": 0.45,
        "push_tap_p": 0.20,
        "feedback_worn_p": 0.25,
        "feedback_skip_p": 0.15,
        "feedback_save_p": 0.05,
        "notif_enabled": True,
        "wardrobe_complete": True,
        "wardrobe_size": 18,
        "preferred_occasion": "casual",
        "preferred_stile": "casual",
        "notes": "Often ignores evening; sometimes opens morning; rare feedback.",
    },
    "notif_off": {
        "evening_open_p": 0.40,
        "select_occasion_p": 0.50,
        "change_occasion_p": 0.08,
        "morning_open_p": 0.55,
        "push_tap_p": 0.0,
        "feedback_worn_p": 0.45,
        "feedback_skip_p": 0.25,
        "feedback_save_p": 0.15,
        "notif_enabled": False,
        "wardrobe_complete": True,
        "wardrobe_size": 20,
        "preferred_occasion": "casual",
        "preferred_stile": "casual",
        "notes": "Notifications disabled — organic open only.",
    },
    "incomplete_wardrobe": {
        "evening_open_p": 0.70,
        "select_occasion_p": 0.80,
        "change_occasion_p": 0.05,
        "morning_open_p": 0.90,
        "push_tap_p": 0.70,
        "feedback_worn_p": 0.10,
        "feedback_skip_p": 0.10,
        "feedback_save_p": 0.05,
        "notif_enabled": True,
        "wardrobe_complete": False,
        "wardrobe_size": 4,
        "preferred_occasion": "casual",
        "preferred_stile": "casual",
        "notes": "Inventory too small → wardrobe_blocked path.",
        "meta": {"forceIncomplete": True},
    },
    "plan_changer": {
        "evening_open_p": 0.80,
        "select_occasion_p": 0.95,
        "change_occasion_p": 0.75,
        "morning_open_p": 0.90,
        "push_tap_p": 0.80,
        "feedback_worn_p": 0.50,
        "feedback_skip_p": 0.30,
        "feedback_save_p": 0.20,
        "notif_enabled": True,
        "wardrobe_complete": True,
        "wardrobe_size": 24,
        "preferred_occasion": "work",
        "preferred_stile": "elegante",
        "notes": "Frequently changes occasion after intent.",
    },
    "passive_default": {
        "evening_open_p": 0.05,
        "select_occasion_p": 0.0,
        "change_occasion_p": 0.0,
        "morning_open_p": 0.70,
        "push_tap_p": 0.60,
        "feedback_worn_p": 0.55,
        "feedback_skip_p": 0.25,
        "feedback_save_p": 0.10,
        "notif_enabled": True,
        "wardrobe_complete": True,
        "wardrobe_size": 16,
        "preferred_occasion": "casual",
        "preferred_stile": "casual",
        "notes": "Never sets intent; relies on auto-default + morning.",
    },
    "skipper": {
        "evening_open_p": 0.50,
        "select_occasion_p": 0.60,
        "change_occasion_p": 0.10,
        "morning_open_p": 0.85,
        "push_tap_p": 0.75,
        "feedback_worn_p": 0.15,
        "feedback_skip_p": 0.70,
        "feedback_save_p": 0.05,
        "notif_enabled": True,
        "wardrobe_complete": True,
        "wardrobe_size": 18,
        "preferred_occasion": "casual",
        "preferred_stile": "casual",
        "notes": "Opens often but skips wearing.",
    },
    "never_opens": {
        "evening_open_p": 0.0,
        "select_occasion_p": 0.0,
        "change_occasion_p": 0.0,
        "morning_open_p": 0.0,
        "push_tap_p": 0.0,
        "feedback_worn_p": 0.0,
        "feedback_skip_p": 0.0,
        "feedback_save_p": 0.0,
        "notif_enabled": True,
        "wardrobe_complete": True,
        "wardrobe_size": 20,
        "preferred_occasion": "casual",
        "preferred_stile": "casual",
        "notes": "Push may fire but user never opens — abandon with ready unseen.",
    },
}


def generate_ritual_personas(n: int, *, seed: int = 42) -> list[RitualPersona]:
    rnd = random.Random(seed)
    keys = list(_ARCHETYPES.keys())
    out: list[RitualPersona] = []
    for i in range(n):
        key = keys[i % len(keys)]
        # Slight jitter so duplicates aren't identical
        base = dict(_ARCHETYPES[key])
        meta = dict(base.pop("meta", {}) or {})
        jitter = lambda v, amp=0.04: max(0.0, min(1.0, v + rnd.uniform(-amp, amp)))  # noqa: E731
        p = RitualPersona(
            user_id=f"ritual_{key}_{i:03d}",
            archetype=key,
            evening_open_p=jitter(base["evening_open_p"]),
            select_occasion_p=jitter(base["select_occasion_p"]),
            change_occasion_p=jitter(base["change_occasion_p"]),
            morning_open_p=jitter(base["morning_open_p"]),
            push_tap_p=jitter(base["push_tap_p"]),
            feedback_worn_p=jitter(base["feedback_worn_p"]),
            feedback_skip_p=jitter(base["feedback_skip_p"]),
            feedback_save_p=jitter(base["feedback_save_p"]),
            notif_enabled=bool(base["notif_enabled"]),
            wardrobe_complete=bool(base["wardrobe_complete"]),
            wardrobe_size=int(base["wardrobe_size"]),
            preferred_occasion=str(base["preferred_occasion"]),
            preferred_stile=str(base["preferred_stile"]),
            notes=str(base["notes"]),
            meta=meta,
        )
        out.append(p)
    return out
