"""Load inventory from JSON fixtures."""

from __future__ import annotations

import json
from pathlib import Path

from engine_lab.inventory.base import InventoryBundle


def load_fixture(path: str | Path) -> InventoryBundle:
    path = Path(path)
    with path.open(encoding="utf-8") as f:
        data = json.load(f)
    items = list(data.get("items") or [])
    for it in items:
        it.setdefault("docId", it.get("id"))
        it.setdefault("id", it.get("docId"))
        it.setdefault("imageUrl", "https://example.test/lab.jpg")
    return InventoryBundle(
        source="fixture",
        items=items,
        fixture_id=data.get("id") or path.stem,
        stagione=data.get("stagione"),
        stile_default=data.get("stileDefault"),
        base_item_id=data.get("baseItemId"),
        meta={"path": str(path.resolve())},
    )


class FixtureInventoryLoader:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def load(self) -> InventoryBundle:
        return load_fixture(self.path)
