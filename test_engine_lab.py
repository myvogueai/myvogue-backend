"""Tests for Engine Lab instrumentation and non-regression of outfit_score."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

if not os.environ.get("GOOGLE_APPLICATION_CREDENTIALS", "").strip():
    os.environ.pop("GOOGLE_APPLICATION_CREDENTIALS", None)
os.environ.setdefault("ENGINE_LAB_OFFLINE", "1")

_MAIN_IMPORT_ERROR: str | None = None
try:
    import main as _main
except Exception as exc:  # pragma: no cover
    _main = None  # type: ignore[assignment]
    _MAIN_IMPORT_ERROR = f"{type(exc).__name__}: {exc}"

pytestmark = pytest.mark.skipif(
    _main is None,
    reason="import main fallito — " + (_MAIN_IMPORT_ERROR or "sconosciuto"),
)


def _item(item_id: str, nome: str, categoria: str, colore: str, stile: str, **extra):
    doc = {
        "docId": item_id,
        "id": item_id,
        "nome": nome,
        "categoria": categoria,
        "colore": colore,
        "stile": stile,
        "imageUrl": "https://example.test/img.jpg",
    }
    doc.update(extra)
    return doc


def test_outfit_score_unchanged_without_trace():
    top = _item("t1", "Maglietta bianca", "topBase", "bianco", "casual")
    bottom = _item("b1", "Jeans blu", "bottom", "blu", "casual")
    shoes = _item("sh1", "Sneaker bianche", "scarpe", "bianco", "casual")
    a = _main.outfit_score(top=top, bottom=bottom, shoes=shoes, target_style="casual")
    b = _main.outfit_score(top=top, bottom=bottom, shoes=shoes, target_style="casual")
    assert a == b


def test_breakdown_sums_to_score():
    from engine_lab.context import trace_session

    top = _item("t1", "Maglietta bianca", "topBase", "bianco", "casual")
    bottom = _item("b1", "Jeans blu", "bottom", "blu", "casual")
    shoes = _item("sh1", "Sneaker bianche Air Force", "scarpe", "bianco", "streetwear")
    layer = _item("l1", "Bomber nero", "topLayer", "nero", "casual")

    with trace_session() as sink:
        sink.commit_next_score = True
        score = _main.outfit_score(
            top=top,
            bottom=bottom,
            shoes=shoes,
            layer=layer,
            target_style="casual",
            prefer_palette=["bianco", "blu"],
            apply_archetype=True,
        )
        bd = sink.snapshot_breakdown(total=score)

    components = [v for k, v in bd.items() if k != "total"]
    assert abs(sum(components) - score) < 1e-6
    assert abs(bd["total"] - score) < 1e-6


def test_lab_runner_produces_run_record(tmp_path):
    from engine_lab.exporters import write_run_json
    from engine_lab.inventory.fixture import load_fixture
    from engine_lab.simulator.runner import run_single

    fixture = _ROOT / "fixtures" / "inventories" / "demo_casual_spring.json"
    if not fixture.exists():
        pytest.skip("fixture missing")
    bundle = load_fixture(fixture)
    for engine in ("outfit", "quickpair"):
        record = run_single(bundle, engine=engine, seed="lab-test-1")
        d = record.to_dict()
        assert d["schemaVersion"] == "lab.v1"
        assert d["engine"] == engine
        assert "selected" in d
        assert "candidates" in d
        assert "timingsMs" in d
        assert "request" in d
        assert "inventory" in d
        if d["meta"].get("ok"):
            assert d["selected"].get("score") is not None
            assert d["selected"].get("breakdown") is not None
            assert abs(
                sum(v for k, v in d["selected"]["breakdown"].items() if k != "total")
                - d["selected"]["score"]
            ) < 1e-4
        path = write_run_json(record, tmp_path / f"{engine}.json")
        assert path.exists()
