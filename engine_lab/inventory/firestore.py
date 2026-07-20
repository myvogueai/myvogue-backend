"""Load inventory from Firestore (read-only; no quota writes)."""

from __future__ import annotations

from engine_lab.inventory.base import InventoryBundle


class FirestoreInventoryLoader:
    """Reads clothingItems for a user. Requires Firebase already initialized via main."""

    def __init__(
        self,
        user_id: str,
        *,
        stagione: str | None = None,
        stile: str | None = None,
        base_item_id: str | None = None,
    ) -> None:
        self.user_id = user_id
        self.stagione = stagione
        self.stile = stile
        self.base_item_id = base_item_id

    def load(self) -> InventoryBundle:
        import main as m

        q = (
            m.db.collection("clothingItems")
            .where("userId", "==", self.user_id)
            .where("isDirty", "==", False)
        )
        if self.stagione:
            q = q.where("stagione", "==", m.normalize_stagione(self.stagione))
        if self.stile:
            q = q.where("stile", "==", m.normalize_stile(self.stile))

        items: list[dict] = []
        for doc in q.stream():
            d = doc.to_dict() or {}
            d["docId"] = doc.id
            d["id"] = doc.id
            d["stile"] = m.normalize_stile(d.get("stile"))
            d["stagione"] = m.normalize_stagione(d.get("stagione"))
            if d.get("colore"):
                d["colore"] = m.normalize_color(d.get("colore"))
            items.append(d)

        return InventoryBundle(
            source="firestore",
            items=items,
            user_id=self.user_id,
            stagione=self.stagione,
            stile_default=self.stile,
            base_item_id=self.base_item_id,
            meta={"queryStile": self.stile, "queryStagione": self.stagione},
        )
