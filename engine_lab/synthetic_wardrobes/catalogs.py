"""Hand-crafted synthetic wardrobe catalogs (~50 items each).

Items use the production taxonomy only:
  categoria: topBase | topLayer | bottom | scarpe | pezzoUnico
  stile: casual | elegante | sportivo | streetwear
  stagione: primavera | estate | autunno | inverno
  colore: BASIC_COLORS-compatible names

Optional metadata (ignored by engine): brand, wear, fabric, occasion.
"""

from __future__ import annotations

from typing import Any


def _item(
    doc_id: str,
    nome: str,
    categoria: str,
    colore: str,
    stile: str,
    stagione: str,
    *,
    brand: str | None = None,
    wear: str = "good",
    fabric: str | None = None,
    occasion: str | None = None,
    pattern: str | None = None,
) -> dict[str, Any]:
    out: dict[str, Any] = {
        "docId": doc_id,
        "id": doc_id,
        "nome": nome,
        "categoria": categoria,
        "colore": colore,
        "stile": stile,
        "stagione": stagione,
        "imageUrl": f"https://placehold.co/600x800/png?text={doc_id}",
        "wear": wear,
    }
    if brand:
        out["brand"] = brand
    if fabric:
        out["fabric"] = fabric
    if occasion:
        out["occasion"] = occasion
    if pattern:
        out["pattern"] = pattern
    return out


# ---------------------------------------------------------------------------
# Male Casual 50
# ---------------------------------------------------------------------------

MALE_CASUAL_50_ITEMS: list[dict[str, Any]] = [
    # --- topBase: 6 T-shirt ---
    _item("mc_tb01", "T-shirt bianca basic", "topBase", "bianco", "casual", "estate", brand="Uniqlo", fabric="cotone", wear="new"),
    _item("mc_tb02", "T-shirt nera slim", "topBase", "nero", "casual", "estate", brand="Zara", fabric="cotone", wear="good"),
    _item("mc_tb03", "T-shirt grigia melange", "topBase", "grigio", "casual", "primavera", brand="H&M", fabric="cotone", wear="worn"),
    _item("mc_tb04", "T-shirt navy regular", "topBase", "navy", "casual", "estate", brand="Mango", fabric="cotone", wear="good"),
    _item("mc_tb05", "T-shirt verde oliva", "topBase", "oliva", "streetwear", "autunno", brand="Pull&Bear", fabric="cotone", wear="good"),
    _item("mc_tb06", "T-shirt azzurra washed", "topBase", "azzurro", "casual", "estate", brand="Uniqlo", fabric="cotone", wear="worn"),
    # --- topBase: 5 Camicie ---
    _item("mc_tb07", "Camicia bianca Oxford", "topBase", "bianco", "elegante", "primavera", brand="Massimo Dutti", fabric="cotone", occasion="ufficio"),
    _item("mc_tb08", "Camicia azzurra popeline", "topBase", "azzurro", "elegante", "primavera", brand="Zara", fabric="cotone", occasion="ufficio"),
    _item("mc_tb09", "Camicia a quadri flanella", "topBase", "rosso", "casual", "autunno", brand="H&M", fabric="flanella", wear="worn", pattern="quadri"),
    _item("mc_tb10", "Camicia denim chiara", "topBase", "azzurro", "casual", "primavera", brand="Levi's", fabric="denim", wear="good"),
    _item("mc_tb11", "Camicia nera slim", "topBase", "nero", "elegante", "inverno", brand="Mango", fabric="cotone", occasion="sera"),
    # --- topBase: 4 Polo ---
    _item("mc_tb12", "Polo beige piqué", "topBase", "beige", "casual", "estate", brand="Lacoste", fabric="piqué", wear="good"),
    _item("mc_tb13", "Polo navy classica", "topBase", "navy", "casual", "primavera", brand="Ralph Lauren", fabric="piqué", wear="good"),
    _item("mc_tb14", "Polo bianca slim", "topBase", "bianco", "casual", "estate", brand="Zara", fabric="piqué", wear="new"),
    _item("mc_tb15", "Polo bordeaux", "topBase", "bordeaux", "casual", "autunno", brand="Mango", fabric="piqué", wear="good"),
    # --- topBase: 3 Maglioni ---
    _item("mc_tb16", "Maglione grigio cashmere-blend", "topBase", "grigio", "casual", "inverno", brand="Uniqlo", fabric="lana", wear="good"),
    _item("mc_tb17", "Maglione navy girocollo", "topBase", "navy", "elegante", "inverno", brand="Massimo Dutti", fabric="lana", wear="good"),
    _item("mc_tb18", "Maglione beige a coste", "topBase", "beige", "casual", "autunno", brand="H&M", fabric="cotone", wear="worn"),
    # --- topLayer: 3 Felpe ---
    _item("mc_tl01", "Felpa grigia cappuccio", "topLayer", "grigio", "sportivo", "autunno", brand="Nike", fabric="felpa", wear="worn"),
    _item("mc_tl02", "Felpa nera crewneck", "topLayer", "nero", "streetwear", "inverno", brand="Adidas", fabric="felpa", wear="good"),
    _item("mc_tl03", "Felpa navy zip", "topLayer", "navy", "casual", "primavera", brand="Uniqlo", fabric="felpa", wear="good"),
    # --- topLayer: 2 Cardigan ---
    _item("mc_tl04", "Cardigan beige fine", "topLayer", "beige", "casual", "autunno", brand="H&M", fabric="lana", wear="good"),
    _item("mc_tl05", "Cardigan grigio bottoni", "topLayer", "grigio", "elegante", "inverno", brand="Massimo Dutti", fabric="lana", wear="new"),
    # --- topLayer: 2 Giacche ---
    _item("mc_tl06", "Giacca denim media", "topLayer", "blu", "casual", "primavera", brand="Levi's", fabric="denim", wear="worn"),
    _item("mc_tl07", "Giacca bomber verde oliva", "topLayer", "oliva", "streetwear", "autunno", brand="Zara", fabric="nylon", wear="good"),
    # --- topLayer: 1 Blazer ---
    _item("mc_tl08", "Blazer navy leggero", "topLayer", "navy", "elegante", "primavera", brand="Zara", fabric="lana", occasion="ufficio", wear="good"),
    # --- bottom: 5 Jeans ---
    _item("mc_bt01", "Jeans blu dritto", "bottom", "blu", "casual", "primavera", brand="Levi's", fabric="denim", wear="good"),
    _item("mc_bt02", "Jeans nero slim", "bottom", "nero", "casual", "autunno", brand="Zara", fabric="denim", wear="good"),
    _item("mc_bt03", "Jeans grigio stonewash", "bottom", "grigio", "casual", "primavera", brand="H&M", fabric="denim", wear="worn"),
    _item("mc_bt04", "Jeans azzurro chiaro", "bottom", "azzurro", "casual", "estate", brand="Mango", fabric="denim", wear="new"),
    _item("mc_bt05", "Jeans blu scuro raw", "bottom", "navy", "casual", "inverno", brand="Levi's", fabric="denim", wear="good"),
    # --- bottom: 4 Chino ---
    _item("mc_bt06", "Chino beige classic", "bottom", "beige", "casual", "primavera", brand="Uniqlo", fabric="cotone", wear="good"),
    _item("mc_bt07", "Chino navy tapered", "bottom", "navy", "casual", "autunno", brand="Zara", fabric="cotone", wear="good"),
    _item("mc_bt08", "Chino oliva", "bottom", "oliva", "casual", "estate", brand="H&M", fabric="cotone", wear="worn"),
    _item("mc_bt09", "Chino grigio chiaro", "bottom", "grigio", "casual", "primavera", brand="Mango", fabric="cotone", wear="good"),
    # --- bottom: 3 eleganti ---
    _item("mc_bt10", "Pantalone nero sartoriale", "bottom", "nero", "elegante", "inverno", brand="Massimo Dutti", fabric="lana", occasion="ufficio"),
    _item("mc_bt11", "Pantalone grigio elegante", "bottom", "grigio", "elegante", "autunno", brand="Zara", fabric="lana", occasion="ufficio"),
    _item("mc_bt12", "Pantalone beige formale", "bottom", "beige", "elegante", "primavera", brand="Mango", fabric="cotone", occasion="cerimonia"),
    # --- bottom: 2 Shorts ---
    _item("mc_bt13", "Shorts chino beige", "bottom", "beige", "casual", "estate", brand="Uniqlo", fabric="cotone", wear="good"),
    _item("mc_bt14", "Shorts denim blu", "bottom", "blu", "casual", "estate", brand="Levi's", fabric="denim", wear="worn"),
    # --- scarpe: 3 Sneakers ---
    _item("mc_sh01", "Sneakers bianche minimal", "scarpe", "bianco", "casual", "primavera", brand="Adidas", fabric="pelle", wear="good"),
    _item("mc_sh02", "Sneakers nere low", "scarpe", "nero", "streetwear", "autunno", brand="Nike", fabric="pelle", wear="worn"),
    _item("mc_sh03", "Sneakers navy canvas", "scarpe", "navy", "casual", "estate", brand="Converse", fabric="tela", wear="good"),
    # --- scarpe: 2 eleganti ---
    _item("mc_sh04", "Derby nere lucide", "scarpe", "nero", "elegante", "inverno", brand="Geox", fabric="pelle", occasion="ufficio"),
    _item("mc_sh05", "Oxford marroni", "scarpe", "marrone", "elegante", "autunno", brand="Clarks", fabric="pelle", occasion="ufficio"),
    # --- scarpe: 2 Stivaletti ---
    _item("mc_sh06", "Stivaletti chelsea neri", "scarpe", "nero", "casual", "inverno", brand="Zara", fabric="pelle", wear="good"),
    _item("mc_sh07", "Stivaletti cognac", "scarpe", "marrone", "casual", "autunno", brand="Mango", fabric="pelle", wear="new"),
    # --- scarpe: 2 sportive ---
    _item("mc_sh08", "Running grigie", "scarpe", "grigio", "sportivo", "primavera", brand="Nike", fabric="mesh", wear="worn"),
    _item("mc_sh09", "Training nere", "scarpe", "nero", "sportivo", "estate", brand="Adidas", fabric="mesh", wear="good"),
    # --- scarpe: 1 Mocassino ---
    _item("mc_sh10", "Mocassini cognac", "scarpe", "marrone", "elegante", "primavera", brand="Geox", fabric="pelle", occasion="smart-casual"),
]

assert len(MALE_CASUAL_50_ITEMS) == 50


# ---------------------------------------------------------------------------
# Female Casual 50
# ---------------------------------------------------------------------------

FEMALE_CASUAL_50_ITEMS: list[dict[str, Any]] = [
    # --- topBase: Bluse (4) ---
    _item("fc_tb01", "Blusa bianca seta", "topBase", "bianco", "elegante", "primavera", brand="Mango", fabric="seta", occasion="ufficio"),
    _item("fc_tb02", "Blusa azzurra fluida", "topBase", "azzurro", "casual", "estate", brand="Zara", fabric="viscosa", wear="good"),
    _item("fc_tb03", "Blusa rosa cipria", "topBase", "rosa", "elegante", "primavera", brand="H&M", fabric="seta", wear="new"),
    _item("fc_tb04", "Blusa nera scollo V", "topBase", "nero", "elegante", "autunno", brand="Massimo Dutti", fabric="seta", occasion="sera"),
    # --- topBase: T-shirt (5) ---
    _item("fc_tb05", "T-shirt bianca cropped", "topBase", "bianco", "casual", "estate", brand="Uniqlo", fabric="cotone", wear="good"),
    _item("fc_tb06", "T-shirt nera basic", "topBase", "nero", "casual", "primavera", brand="Zara", fabric="cotone", wear="worn"),
    _item("fc_tb07", "T-shirt grigia oversized", "topBase", "grigio", "streetwear", "autunno", brand="Pull&Bear", fabric="cotone", wear="good"),
    _item("fc_tb08", "T-shirt beige soft", "topBase", "beige", "casual", "estate", brand="H&M", fabric="cotone", wear="new"),
    _item("fc_tb09", "T-shirt navy slim", "topBase", "navy", "casual", "primavera", brand="Mango", fabric="cotone", wear="good"),
    # --- topBase: Maglie (4) ---
    _item("fc_tb10", "Maglia beige a coste", "topBase", "beige", "casual", "autunno", brand="Zara", fabric="cotone", wear="good"),
    _item("fc_tb11", "Maglia nera lupetto", "topBase", "nero", "elegante", "inverno", brand="Massimo Dutti", fabric="lana", wear="good"),
    _item("fc_tb12", "Maglia bordeaux fine", "topBase", "bordeaux", "casual", "inverno", brand="H&M", fabric="lana", wear="worn"),
    # --- topBase: Canotte (3) ---
    _item("fc_tb13", "Canotta bianca rib", "topBase", "bianco", "casual", "estate", brand="Uniqlo", fabric="cotone", wear="good"),
    _item("fc_tb14", "Canotta nera slim", "topBase", "nero", "casual", "estate", brand="Zara", fabric="cotone", wear="good"),
    _item("fc_tb15", "Canotta beige soft", "topBase", "beige", "casual", "estate", brand="H&M", fabric="cotone", wear="worn"),
    # --- topLayer: Cardigan (3) ---
    _item("fc_tl01", "Cardigan beige lungo", "topLayer", "beige", "casual", "autunno", brand="Zara", fabric="lana", wear="good"),
    _item("fc_tl02", "Cardigan grigio corto", "topLayer", "grigio", "casual", "inverno", brand="H&M", fabric="lana", wear="worn"),
    _item("fc_tl03", "Cardigan nero fine", "topLayer", "nero", "elegante", "primavera", brand="Mango", fabric="cotone", wear="new"),
    # --- topLayer: Blazer (2) ---
    _item("fc_tl04", "Blazer nero sartoriale", "topLayer", "nero", "elegante", "autunno", brand="Zara", fabric="lana", occasion="ufficio"),
    _item("fc_tl05", "Blazer beige oversize", "topLayer", "beige", "elegante", "primavera", brand="Mango", fabric="lino", occasion="smart-casual"),
    # --- topLayer: Giacche (3) ---
    _item("fc_tl06", "Giacca denim classica", "topLayer", "blu", "casual", "primavera", brand="Levi's", fabric="denim", wear="good"),
    _item("fc_tl07", "Trench beige medio", "topLayer", "beige", "elegante", "primavera", brand="Zara", fabric="cotone", wear="good"),
    _item("fc_tl08", "Bomber nera leggera", "topLayer", "nero", "streetwear", "autunno", brand="Pull&Bear", fabric="nylon", wear="worn"),
    # --- bottom: Jeans (5) ---
    _item("fc_bt01", "Jeans blu mom", "bottom", "blu", "casual", "primavera", brand="Levi's", fabric="denim", wear="good"),
    _item("fc_bt02", "Jeans nero skinny", "bottom", "nero", "casual", "autunno", brand="Zara", fabric="denim", wear="good"),
    _item("fc_bt03", "Jeans bianco wide", "bottom", "bianco", "casual", "estate", brand="Mango", fabric="denim", wear="new"),
    _item("fc_bt04", "Jeans grigio straight", "bottom", "grigio", "casual", "inverno", brand="H&M", fabric="denim", wear="worn"),
    _item("fc_bt05", "Jeans azzurro chiaro", "bottom", "azzurro", "casual", "estate", brand="Zara", fabric="denim", wear="good"),
    # --- bottom: Pantaloni (4) ---
    _item("fc_bt06", "Pantalone nero palazzo", "bottom", "nero", "elegante", "autunno", brand="Massimo Dutti", fabric="crepe", occasion="ufficio"),
    _item("fc_bt07", "Pantalone beige dritto", "bottom", "beige", "casual", "primavera", brand="Zara", fabric="cotone", wear="good"),
    _item("fc_bt08", "Pantalone navy cigarette", "bottom", "navy", "elegante", "inverno", brand="Mango", fabric="lana", occasion="ufficio"),
    _item("fc_bt09", "Pantalone oliva cargo soft", "bottom", "oliva", "casual", "autunno", brand="H&M", fabric="cotone", wear="worn"),
    # --- bottom: Gonne (3) ---
    _item("fc_bt10", "Gonna midi nera", "bottom", "nero", "elegante", "autunno", brand="Zara", fabric="crepe", occasion="sera"),
    _item("fc_bt11", "Gonna denim blu", "bottom", "blu", "casual", "estate", brand="Levi's", fabric="denim", wear="good"),
    _item("fc_bt12", "Gonna plissettata beige", "bottom", "beige", "elegante", "primavera", brand="Mango", fabric="poliestere", wear="new"),
    # --- pezzoUnico: Abiti casual (5) ---
    _item("fc_pu01", "Abito nero midi casual", "pezzoUnico", "nero", "casual", "autunno", brand="Zara", fabric="viscosa", wear="good"),
    _item("fc_pu02", "Abito beige leggero", "pezzoUnico", "beige", "casual", "estate", brand="Mango", fabric="lino", wear="new"),
    _item("fc_pu03", "Abito floreale azzurro", "pezzoUnico", "azzurro", "casual", "primavera", brand="H&M", fabric="cotone", wear="good", pattern="floreale"),
    _item("fc_pu04", "Abito bianco lino", "pezzoUnico", "bianco", "elegante", "estate", brand="Massimo Dutti", fabric="lino", occasion="cerimonia"),
    _item("fc_pu05", "Abito bordeaux maniche lunghe", "pezzoUnico", "bordeaux", "elegante", "inverno", brand="Zara", fabric="maglia", wear="good"),
    # --- scarpe: Sneakers (3) ---
    _item("fc_sh01", "Sneakers bianche clean", "scarpe", "bianco", "casual", "primavera", brand="Adidas", fabric="pelle", wear="good"),
    _item("fc_sh02", "Sneakers nere platform", "scarpe", "nero", "streetwear", "autunno", brand="Nike", fabric="pelle", wear="worn"),
    _item("fc_sh03", "Sneakers beige low", "scarpe", "beige", "casual", "estate", brand="Veja", fabric="pelle", wear="new"),
    # --- scarpe: Décolleté (2) ---
    _item("fc_sh04", "Décolleté nere classiche", "scarpe", "nero", "elegante", "autunno", brand="Zara", fabric="pelle", occasion="sera"),
    _item("fc_sh05", "Décolleté nude", "scarpe", "beige", "elegante", "primavera", brand="Mango", fabric="pelle", occasion="cerimonia"),
    # --- scarpe: Sandali (2) ---
    _item("fc_sh06", "Sandali beige flat", "scarpe", "beige", "casual", "estate", brand="H&M", fabric="pelle", wear="good"),
    _item("fc_sh07", "Sandali neri con tacco", "scarpe", "nero", "elegante", "estate", brand="Zara", fabric="pelle", occasion="sera"),
    # --- scarpe: Stivaletti (2) ---
    _item("fc_sh08", "Stivaletti neri chelsea", "scarpe", "nero", "casual", "inverno", brand="Mango", fabric="pelle", wear="good"),
    _item("fc_sh09", "Stivaletti cognac", "scarpe", "marrone", "casual", "autunno", brand="Zara", fabric="pelle", wear="worn"),
    # --- scarpe: Mocassini (2) ---
    _item("fc_sh10", "Mocassini neri soft", "scarpe", "nero", "elegante", "primavera", brand="Geox", fabric="pelle", occasion="ufficio"),
]

assert len(FEMALE_CASUAL_50_ITEMS) == 50


WARDROBES: dict[str, dict[str, Any]] = {
    "male_casual_50": {
        "id": "male_casual_50",
        "name": "Male Casual 50",
        "stagione": "primavera",
        "stileDefault": "casual",
        "baseItemId": "mc_bt01",
        "items": MALE_CASUAL_50_ITEMS,
    },
    "female_casual_50": {
        "id": "female_casual_50",
        "name": "Female Casual 50",
        "stagione": "primavera",
        "stileDefault": "casual",
        "baseItemId": "fc_bt01",
        "items": FEMALE_CASUAL_50_ITEMS,
    },
}
