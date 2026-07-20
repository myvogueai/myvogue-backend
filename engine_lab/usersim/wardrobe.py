"""Synthetic wardrobe generation for virtual users."""

from __future__ import annotations

import random
from typing import Any

from engine_lab.usersim.personas import Persona

CATEGORIES = ("topBase", "bottom", "scarpe", "topLayer", "pezzoUnico")

_COLORS = [
    "bianco",
    "nero",
    "blu",
    "navy",
    "grigio",
    "beige",
    "marrone",
    "rosso",
    "verde",
    "azzurro",
]

_NAMES = {
    "topBase": ["Maglietta", "Camicia", "Polo", "Top", "Felpa leggera"],
    "bottom": ["Jeans", "Chino", "Pantaloni", "Gonna", "Shorts"],
    "scarpe": ["Sneaker", "Mocassino", "Stivaletto", "Sandalo", "Scarpa"],
    "topLayer": ["Giacca", "Blazer", "Cardigan", "Cappotto", "Gilet"],
    "pezzoUnico": ["Vestito", "Tuta", "Jumpsuit", "Abito"],
}


def _alloc_counts(total: int, *, shoe_count: int | None, rnd: random.Random) -> dict[str, int]:
    """Allocate items across categories; keep outfit-completeness feasible."""
    shoes = shoe_count if shoe_count is not None else max(2, total // 6)
    shoes = max(1, min(shoes, max(1, total // 3)))
    remaining = max(0, total - shoes)
    # Prefer tops/bottoms for complete outfits
    top = max(2, remaining // 3)
    bottom = max(2, remaining // 3)
    rem2 = max(0, remaining - top - bottom)
    layer = max(1, rem2 // 2) if rem2 else 1
    pezzo = max(0, rem2 - layer)
    # Adjust if overshoot
    counts = {
        "topBase": top,
        "bottom": bottom,
        "scarpe": shoes,
        "topLayer": layer,
        "pezzoUnico": pezzo,
    }
    while sum(counts.values()) < total:
        counts[rnd.choice(["topBase", "bottom", "topLayer"])] += 1
    while sum(counts.values()) > total:
        for k in ("pezzoUnico", "topLayer", "topBase", "bottom"):
            if counts[k] > (1 if k != "pezzoUnico" else 0):
                counts[k] -= 1
                break
        else:
            break
    # Ensure minimal completable wardrobe
    if counts["scarpe"] < 1:
        counts["scarpe"] = 1
    if counts["topBase"] < 1:
        counts["topBase"] = 1
    if counts["bottom"] < 1:
        counts["bottom"] = 1
    return counts


def _pick_color(palette: list[str], rnd: random.Random, *, prefer: float = 0.7) -> str:
    if palette and rnd.random() < prefer:
        return rnd.choice(palette)
    return rnd.choice(_COLORS)


def _make_item(
    *,
    doc_id: str,
    categoria: str,
    stile: str,
    stagione: str,
    colore: str,
    rnd: random.Random,
) -> dict[str, Any]:
    base = rnd.choice(_NAMES[categoria])
    nome = f"{base} {colore}"
    return {
        "docId": doc_id,
        "id": doc_id,
        "nome": nome,
        "categoria": categoria,
        "colore": colore,
        "stile": stile,
        "stagione": stagione,
        "imageUrl": f"https://example.test/lab/{doc_id}.jpg",
    }


def generate_wardrobe(persona: Persona, *, seed: int | None = None) -> list[dict[str, Any]]:
    """Build a realistic closet sized to the persona (schema compatible with fixtures)."""
    rnd = random.Random(seed if seed is not None else hash(persona.user_id) & 0xFFFFFFFF)
    shoe_count = persona.meta.get("shoeCount")
    if shoe_count is not None:
        shoe_count = int(shoe_count)
    counts = _alloc_counts(persona.wardrobe_size, shoe_count=shoe_count, rnd=rnd)

    stagione = "primavera"
    if persona.meta.get("seasonRotate"):
        stagione = rnd.choice(["primavera", "estate", "autunno", "inverno"])

    stile = persona.preferred_stile
    items: list[dict[str, Any]] = []
    seq = 0
    for cat, n in counts.items():
        for _ in range(n):
            seq += 1
            doc_id = f"{persona.user_id}_{cat}_{seq}"
            # Mix seasons slightly for seasonal_switcher
            seas = stagione
            if persona.meta.get("seasonRotate") and rnd.random() < 0.35:
                seas = rnd.choice(["primavera", "estate", "autunno", "inverno"])
            # Occasional style mix
            st = stile
            if rnd.random() < 0.12:
                st = rnd.choice(["casual", "elegante", "sportivo"])
            colore = _pick_color(persona.preferred_palette, rnd)
            items.append(
                _make_item(
                    doc_id=doc_id,
                    categoria=cat,
                    stile=st,
                    stagione=seas,
                    colore=colore,
                    rnd=rnd,
                )
            )
    rnd.shuffle(items)
    return items


def make_new_item(persona: Persona, existing: list[dict], *, day: int, seed: int) -> dict[str, Any]:
    """Add one new item (user buys something)."""
    rnd = random.Random(seed ^ (day * 7919) ^ hash(persona.user_id))
    cat = rnd.choices(
        ["topBase", "bottom", "scarpe", "topLayer", "pezzoUnico"],
        weights=[3, 3, 2, 2, 1],
        k=1,
    )[0]
    seq = len(existing) + 1
    doc_id = f"{persona.user_id}_{cat}_new_{day}_{seq}"
    return _make_item(
        doc_id=doc_id,
        categoria=cat,
        stile=persona.preferred_stile,
        stagione=rnd.choice(["primavera", "estate", "autunno", "inverno"]),
        colore=_pick_color(persona.preferred_palette, rnd, prefer=0.85),
        rnd=rnd,
    )
