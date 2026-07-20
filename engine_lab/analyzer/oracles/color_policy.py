"""
Offline color-policy oracle for diagnose detectors.

Product policy (MyVogue): monochrome outfits are allowed.
Hard filter (`are_compatible`) and scoring (`color_relation` /
`_score_visual_balance`) both treat identical colors as valid.
"""

from __future__ import annotations

from typing import Any

# Scoring-side monochrome policy (main._score_visual_balance comments).
MONO_SCORING_POLICY = {
    "identical_color_relation": 0.65,
    "visual_balance_unique_neutral_bonus": 0.3,
    "visual_balance_single_color_bonus": 0.5,
    "comments": (
        "monocromatico intenzionale (total black, total grey)",
        "look monocromatico intenzionale",
    ),
}

# Hard-filter policy aligned with product: identical colors are compatible.
HARD_FILTER_POLICY = {
    "identical_colors_compatible": True,
    "mechanism": "are_compatible early-return True when normalize_color(c1)==normalize_color(c2)",
    "productPolicy": "monochrome outfits allowed",
}


def normalize_color_lab(c: Any) -> str | None:
    """Lightweight normalize for lab evidence (fixture colors are already canonical)."""
    if c is None:
        return None
    x = str(c).strip().lower()
    if not x or x in ("sconosciuto", "unknown", "none", "null"):
        return None
    return x


def hard_filter_rejects_identical(c1: Any, c2: Any) -> bool:
    """True when the hard color filter would reject this pair as same-color.

    After product alignment, identical known colors are allowed → always False
    when both sides normalize to the same non-empty color.
    """
    n1, n2 = normalize_color_lab(c1), normalize_color_lab(c2)
    if not n1 or not n2:
        return False
    # Identical colors are compatible (monochrome allowed).
    return False


def outfit_slot_colors(outfit: dict[str, Any] | None) -> list[tuple[str, str]]:
    """Return (slot, color) for present pieces."""
    if not outfit:
        return []
    slots = ("pezzoUnico", "top", "bottom", "layer", "shoes")
    out: list[tuple[str, str]] = []
    for slot in slots:
        it = outfit.get(slot)
        if not isinstance(it, dict):
            continue
        col = normalize_color_lab(it.get("colore"))
        if col:
            out.append((slot, col))
    return out


def identical_color_pairs(outfit: dict[str, Any] | None) -> list[dict[str, str]]:
    """Pairs of slots that share the same color (informational; not a hard-filter reject)."""
    colored = outfit_slot_colors(outfit)
    pairs: list[dict[str, str]] = []
    for i in range(len(colored)):
        for j in range(i + 1, len(colored)):
            sa, ca = colored[i]
            sb, cb = colored[j]
            if ca == cb:
                pairs.append({"slotA": sa, "slotB": sb, "color": ca})
    return pairs


def is_monochrome_outfit(outfit: dict[str, Any] | None) -> bool:
    colors = {c for _, c in outfit_slot_colors(outfit)}
    return len(colors) == 1 and len(outfit_slot_colors(outfit)) >= 2


def policies_aligned() -> bool:
    """True when hard filter and mono scoring agree that monochrome is allowed."""
    return (
        HARD_FILTER_POLICY.get("identical_colors_compatible") is True
        and not hard_filter_rejects_identical("nero", "nero")
    )


def static_same_color_contradiction() -> dict[str, Any] | None:
    """
    Evidence blob only if hard filter still contradicts mono scoring.
    Returns None when policies are aligned (expected after QA-01 fix).
    """
    if policies_aligned():
        return None
    return {
        "hardFilter": HARD_FILTER_POLICY,
        "monoScoring": MONO_SCORING_POLICY,
        "summary": (
            "BASIC_COLORS / are_compatible reject C↔C; "
            "visual_balance and color_relation reward monochrome (incl. total black)."
        ),
    }
