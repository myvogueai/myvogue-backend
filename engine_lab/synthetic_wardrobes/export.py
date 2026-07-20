"""Export synthetic wardrobes to fixture JSON / InventoryBundle."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from engine_lab.inventory.base import InventoryBundle
from engine_lab.inventory.fixture import load_fixture
from engine_lab.synthetic_wardrobes.catalogs import WARDROBES


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def fixtures_dir() -> Path:
    return _repo_root() / "fixtures" / "inventories" / "synthetic"


def wardrobe_ids() -> list[str]:
    return list(WARDROBES.keys())


def get_wardrobe_meta(wardrobe_id: str) -> dict[str, Any]:
    if wardrobe_id not in WARDROBES:
        raise KeyError(f"Unknown wardrobe: {wardrobe_id}")
    return WARDROBES[wardrobe_id]


def wardrobe_to_fixture_payload(wardrobe_id: str) -> dict[str, Any]:
    meta = get_wardrobe_meta(wardrobe_id)
    return {
        "id": meta["id"],
        "name": meta["name"],
        "stagione": meta["stagione"],
        "stileDefault": meta["stileDefault"],
        "baseItemId": meta["baseItemId"],
        "items": list(meta["items"]),
    }


def write_fixture_json(wardrobe_id: str, path: Path | None = None) -> Path:
    payload = wardrobe_to_fixture_payload(wardrobe_id)
    out = path or (fixtures_dir() / f"{wardrobe_id}.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return out


def write_all_fixtures() -> list[Path]:
    return [write_fixture_json(wid) for wid in wardrobe_ids()]


def load_wardrobe_bundle(wardrobe_id: str) -> InventoryBundle:
    """Prefer on-disk fixture if present; otherwise build from catalog."""
    path = fixtures_dir() / f"{wardrobe_id}.json"
    if path.is_file():
        return load_fixture(path)
    meta = get_wardrobe_meta(wardrobe_id)
    items = [dict(it) for it in meta["items"]]
    for it in items:
        it.setdefault("docId", it.get("id"))
        it.setdefault("id", it.get("docId"))
        it.setdefault("imageUrl", "https://example.test/lab.jpg")
    return InventoryBundle(
        source="fixture",
        items=items,
        fixture_id=meta["id"],
        stagione=meta["stagione"],
        stile_default=meta["stileDefault"],
        base_item_id=meta["baseItemId"],
        meta={"path": "catalog", "name": meta["name"]},
    )


def default_fixture_paths() -> list[str]:
    write_all_fixtures()
    return [str(fixtures_dir() / f"{wid}.json") for wid in wardrobe_ids()]
