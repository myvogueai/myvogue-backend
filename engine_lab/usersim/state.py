"""Per-user simulation state (wardrobe, history, metrics)."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from engine_lab.normalize import item_id
from engine_lab.usersim.personas import Persona
from engine_lab.usersim.satisfaction import (
    EvidenceBundle,
    MetricState,
    extract_item_ids_from_outfit,
    outfit_signature_from_ids,
    score_style_comfort_match,
)


@dataclass
class UserState:
    persona: Persona
    items: list[dict[str, Any]]
    metrics: MetricState = field(default_factory=MetricState)
    dirty_until: dict[str, int] = field(default_factory=dict)  # item_id -> day available again
    wear_log: list[dict[str, Any]] = field(default_factory=list)  # {day, signature, itemIds, shoeId}
    favorites: list[str] = field(default_factory=list)  # outfit signatures
    last_open_day: int | None = None
    reject_streak: int = 0
    accept_streak: int = 0
    active_days: set[int] = field(default_factory=set)
    churned: bool = False
    churn_day: int | None = None
    churn_reason: str | None = None
    events: list[dict[str, Any]] = field(default_factory=list)
    preferred_palette: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not self.preferred_palette:
            self.preferred_palette = list(self.persona.preferred_palette)

    @property
    def user_id(self) -> str:
        return self.persona.user_id

    def available_items(self, day: int) -> list[dict[str, Any]]:
        out = []
        for it in self.items:
            iid = item_id(it)
            if iid and self.dirty_until.get(iid, -1) > day:
                continue
            out.append(it)
        return out

    def dirty_ids(self, day: int) -> set[str]:
        return {iid for iid, until in self.dirty_until.items() if until > day}

    def recent_ids(self, day: int, window: int = 5) -> set[str]:
        ids: set[str] = set()
        for entry in self.wear_log:
            if entry["day"] >= day - window:
                ids.update(x for x in entry.get("itemIds") or [] if x)
        return ids

    def signatures_in_window(self, day: int, window: int = 14) -> list[str]:
        return [e["signature"] for e in self.wear_log if e["day"] >= day - window and e.get("signature")]

    def shoe_counts_in_window(self, day: int, window: int = 14) -> Counter:
        c: Counter = Counter()
        for e in self.wear_log:
            if e["day"] >= day - window and e.get("shoeId"):
                c[e["shoeId"]] += 1
        return c

    def worn_item_ids(self) -> set[str]:
        ids: set[str] = set()
        for e in self.wear_log:
            ids.update(x for x in e.get("itemIds") or [] if x)
        return ids

    def build_evidence(
        self,
        day: int,
        *,
        engine_ok: bool,
        engine_error: str | None = None,
        engine_score: float | None = None,
        outfit: dict[str, Any] | None = None,
        session_regen_count: int = 0,
    ) -> EvidenceBundle:
        ids_map = extract_item_ids_from_outfit(outfit) if outfit else {}
        flat_ids = [v for v in ids_map.values() if v]
        sig = outfit_signature_from_ids(ids_map)
        shoe = ids_map.get("shoes")
        sigs = self.signatures_in_window(day, 14)
        repeat = sigs.count(sig) if sig else 0
        shoe_counts = self.shoe_counts_in_window(day, 14)
        total_shoes = sum(shoe_counts.values()) or 0
        shoe_share = (shoe_counts[shoe] / total_shoes) if shoe and total_shoes else 0.0
        # If this shoe not yet in log, estimate share if accepted now
        if shoe and total_shoes:
            shoe_share = (shoe_counts[shoe] + 1) / (total_shoes + 1)
        elif shoe:
            shoe_share = 1.0

        style_m, comfort_m = score_style_comfort_match(outfit, self.persona)
        wardrobe_size = len(self.items)
        worn = self.worn_item_ids()
        coverage = (len(worn) / wardrobe_size) if wardrobe_size else 0.0
        ignored = wardrobe_size - len(worn)
        ignored_share = (ignored / wardrobe_size) if wardrobe_size else 0.0
        days_since = 0 if self.last_open_day is None else max(0, day - self.last_open_day)
        active_14 = {d for d in self.active_days if d >= day - 14}
        unique_14 = len(set(self.signatures_in_window(day, 14)))

        return EvidenceBundle(
            engine_ok=engine_ok,
            engine_error=engine_error,
            engine_score=engine_score,
            outfit_signature=sig or None,
            item_ids=flat_ids,
            shoe_id=shoe,
            repeat_outfit_count_14d=repeat,
            shoe_wear_share_14d=shoe_share,
            session_regen_count=session_regen_count,
            style_match=style_m,
            comfort_match=comfort_m,
            wardrobe_size=wardrobe_size,
            wardrobe_coverage=coverage,
            days_since_last_open=days_since,
            reject_streak=self.reject_streak,
            accept_streak=self.accept_streak,
            unique_outfits_14d=unique_14,
            active_days_14d=len(active_14),
            ignored_item_count=ignored,
            ignored_item_share=ignored_share,
        )

    def record_wear(self, day: int, outfit: dict[str, Any] | None) -> None:
        ids_map = extract_item_ids_from_outfit(outfit) if outfit else {}
        flat = [v for v in ids_map.values() if v]
        sig = outfit_signature_from_ids(ids_map)
        self.wear_log.append(
            {
                "day": day,
                "signature": sig,
                "itemIds": flat,
                "shoeId": ids_map.get("shoes"),
            }
        )
        # Laundry: worn items dirty for 1–2 days
        for iid in flat:
            self.dirty_until[iid] = day + 1 + (hash(iid) % 2)

    def mark_clean(self, day: int) -> list[str]:
        cleaned = [iid for iid, until in list(self.dirty_until.items()) if until <= day]
        for iid in cleaned:
            del self.dirty_until[iid]
        return cleaned

    def season_for_day(self, day: int, total_days: int) -> str:
        if self.persona.meta.get("seasonRotate"):
            # Rotate through seasons across the horizon
            idx = (day * 4) // max(1, total_days)
            return ["primavera", "estate", "autunno", "inverno"][min(3, idx)]
        # Fixed by wardrobe majority
        counts: Counter = Counter()
        for it in self.items:
            if it.get("stagione"):
                counts[str(it["stagione"])] += 1
        if counts:
            return counts.most_common(1)[0][0]
        return "primavera"

    def stile_for_day(self, day: int) -> str:
        # Weekend slightly more casual if comfort-oriented
        weekday = day % 7
        is_weekend = weekday >= 5
        if is_weekend and self.persona.traits.comfort_vs_style < 0.4:
            return "casual"
        return self.persona.preferred_stile

    def occasion_for_day(self, day: int) -> str | None:
        occasions = self.persona.occasions or ["everyday"]
        weekday = day % 7
        if weekday >= 5 and "weekend" in occasions:
            return "weekend"
        if weekday < 5 and "work" in occasions:
            return "work"
        return occasions[0]
