"""Tests for Synthetic Wardrobes catalogs + benchmark smoke."""

from __future__ import annotations

import os
import sys
from collections import Counter
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

os.environ.setdefault("ENGINE_LAB_OFFLINE", "1")


def test_catalog_sizes_and_taxonomy():
    from engine_lab.synthetic_wardrobes.catalogs import WARDROBES

    allowed_cat = {"topBase", "topLayer", "bottom", "scarpe", "pezzoUnico"}
    allowed_stile = {"casual", "elegante", "sportivo", "streetwear"}
    allowed_stagione = {"primavera", "estate", "autunno", "inverno"}

    for wid, meta in WARDROBES.items():
        items = meta["items"]
        assert len(items) == 50, wid
        ids = [it["id"] for it in items]
        assert len(ids) == len(set(ids)), f"duplicate ids in {wid}"
        for it in items:
            assert it["categoria"] in allowed_cat
            assert it["stile"] in allowed_stile
            assert it["stagione"] in allowed_stagione
            assert it.get("nome")
            assert it.get("colore")


def test_male_distribution():
    from engine_lab.synthetic_wardrobes.catalogs import MALE_CASUAL_50_ITEMS

    c = Counter(it["categoria"] for it in MALE_CASUAL_50_ITEMS)
    assert c["topBase"] == 18
    assert c["topLayer"] == 8
    assert c["bottom"] == 14
    assert c["scarpe"] == 10
    assert c.get("pezzoUnico", 0) == 0


def test_write_fixtures_and_load():
    from engine_lab.synthetic_wardrobes.export import load_wardrobe_bundle, write_all_fixtures

    paths = write_all_fixtures()
    assert len(paths) == 2
    for p in paths:
        assert p.is_file()
    b = load_wardrobe_bundle("male_casual_50")
    assert len(b.items) == 50


def test_gini_entropy_variety_helpers():
    from engine_lab.synthetic_wardrobes.metrics import (
        gini_index,
        shannon_entropy,
        variety_label,
        analyze_duplicates,
    )

    assert gini_index([1, 1, 1, 1]) == pytest.approx(0.0, abs=1e-9)
    assert gini_index([0, 0, 0, 100]) > 0.7
    assert shannon_entropy(Counter({"a": 1, "b": 1})) == pytest.approx(1.0)
    assert variety_label(20) == "Basso"
    assert variety_label(50) == "Medio"
    assert variety_label(80) == "Alto"

    dup = analyze_duplicates(
        ["a|b", "a|b", "a|c", "x|y|z"],
        [{"a", "b"}, {"a", "b"}, {"a", "c"}, {"x", "y", "z"}],
        near_threshold=0.75,
    )
    assert dup["identicalCount"] == 1
    # a|b vs a|c share 1/2 = 50% → not near; no near pairs expected
    assert dup["nearIdenticalPairCount"] == 0

    near = analyze_duplicates(
        ["t1|b1|s1", "t1|b1|s2"],
        [{"t1", "b1", "s1"}, {"t1", "b1", "s2"}],
        near_threshold=0.75,
    )
    # 2/3 ≈ 0.666 < 0.75
    assert near["nearIdenticalPairCount"] == 0

    near2 = analyze_duplicates(
        ["t1|b1|s1|l1", "t1|b1|s1|l2"],
        [{"t1", "b1", "s1", "l1"}, {"t1", "b1", "s1", "l2"}],
        near_threshold=0.75,
    )
    # 3/4 = 0.75
    assert near2["nearIdenticalPairCount"] == 1


def test_build_metrics_includes_quality_fields():
    from engine_lab.synthetic_wardrobes.metrics import build_wardrobe_metrics

    items = [
        {
            "id": "t1",
            "nome": "Top",
            "categoria": "topBase",
            "colore": "bianco",
            "stile": "casual",
            "stagione": "estate",
        },
        {
            "id": "b1",
            "nome": "Bottom",
            "categoria": "bottom",
            "colore": "blu",
            "stile": "casual",
            "stagione": "estate",
        },
        {
            "id": "s1",
            "nome": "Shoes",
            "categoria": "scarpe",
            "colore": "bianco",
            "stile": "casual",
            "stagione": "estate",
        },
        {
            "id": "unused",
            "nome": "Unused layer",
            "categoria": "topLayer",
            "colore": "nero",
            "stile": "elegante",
            "stagione": "inverno",
        },
    ]
    outfit = {
        "top": items[0],
        "bottom": items[1],
        "shoes": items[2],
    }
    gens = [
        {"kind": "outfit", "ok": True, "score": 0.8, "outfit": outfit},
        {"kind": "outfit", "ok": True, "score": 0.7, "outfit": outfit},
        {"kind": "outfit", "ok": False, "error": "x", "outfit": None},
    ]
    m = build_wardrobe_metrics(
        wardrobe_id="w",
        wardrobe_name="W",
        items=items,
        theoretical={"theoreticalPossible": 10},
        generations=gens,
        stile_default="casual",
        stagione_default="estate",
    )
    assert m["theoreticalCombinations"] == 10
    assert m["validCombinations"] == 2
    assert m["displayedOutfits"] == 2
    assert m["coveragePct"] == 75.0
    assert m["varietyScore"] == 50.0
    assert m["varietyLabel"] == "Medio"
    assert m["neverUsedCount"] == 1
    assert m["neverUsedItems"][0]["id"] == "unused"
    assert m["giniIndex"] is not None
    assert m["entropy"] is not None
    assert "duplicates" in m
    assert m["duplicates"]["identicalCount"] == 1
    assert m["categoryUsage"]
    assert m["colorUsage"]
    assert m["metricDefinitions"]


def test_recommendations_rules():
    from engine_lab.synthetic_wardrobes.recommendations import build_recommendations

    notes = build_recommendations(
        {
            "coveragePct": 60,
            "varietyScore": 25,
            "varietyLabel": "Basso",
            "giniIndex": 0.7,
            "entropy": 1.0,
            "entropyNormalized": 0.4,
            "uniqueOutfits": 4,
            "itemCount": 50,
            "neverUsedCount": 20,
            "neverUsedItems": [
                {"categoria": "topLayer"},
                {"categoria": "topLayer"},
                {"categoria": "topLayer"},
            ],
            "duplicates": {"identicalRatePct": 30, "nearIdenticalPairRatePct": 1, "duplicateRatePct": 30},
            "repetitionIndex": 0.3,
            "colorUsage": [{"key": "bianco", "pct": 40}],
            "itemUsageDetail": [
                {"colore": "bianco", "categoria": "scarpe", "nome": "Sneaker", "count": 10},
                {"colore": "rosso", "categoria": "topBase", "nome": "X", "count": 0},
            ],
            "categoryUsage": [{"key": "scarpe", "pct": 20, "count": 10}],
        }
    )
    text = " ".join(notes)
    assert "70%" in text or "Coverage" in text
    assert notes


def test_benchmark_smoke(tmp_path):
    from engine_lab.synthetic_wardrobes.runner import run_synthetic_wardrobes_benchmark

    summary = run_synthetic_wardrobes_benchmark(
        out_dir=tmp_path / "sw",
        wardrobe_ids_filter=["male_casual_50"],
        days=3,
        outfit_seeds=2,
        refresh_per_seed=1,
        quickpair_runs=2,
        seed=7,
    )
    assert summary["ok"]
    assert summary["wardrobes"] == ["male_casual_50"]
    m = summary["results"][0]["metrics"]
    assert m["theoreticalPossible"] is not None
    assert m["theoreticalPossible"] > 0
    assert m["varietyScore"] is not None
    assert m["giniIndex"] is not None
    assert m["entropy"] is not None
    assert "duplicates" in m
    assert (tmp_path / "sw" / "aggregate_report.md").is_file()
    assert (tmp_path / "sw" / "index.html").is_file()
    assert (tmp_path / "sw" / "male_casual_50" / "report.md").is_file()
    assert (tmp_path / "sw" / "male_casual_50" / "index.html").is_file()

    md = (tmp_path / "sw" / "male_casual_50" / "report.md").read_text(encoding="utf-8")
    for section in (
        "# Executive Summary",
        "# Outfit Statistics",
        "# Category Usage",
        "# Color Usage",
        "# Season Usage",
        "# Style Usage",
        "# Most Used Items",
        "# Least Used Items",
        "# Never Used Items",
        "# Duplicate Analysis",
        "# Recommendations",
    ):
        assert section in md

    html = (tmp_path / "sw" / "index.html").read_text(encoding="utf-8")
    assert "chart.js" in html.lower()
    assert "Coverage" in html
