"""Inventory loaders for Engine Lab."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass
class InventoryBundle:
    source: str  # fixture | firestore
    items: list[dict[str, Any]]
    fixture_id: str | None = None
    user_id: str | None = None
    stagione: str | None = None
    stile_default: str | None = None
    base_item_id: str | None = None
    meta: dict[str, Any] = field(default_factory=dict)

    def as_inventory_meta(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "fixtureId": self.fixture_id,
            "userId": self.user_id,
            "itemCount": len(self.items),
            "baseItemId": self.base_item_id,
            "stagione": self.stagione,
            "stileDefault": self.stile_default,
            **self.meta,
        }


class InventoryLoader(Protocol):
    def load(self) -> InventoryBundle: ...
