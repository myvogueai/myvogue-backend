"""Map detector ids → suspected engine functions (lab-only hints, no engine edits)."""

from __future__ import annotations

# Detector → primary suspected symbol(s). Used for evidence packs only.
SUSPECTED_FUNCTIONS: dict[str, str] = {
    "integrity.ok_missing_score": "engine_lab.adapters.build_*_run_record / core result mapping",
    "integrity.invalid_score": "main.outfit_score (numeric scoring path)",
    "integrity.ok_missing_outfit": "outfit/quickpair core selection → adapter selected.outfit",
    "integrity.incomplete_outfit": "main._is_valid_outfit / core structural guards",
    "integrity.breakdown_mismatch": "engine_lab.context.TraceSession.snapshot_breakdown vs score total",
    "integrity.selected_score_vs_candidate": "selection path vs candidate ranking re-score",
    "integrity.selected_not_in_candidates": "adapters candidates export / post-hoc selection mutation",
    "integrity.fail_missing_error": "core error propagation (meta.error)",
    "rule.same_color_hard_filter_vs_mono_bonus": "main.are_compatible (must allow identical colors)",
    "rule.style_target_ignored_without_mismatch": "main.outfit_score style_mismatch (base_item only)",
}


def suspected_function_for(detector_id: str) -> str:
    return SUSPECTED_FUNCTIONS.get(detector_id, "")
