"""Virtual user personas with behavioral traits (decision thresholds, not random mood)."""

from __future__ import annotations

import random
from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True)
class BehavioralProfile:
    """Traits in [0, 1]. Used as weights/thresholds on observable evidence — never as RNG mood."""

    patience: float
    fashion_interest: float
    regen_propensity: float
    repetition_tolerance: float
    comfort_vs_style: float  # 0=comfort-first, 1=style-first
    exploration_drive: float
    engagement_base: float
    frustration_sensitivity: float

    def to_dict(self) -> dict[str, float]:
        return asdict(self)


@dataclass
class Persona:
    user_id: str
    archetype: str
    traits: BehavioralProfile
    preferred_stile: str
    preferred_palette: list[str]
    occasions: list[str]
    wardrobe_size: int
    churn_frustration_threshold: float
    churn_low_engagement_days: int
    weekend_bias: float  # multiplier for weekday open probability (<1 → weekend-leaning)
    notes: str = ""
    meta: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "userId": self.user_id,
            "archetype": self.archetype,
            "traits": self.traits.to_dict(),
            "preferredStile": self.preferred_stile,
            "preferredPalette": list(self.preferred_palette),
            "occasions": list(self.occasions),
            "wardrobeSize": self.wardrobe_size,
            "churnFrustrationThreshold": self.churn_frustration_threshold,
            "churnLowEngagementDays": self.churn_low_engagement_days,
            "weekendBias": self.weekend_bias,
            "notes": self.notes,
            "meta": dict(self.meta),
        }


# Archetype centers: (traits dict, stile, palette, occasions, wardrobe_size, churn_thr, low_eng_days, weekend_bias)
_ARCHETYPES: dict[str, dict[str, Any]] = {
    "casual_daily": {
        "traits": dict(
            patience=0.65,
            fashion_interest=0.45,
            regen_propensity=0.25,
            repetition_tolerance=0.55,
            comfort_vs_style=0.25,
            exploration_drive=0.30,
            engagement_base=0.85,
            frustration_sensitivity=0.40,
        ),
        "stile": "casual",
        "palette": ["bianco", "blu", "navy", "grigio", "beige"],
        "occasions": ["everyday", "weekend"],
        "wardrobe_size": 18,
        "churn_thr": 0.78,
        "low_eng_days": 14,
        "weekend_bias": 1.0,
        "notes": "Opens most days; accepts good-enough outfits.",
    },
    "fashion_explorer": {
        "traits": dict(
            patience=0.55,
            fashion_interest=0.90,
            regen_propensity=0.75,
            repetition_tolerance=0.25,
            comfort_vs_style=0.75,
            exploration_drive=0.85,
            engagement_base=0.80,
            frustration_sensitivity=0.55,
        ),
        "stile": "casual",
        "palette": ["nero", "bianco", "rosso", "beige", "navy"],
        "occasions": ["everyday", "night_out", "work"],
        "wardrobe_size": 28,
        "churn_thr": 0.82,
        "low_eng_days": 10,
        "weekend_bias": 0.95,
        "notes": "High regen and save; low repetition tolerance.",
    },
    "minimal_closet": {
        "traits": dict(
            patience=0.50,
            fashion_interest=0.35,
            regen_propensity=0.35,
            repetition_tolerance=0.35,
            comfort_vs_style=0.30,
            exploration_drive=0.25,
            engagement_base=0.70,
            frustration_sensitivity=0.65,
        ),
        "stile": "casual",
        "palette": ["nero", "bianco", "grigio"],
        "occasions": ["everyday"],
        "wardrobe_size": 10,
        "churn_thr": 0.70,
        "low_eng_days": 12,
        "weekend_bias": 1.0,
        "notes": "Small wardrobe → repetition risk.",
    },
    "shoe_sparse": {
        "traits": dict(
            patience=0.55,
            fashion_interest=0.50,
            regen_propensity=0.40,
            repetition_tolerance=0.30,
            comfort_vs_style=0.40,
            exploration_drive=0.40,
            engagement_base=0.75,
            frustration_sensitivity=0.60,
        ),
        "stile": "casual",
        "palette": ["bianco", "nero", "blu", "marrone"],
        "occasions": ["everyday", "weekend"],
        "wardrobe_size": 20,
        "churn_thr": 0.72,
        "low_eng_days": 12,
        "weekend_bias": 1.0,
        "notes": "Few shoes relative to tops/bottoms.",
        "meta": {"shoeCount": 2},
    },
    "seasonal_switcher": {
        "traits": dict(
            patience=0.60,
            fashion_interest=0.55,
            regen_propensity=0.40,
            repetition_tolerance=0.45,
            comfort_vs_style=0.50,
            exploration_drive=0.50,
            engagement_base=0.72,
            frustration_sensitivity=0.50,
        ),
        "stile": "casual",
        "palette": ["beige", "marrone", "navy", "verde"],
        "occasions": ["everyday", "work"],
        "wardrobe_size": 22,
        "churn_thr": 0.80,
        "low_eng_days": 14,
        "weekend_bias": 1.0,
        "notes": "Rotates season preference over the sim horizon.",
        "meta": {"seasonRotate": True},
    },
    "weekend_only": {
        "traits": dict(
            patience=0.60,
            fashion_interest=0.40,
            regen_propensity=0.30,
            repetition_tolerance=0.50,
            comfort_vs_style=0.20,
            exploration_drive=0.35,
            engagement_base=0.55,
            frustration_sensitivity=0.45,
        ),
        "stile": "casual",
        "palette": ["blu", "bianco", "grigio"],
        "occasions": ["weekend"],
        "wardrobe_size": 14,
        "churn_thr": 0.85,
        "low_eng_days": 21,
        "weekend_bias": 0.25,
        "notes": "Mostly weekend opens.",
    },
    "quickpair_first": {
        "traits": dict(
            patience=0.55,
            fashion_interest=0.50,
            regen_propensity=0.35,
            repetition_tolerance=0.45,
            comfort_vs_style=0.35,
            exploration_drive=0.40,
            engagement_base=0.78,
            frustration_sensitivity=0.50,
        ),
        "stile": "casual",
        "palette": ["navy", "beige", "bianco", "nero"],
        "occasions": ["everyday", "work"],
        "wardrobe_size": 18,
        "churn_thr": 0.78,
        "low_eng_days": 14,
        "weekend_bias": 1.0,
        "notes": "Prefers QuickPair from a worn base item.",
        "meta": {"preferQuickpair": True},
    },
    "perfectionist": {
        "traits": dict(
            patience=0.25,
            fashion_interest=0.70,
            regen_propensity=0.90,
            repetition_tolerance=0.20,
            comfort_vs_style=0.80,
            exploration_drive=0.60,
            engagement_base=0.80,
            frustration_sensitivity=0.85,
        ),
        "stile": "elegante",
        "palette": ["nero", "bianco", "navy", "beige"],
        "occasions": ["work", "night_out"],
        "wardrobe_size": 24,
        "churn_thr": 0.65,
        "low_eng_days": 8,
        "weekend_bias": 0.90,
        "notes": "Low patience + high regen → perfectionism churn risk.",
    },
    "comfort_seeker": {
        "traits": dict(
            patience=0.70,
            fashion_interest=0.30,
            regen_propensity=0.20,
            repetition_tolerance=0.70,
            comfort_vs_style=0.10,
            exploration_drive=0.20,
            engagement_base=0.70,
            frustration_sensitivity=0.35,
        ),
        "stile": "casual",
        "palette": ["grigio", "blu", "beige", "nero"],
        "occasions": ["everyday"],
        "wardrobe_size": 16,
        "churn_thr": 0.88,
        "low_eng_days": 18,
        "weekend_bias": 1.0,
        "notes": "Comfort over style; high repetition tolerance.",
    },
    "churn_prone": {
        "traits": dict(
            patience=0.30,
            fashion_interest=0.40,
            regen_propensity=0.50,
            repetition_tolerance=0.25,
            comfort_vs_style=0.45,
            exploration_drive=0.40,
            engagement_base=0.50,
            frustration_sensitivity=0.90,
        ),
        "stile": "casual",
        "palette": ["nero", "bianco", "rosso"],
        "occasions": ["everyday", "weekend"],
        "wardrobe_size": 15,
        "churn_thr": 0.60,
        "low_eng_days": 7,
        "weekend_bias": 0.80,
        "notes": "Sensitive to friction; early churn likely.",
    },
}

ARCHETYPE_NAMES = list(_ARCHETYPES.keys())

_STILES = ("casual", "elegante", "sportivo")
_PALETTES = {
    "casual": ["bianco", "blu", "navy", "grigio", "beige", "nero"],
    "elegante": ["nero", "bianco", "navy", "beige", "grigio"],
    "sportivo": ["nero", "bianco", "blu", "grigio", "rosso"],
}


def _clamp01(x: float) -> float:
    return max(0.0, min(1.0, float(x)))


def _jitter_traits(center: dict[str, float], rnd: random.Random, spread: float = 0.08) -> BehavioralProfile:
    vals = {}
    for k, v in center.items():
        vals[k] = _clamp01(v + rnd.uniform(-spread, spread))
    return BehavioralProfile(**vals)


def generate_personas(n: int = 25, *, seed: int = 42) -> list[Persona]:
    """Generate n diverse personas; archetypes cycle with trait jitter."""
    if n < 1:
        raise ValueError("n must be >= 1")
    rnd = random.Random(seed)
    personas: list[Persona] = []
    names = list(ARCHETYPE_NAMES)
    for i in range(n):
        arch = names[i % len(names)]
        cfg = _ARCHETYPES[arch]
        traits = _jitter_traits(cfg["traits"], rnd)
        stile = cfg["stile"]
        if rnd.random() < 0.15:
            stile = rnd.choice(_STILES)
        palette = list(cfg["palette"])
        if rnd.random() < 0.2:
            palette = list(_PALETTES.get(stile, palette))
            rnd.shuffle(palette)
            palette = palette[: max(3, min(5, len(palette)))]
        size = int(cfg["wardrobe_size"] + rnd.randint(-2, 3))
        size = max(8, min(36, size))
        uid = f"vu_{i:02d}_{arch}"
        personas.append(
            Persona(
                user_id=uid,
                archetype=arch,
                traits=traits,
                preferred_stile=stile,
                preferred_palette=palette,
                occasions=list(cfg["occasions"]),
                wardrobe_size=size,
                churn_frustration_threshold=_clamp01(cfg["churn_thr"] + rnd.uniform(-0.03, 0.03)),
                churn_low_engagement_days=int(cfg["low_eng_days"]),
                weekend_bias=_clamp01(cfg["weekend_bias"] + rnd.uniform(-0.05, 0.05)),
                notes=cfg["notes"],
                meta=dict(cfg.get("meta") or {}),
            )
        )
    return personas
