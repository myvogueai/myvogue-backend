"""Non-regression for OUTFIT_ENUM_SELECTION feature flag."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

os.environ.setdefault("ENGINE_LAB_OFFLINE", "1")
os.environ.pop("OUTFIT_ENUM_SELECTION", None)

import main as m  # noqa: E402
from engine_lab.engines.outfit_core import run_outfit_core  # noqa: E402
from engine_lab.inventory.fixture import load_fixture  # noqa: E402


@pytest.fixture(autouse=True)
def _reset_flag():
    prev = m.OUTFIT_ENUM_SELECTION
    m.OUTFIT_ENUM_SELECTION = False
    yield
    m.OUTFIT_ENUM_SELECTION = prev


def _items():
    return load_fixture(_ROOT / "fixtures" / "inventories" / "demo_casual_spring.json").items


def test_flag_off_uses_baseline_argmax():
    m.OUTFIT_ENUM_SELECTION = False
    r = run_outfit_core(
        _items(), stile="casual", stagione="primavera", seed="flag-off-1", mode="top_k"
    )
    assert r.ok
    assert r.selection.get("branch") == "top_k_argmax"
    assert r.selection.get("mode") is None


def test_flag_on_uses_weighted_selection():
    m.OUTFIT_ENUM_SELECTION = True
    r = run_outfit_core(
        _items(), stile="casual", stagione="primavera", seed="flag-on-1", mode="top_k"
    )
    assert r.ok
    assert r.selection.get("mode") == "enumeration_selection"
    assert r.selection.get("branch") == "weighted_random_candidates"
    assert r.styling_reason
    assert r.description


def test_rollback_is_flag_only():
    m.OUTFIT_ENUM_SELECTION = True
    on = run_outfit_core(
        _items(), stile="casual", stagione="primavera", seed="rb-1", mode="top_k"
    )
    m.OUTFIT_ENUM_SELECTION = False
    off = run_outfit_core(
        _items(), stile="casual", stagione="primavera", seed="rb-1", mode="top_k"
    )
    assert on.ok and off.ok
    assert on.selection.get("mode") == "enumeration_selection"
    assert off.selection.get("branch") == "top_k_argmax"
