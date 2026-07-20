"""Normalize clothing items for lab records (no image blobs)."""

from __future__ import annotations

from typing import Any


def item_id(it: dict | None) -> str | None:
    if not it:
        return None
    raw = it.get("docId") or it.get("id")
    return str(raw) if raw else None


def slim_item(it: dict | None) -> dict[str, Any] | None:
    if not it:
        return None
    return {
        "id": item_id(it),
        "categoria": it.get("categoria"),
        "nome": it.get("nome"),
        "colore": it.get("colore"),
        "stile": it.get("stile"),
        "stagione": it.get("stagione"),
        "pattern": it.get("pattern"),
    }


def slim_outfit_parts(parts: dict[str, Any] | None) -> dict[str, Any]:
    parts = parts or {}
    keys = ("pezzoUnico", "top", "bottom", "layer", "shoes", "piece", "base")
    out: dict[str, Any] = {}
    for k in keys:
        if k in parts:
            out[k] = slim_item(parts.get(k) if isinstance(parts.get(k), dict) else None)
    return out


def outfit_item_ids(parts: dict[str, Any] | None) -> dict[str, str | None]:
    parts = parts or {}
    mapping = {
        "pezzoUnico": parts.get("pezzoUnico") or parts.get("piece"),
        "top": parts.get("top"),
        "bottom": parts.get("bottom"),
        "layer": parts.get("layer"),
        "shoes": parts.get("shoes"),
    }
    return {k: item_id(v if isinstance(v, dict) else None) for k, v in mapping.items()}


def category_counts(items: list[dict]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for it in items:
        cat = str(it.get("categoria") or "unknown")
        counts[cat] = counts.get(cat, 0) + 1
    return counts
