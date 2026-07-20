"""Offline oracles for diagnose detectors (no scoring side-effects)."""

from engine_lab.analyzer.oracles.color_policy import (
    HARD_FILTER_POLICY,
    MONO_SCORING_POLICY,
    hard_filter_rejects_identical,
    identical_color_pairs,
    is_monochrome_outfit,
    normalize_color_lab,
    outfit_slot_colors,
    policies_aligned,
    static_same_color_contradiction,
)

__all__ = [
    "HARD_FILTER_POLICY",
    "MONO_SCORING_POLICY",
    "hard_filter_rejects_identical",
    "identical_color_pairs",
    "is_monochrome_outfit",
    "normalize_color_lab",
    "outfit_slot_colors",
    "policies_aligned",
    "static_same_color_contradiction",
]
