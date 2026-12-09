"""Regression tests: free Lookbook must not reuse one outfit for every style.

Firestore is fully faked in memory; these tests never touch production.
"""

from __future__ import annotations

import asyncio
import copy
import json
import os
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

os.environ.setdefault("ENGINE_LAB_OFFLINE", "1")

import main as m  # noqa: E402


class _Doc:
    def __init__(self, doc_id, data):
        self.id = doc_id
        self._data = data

    @property
    def exists(self):
        return self._data is not None

    def to_dict(self):
        return copy.deepcopy(self._data) if self._data is not None else None


class _DocRef:
    def __init__(self, db, collection, doc_id):
        self.db = db
        self.collection = collection
        self.id = doc_id

    def get(self, transaction=None):
        return _Doc(self.id, self.db.store.get(self.collection, {}).get(self.id))

    def set(self, data, merge=False):
        bucket = self.db.store.setdefault(self.collection, {})
        if merge and self.id in bucket:
            merged = dict(bucket[self.id])
            merged.update(copy.deepcopy(data))
            bucket[self.id] = merged
        else:
            bucket[self.id] = copy.deepcopy(data)


class _Query:
    def __init__(self, db, collection, filters=()):
        self.db = db
        self.collection = collection
        self.filters = filters

    def where(self, field, op, value):
        assert op == "=="
        return _Query(self.db, self.collection, self.filters + ((field, value),))

    def stream(self):
        for doc_id, data in self.db.store.get(self.collection, {}).items():
            if all(data.get(field) == value for field, value in self.filters):
                yield _Doc(doc_id, data)


class _Collection:
    def __init__(self, db, name):
        self.db = db
        self.name = name

    def document(self, doc_id):
        return _DocRef(self.db, self.name, doc_id)

    def where(self, field, op, value):
        return _Query(self.db, self.name).where(field, op, value)


class _Transaction:
    def set(self, ref, data, merge=False):
        ref.set(data, merge=merge)


class FakeFirestore:
    def __init__(self):
        self.store = {}

    def collection(self, name):
        return _Collection(self, name)

    def transaction(self):
        return _Transaction()

    def put(self, collection, doc_id, data):
        self.store.setdefault(collection, {})[doc_id] = copy.deepcopy(data)


def _item(style, category, color="nero", season="estate"):
    return {
        "userId": "u1",
        "isDirty": False,
        "stagione": season,
        "stile": style,
        "categoria": category,
        "nome": f"{category} {style}",
        "colore": color,
        "imageUrl": f"https://example.test/{style}-{category}.jpg",
    }


def _seed_style(db, style, season="estate"):
    colors = {"topBase": "bianco", "bottom": "blu", "scarpe": "bianco"}
    for category in ("topBase", "bottom", "scarpe"):
        db.put(
            "clothingItems",
            f"{style}-{season}-{category}",
            _item(style, category, colors[category], season),
        )


@pytest.fixture()
def fake_db(monkeypatch):
    db = FakeFirestore()
    monkeypatch.setattr(m, "db", db)
    # The fake transaction is synchronous; bypass Firestore's decorator.
    monkeypatch.setattr(m.firestore, "transactional", lambda fn: fn)
    monkeypatch.setattr(m, "require_uid_match", lambda request, user_id: None)
    monkeypatch.setattr(m, "get_user_lang", lambda user_id, default="it": "it")
    monkeypatch.setattr(m, "is_effectively_premium", lambda user_id: False)
    monkeypatch.setattr(m, "_log_outfit_suggestion_safe", lambda **kwargs: None)
    return db


def _call_outfit(style=None, season="estate"):
    response = asyncio.run(
        m.genera_outfit(
            request=object(),
            stile=style,
            stagione=season,
            userId="u1",
            lang="it",
            premium=False,
            charge=False,
            maxOutfits=3,
            compact=False,
            noAI=True,
            preferColors="",
            excludeIds="",
            refreshSeed="test-seed",
        )
    )
    return response.status_code, json.loads(response.body)


def _call_outfit_with_headers(style=None, season="estate"):
    response = asyncio.run(
        m.genera_outfit(
            request=object(),
            stile=style,
            stagione=season,
            userId="u1",
            lang="it",
            premium=False,
            charge=False,
            maxOutfits=3,
            compact=False,
            noAI=True,
            preferColors="",
            excludeIds="",
            refreshSeed="test-seed",
        )
    )
    return response.status_code, json.loads(response.body), dict(response.headers)


def test_cache_doc_ids_differ_by_style_and_season():
    casual = m.free_daily_cache_doc_id("u1", "casual", "estate", "2026-12-09")
    elegante = m.free_daily_cache_doc_id("u1", "elegante", "estate", "2026-12-09")
    casual_winter = m.free_daily_cache_doc_id("u1", "casual", "inverno", "2026-12-09")

    assert casual == "u1_2026-12-09_casual_estate"
    assert len({casual, elegante, casual_winter}) == 3
    assert m.daily_doc_id("u1", date_iso="2026-12-09") == "u1_2026-12-09"


def test_requested_style_is_honored_for_each_lookbook_style(fake_db):
    for style in ("streetwear", "casual", "elegante"):
        _seed_style(fake_db, style)

    results = {style: _call_outfit(style) for style in ("streetwear", "casual", "elegante")}

    for style, (status, payload) in results.items():
        assert status == 200, payload
        assert payload["freeDaily"]["requested"] == style
        assert payload["freeDaily"]["used"] == style
        assert payload["freeDaily"]["fallback"] is False
        assert payload["topImage"] == f"https://example.test/{style}-topBase.jpg"
        # descrizione must be labeled with the requested/effective style,
        # not duplicated/mislabeled as another lookbook style.
        assert payload["descrizione"].startswith(f"Outfit {style} per estate:")
        for other in ("streetwear", "casual", "elegante"):
            if other != style:
                assert f"Outfit {other} per" not in payload["descrizione"]
        assert f"{style}-estate-topBase" in payload["usedItemIds"]

    cache_ids = set(fake_db.store["dailyOutfit"])
    assert cache_ids == {
        m.free_daily_cache_doc_id("u1", style, "estate")
        for style in ("streetwear", "casual", "elegante")
    }
    for style in ("streetwear", "casual", "elegante"):
        doc = fake_db.store["dailyOutfit"][m.free_daily_cache_doc_id("u1", style, "estate")]
        assert doc["meta"]["usedStyle"] == style
        assert doc["meta"]["usedItemIds"] == doc["payload"]["usedItemIds"]

    quota = fake_db.store["quota"]["u1"][m.today_iso_rome()]
    assert quota["freeDaily"] == 3
    assert quota["freeDailyByStyleSeason"] == {
        "streetwear|estate": 1,
        "casual|estate": 1,
        "elegante|estate": 1,
    }

    # Same style/season again: served from its own cache, quota unchanged.
    status, payload = _call_outfit("casual")
    assert status == 200
    assert payload["topImage"] == "https://example.test/casual-topBase.jpg"
    assert fake_db.store["quota"]["u1"][m.today_iso_rome()]["freeDaily"] == 3


def test_insufficient_requested_style_does_not_fall_back(fake_db):
    _seed_style(fake_db, "casual")

    status, payload = _call_outfit("elegante")

    assert status == 200
    assert payload["freeDaily"]["requested"] == "elegante"
    assert payload["freeDaily"]["used"] is None
    assert payload["freeDaily"]["fallback"] is False
    assert set(payload["freeDaily"]["missingByStyle"]) == {"elegante"}
    assert "dailyOutfit" not in fake_db.store
    assert "quota" not in fake_db.store


def test_no_requested_style_preserves_assigned_fallback(fake_db, monkeypatch):
    _seed_style(fake_db, "casual")
    monkeypatch.setattr(
        m,
        "daily_style_order",
        lambda user_id, date_iso: ["elegante", "casual", "streetwear", "sportivo"],
    )

    choice = m.choose_free_style_with_fallback("u1", "estate")

    assert choice["assigned"] == "elegante"
    assert choice["requested"] is None
    assert choice["used"] == "casual"
    assert choice["fallback"] is True


def test_legacy_cache_mismatch_is_not_reused_for_requested_style(fake_db):
    _seed_style(fake_db, "casual")
    fake_db.put(
        "dailyOutfit",
        m.legacy_daily_doc_id("u1"),
        {
            "payload": {
                "topImage": "https://example.test/legacy-elegante.jpg",
                "descrizione": "legacy elegante",
            },
            "meta": {
                "date": m.today_iso_rome(),
                "assignedStyle": "elegante",
                "usedStyle": "elegante",
                "fallback": False,
                "stagioneAtGeneration": "estate",
            },
        },
    )

    cached, _meta = m.read_cached_daily_outfit(
        "u1", "casual", "estate", requested_style="casual"
    )
    assert cached is None

    status, payload = _call_outfit("casual")
    assert status == 200, payload
    assert payload["topImage"] == "https://example.test/casual-topBase.jpg"
    assert payload["freeDaily"]["used"] == "casual"


def test_legacy_cache_match_is_reused_without_quota(fake_db):
    fake_db.put(
        "dailyOutfit",
        m.legacy_daily_doc_id("u1"),
        {
            "payload": {
                "topImage": "https://example.test/legacy-casual.jpg",
                "descrizione": "legacy casual",
            },
            "meta": {
                "date": m.today_iso_rome(),
                "assignedStyle": "casual",
                "usedStyle": "casual",
                "fallback": False,
                "stagioneAtGeneration": "estate",
            },
        },
    )

    status, payload = _call_outfit("casual")

    assert status == 200
    assert payload["topImage"] == "https://example.test/legacy-casual.jpg"
    assert "quota" not in fake_db.store


def test_quota_blocks_regeneration_same_style_season_and_rollback_is_specific(fake_db):
    m.reserve_free_daily_or_raise("u1", "casual", "estate")
    m.reserve_free_daily_or_raise("u1", "elegante", "estate")

    with pytest.raises(m.HTTPException) as exc:
        m.reserve_free_daily_or_raise("u1", "casual", "estate")
    # In-flight duplicate is BUSY, not QUOTA: must not trigger paywall.
    assert exc.value.status_code == 409
    assert exc.value.detail["code"] == "BUSY"
    assert exc.value.detail["reason"] == "style_season_reserved"
    assert exc.value.headers["Retry-After"] == "2"
    assert exc.value.detail["style"] == "casual"
    assert exc.value.detail["season"] == "estate"

    m.rollback_free_daily_if_any("u1", "casual", "estate")
    quota = fake_db.store["quota"]["u1"][m.today_iso_rome()]
    assert quota["freeDailyByStyleSeason"] == {
        "casual|estate": 0,
        "elegante|estate": 1,
    }
    assert quota["freeDaily"] == 1

    # After rollback, that specific slot can be reserved again.
    m.reserve_free_daily_or_raise("u1", "casual", "estate")
    quota = fake_db.store["quota"]["u1"][m.today_iso_rome()]
    assert quota["freeDailyByStyleSeason"]["casual|estate"] == 1


def test_daily_cap_four_total_across_styles_and_seasons(fake_db):
    assert m.FREE_DAILY_OUTFIT_CAP == 4
    for style in ("streetwear", "casual", "elegante", "sportivo"):
        _seed_style(fake_db, style, "estate")
    _seed_style(fake_db, "sportivo", "inverno")

    for style in ("streetwear", "casual", "elegante"):
        status, payload = _call_outfit(style, "estate")
        assert status == 200, payload
        assert payload["descrizione"].startswith(f"Outfit {style} per estate:")

    # 4th distinct generation (different style AND season) still fits:
    # changing season burns quota under the aggregate cap.
    status, payload = _call_outfit("sportivo", "inverno")
    assert status == 200, payload
    assert payload["descrizione"].startswith("Outfit sportivo per inverno:")

    # 5th distinct generation is blocked by the aggregate cap.
    status, payload = _call_outfit("sportivo", "estate")
    assert status == 429, payload
    assert payload["error"]["code"] == "QUOTA"
    assert payload["error"]["reason"] == "daily_cap"
    assert payload["error"]["limit"] == 4
    assert payload["error"]["used"] == 4
    assert payload["error"]["remaining"] == 0

    quota = fake_db.store["quota"]["u1"][m.today_iso_rome()]
    assert quota["freeDaily"] == 4
    assert "sportivo|estate" not in quota["freeDailyByStyleSeason"]

    # Cache hit after cap reached still works and consumes no quota.
    status, payload = _call_outfit("casual", "estate")
    assert status == 200, payload
    assert payload["descrizione"].startswith("Outfit casual per estate:")
    assert fake_db.store["quota"]["u1"][m.today_iso_rome()]["freeDaily"] == 4


def test_cap_rollback_frees_one_slot_transactionally(fake_db):
    m.reserve_free_daily_or_raise("u1", "casual", "estate")
    m.reserve_free_daily_or_raise("u1", "elegante", "estate")
    m.reserve_free_daily_or_raise("u1", "casual", "inverno")
    m.reserve_free_daily_or_raise("u1", "streetwear", "estate")

    with pytest.raises(m.HTTPException) as exc:
        m.reserve_free_daily_or_raise("u1", "sportivo", "estate")
    assert exc.value.status_code == 429
    assert exc.value.detail["reason"] == "daily_cap"
    assert exc.value.detail["limit"] == 4
    assert exc.value.detail["used"] == 4

    # Rollback frees only the failed slot; aggregate accounting stays exact.
    m.rollback_free_daily_if_any("u1", "casual", "inverno")
    quota = fake_db.store["quota"]["u1"][m.today_iso_rome()]
    assert quota["freeDaily"] == 3
    assert quota["freeDailyByStyleSeason"] == {
        "casual|estate": 1,
        "elegante|estate": 1,
        "casual|inverno": 0,
        "streetwear|estate": 1,
    }

    m.reserve_free_daily_or_raise("u1", "sportivo", "estate")
    quota = fake_db.store["quota"]["u1"][m.today_iso_rome()]
    assert quota["freeDaily"] == 4
    assert quota["freeDailyByStyleSeason"]["sportivo|estate"] == 1


def test_capitalized_requested_style_is_normalized_no_500(fake_db):
    _seed_style(fake_db, "casual")

    status, payload = _call_outfit("Casual")

    assert status == 200, payload
    assert payload["freeDaily"]["requested"] == "casual"
    assert payload["freeDaily"]["used"] == "casual"
    assert payload["descrizione"].startswith("Outfit casual per estate:")


def test_style_mismatch_is_controlled_error_before_quota(fake_db, monkeypatch):
    _seed_style(fake_db, "casual")
    monkeypatch.setattr(
        m,
        "choose_free_style_with_fallback",
        lambda user_id, stagione_l, requested_style=None: {
            "date": m.today_iso_rome(),
            "assigned": "elegante",
            "requested": requested_style,
            "used": "elegante",
            "fallback": False,
        },
    )

    status, payload = _call_outfit("casual")

    assert status == 500, payload
    assert payload["error"]["code"] == "STYLE_MISMATCH"
    assert "quota" not in fake_db.store
    assert "dailyOutfit" not in fake_db.store


def test_parallel_duplicate_same_style_waits_for_cache_not_429(fake_db, monkeypatch):
    _seed_style(fake_db, "casual")
    # First (parallel) request has reserved the slot but not yet written cache.
    m.reserve_free_daily_or_raise("u1", "casual", "estate")
    monkeypatch.setattr(m, "FREE_DAILY_CACHE_RETRY_ATTEMPTS", 3)
    monkeypatch.setattr(m, "FREE_DAILY_CACHE_RETRY_DELAY_SEC", 0)

    original_read = m.read_cached_daily_outfit
    calls = {"n": 0}

    def read_then_cache_appears(user_id, stile_l, stagione_l, requested_style=None):
        calls["n"] += 1
        # Calls 1-2 are the endpoint's pre-reservation cache checks.
        # On the bounded retry after the duplicate-slot 429, the first
        # request's cache has appeared.
        if calls["n"] >= 3:
            fake_db.put(
                "dailyOutfit",
                m.free_daily_cache_doc_id("u1", "casual", "estate"),
                {
                    "payload": {
                        "topImage": "https://example.test/casual-topBase.jpg",
                        "descrizione": "Outfit casual per estate: topBase casual.",
                        "usedItemIds": ["casual-estate-topBase"],
                    },
                    "meta": {
                        "date": m.today_iso_rome(),
                        "assignedStyle": "casual",
                        "requestedStyle": "casual",
                        "usedStyle": "casual",
                        "fallback": False,
                        "stagioneAtGeneration": "estate",
                    },
                },
            )
        return original_read(user_id, stile_l, stagione_l, requested_style=requested_style)

    monkeypatch.setattr(m, "read_cached_daily_outfit", read_then_cache_appears)

    status, payload = _call_outfit("casual")

    assert status == 200, payload
    assert payload["freeDaily"]["requested"] == "casual"
    assert payload["freeDaily"]["used"] == "casual"
    assert payload["descrizione"].startswith("Outfit casual per estate:")
    # Duplicate consumed no extra quota.
    assert fake_db.store["quota"]["u1"][m.today_iso_rome()]["freeDaily"] == 1


def test_no_style_sportivo_daily_plus_lookbook_fits_cap_four(fake_db, monkeypatch):
    """Cap default 4: worst case no-style daily assigned 'sportivo'
    (1 slot) + 3 Lookbook sections all succeed. The no-style call is
    NOT excluded from the aggregate cap."""
    for style in ("sportivo", "streetwear", "casual", "elegante"):
        _seed_style(fake_db, style)
    monkeypatch.setattr(
        m,
        "daily_style_order",
        lambda user_id, date_iso: ["sportivo", "streetwear", "casual", "elegante"],
    )

    status, payload = _call_outfit(None)
    assert status == 200, payload
    assert payload["freeDaily"]["requested"] is None
    assert payload["freeDaily"]["used"] == "sportivo"
    assert payload["descrizione"].startswith("Outfit sportivo per estate:")

    for style in ("streetwear", "casual", "elegante"):
        status, payload = _call_outfit(style)
        assert status == 200, payload
        assert payload["freeDaily"]["requested"] == style
        assert payload["freeDaily"]["used"] == style
        assert payload["descrizione"].startswith(f"Outfit {style} per estate:")

    quota = fake_db.store["quota"]["u1"][m.today_iso_rome()]
    assert quota["freeDaily"] == 4
    assert set(quota["freeDailyByStyleSeason"]) == {
        "sportivo|estate",
        "streetwear|estate",
        "casual|estate",
        "elegante|estate",
    }


def test_parallel_duplicate_generates_after_first_rolls_back(fake_db, monkeypatch):
    _seed_style(fake_db, "casual")
    # First (parallel) request reserved the slot, then fails/rolls back
    # without writing cache while the duplicate is waiting.
    m.reserve_free_daily_or_raise("u1", "casual", "estate")
    monkeypatch.setattr(m, "FREE_DAILY_CACHE_RETRY_ATTEMPTS", 3)
    monkeypatch.setattr(m, "FREE_DAILY_CACHE_RETRY_DELAY_SEC", 0)

    original_read = m.read_cached_daily_outfit
    calls = {"n": 0, "rolled_back": False}

    def read_then_rollback(user_id, stile_l, stagione_l, requested_style=None):
        calls["n"] += 1
        # Calls 1-2: pre-reservation cache checks. Call 3: bounded retry
        # poll, during which the first request rolls back and frees slot.
        if calls["n"] >= 3 and not calls["rolled_back"]:
            calls["rolled_back"] = True
            m.rollback_free_daily_if_any("u1", "casual", "estate")
        return original_read(user_id, stile_l, stagione_l, requested_style=requested_style)

    monkeypatch.setattr(m, "read_cached_daily_outfit", read_then_rollback)

    status, payload = _call_outfit("casual")

    assert status == 200, payload
    assert payload["freeDaily"]["requested"] == "casual"
    assert payload["freeDaily"]["used"] == "casual"
    assert payload["descrizione"].startswith("Outfit casual per estate:")
    assert payload["topImage"] == "https://example.test/casual-topBase.jpg"
    # Exactly one slot consumed in the end (the duplicate's generation).
    quota = fake_db.store["quota"]["u1"][m.today_iso_rome()]
    assert quota["freeDaily"] == 1
    assert quota["freeDailyByStyleSeason"] == {"casual|estate": 1}


def test_parallel_duplicate_409_busy_after_bounded_wait_if_slot_never_frees(
    fake_db, monkeypatch
):
    _seed_style(fake_db, "casual")
    m.reserve_free_daily_or_raise("u1", "casual", "estate")
    monkeypatch.setattr(m, "FREE_DAILY_CACHE_RETRY_ATTEMPTS", 2)
    monkeypatch.setattr(m, "FREE_DAILY_CACHE_RETRY_DELAY_SEC", 0)

    status, payload, headers = _call_outfit_with_headers("casual")

    assert status == 409, payload
    assert payload["error"]["code"] == "BUSY"
    assert payload["error"]["reason"] == "style_season_reserved"
    assert payload["error"]["feature"] == "freeDaily"
    assert headers.get("retry-after") == "2"
    assert fake_db.store["quota"]["u1"][m.today_iso_rome()]["freeDaily"] == 1


def _seed_quota(db, by_style_season, reserved_at=None, total=None):
    day = m.today_iso_rome()
    bucket = {
        "freeDailyByStyleSeason": dict(by_style_season),
        "freeDaily": (
            sum(by_style_season.values()) if total is None else total
        ),
    }
    if reserved_at is not None:
        bucket["freeDailyReservedAt"] = dict(reserved_at)
    db.put("quota", "u1", {day: bucket})
    return day


def test_fresh_reservation_still_blocks_duplicate(fake_db):
    import time as _time

    now = _time.time()
    day = _seed_quota(
        fake_db,
        {"casual|estate": 1},
        reserved_at={"casual|estate": now},
    )

    with pytest.raises(m.HTTPException) as exc:
        m.reserve_free_daily_or_raise("u1", "casual", "estate")
    assert exc.value.status_code == 409
    assert exc.value.detail["code"] == "BUSY"
    assert exc.value.detail["reason"] == "style_season_reserved"
    assert exc.value.headers["Retry-After"] == "2"
    quota = fake_db.store["quota"]["u1"][day]
    assert quota["freeDaily"] == 1
    assert quota["freeDailyReservedAt"]["casual|estate"] == now


def test_stale_reservation_reclaimed_without_double_count(fake_db):
    import time as _time

    old_ts = _time.time() - 3600
    day = _seed_quota(
        fake_db,
        {"casual|estate": 1, "elegante|estate": 1},
        reserved_at={"casual|estate": old_ts, "elegante|estate": _time.time()},
    )

    # No cache exists for casual (endpoint checks cache before reserve):
    # the stale slot is reclaimed, aggregate total does not increase.
    m.reserve_free_daily_or_raise("u1", "casual", "estate")

    quota = fake_db.store["quota"]["u1"][day]
    assert quota["freeDaily"] == 2
    assert quota["freeDailyByStyleSeason"] == {
        "casual|estate": 1,
        "elegante|estate": 1,
    }
    assert quota["freeDailyReservedAt"]["casual|estate"] > old_ts


def test_legacy_reservation_without_timestamp_is_reclaimable(fake_db):
    day = _seed_quota(fake_db, {"casual|estate": 1}, reserved_at=None)

    m.reserve_free_daily_or_raise("u1", "casual", "estate")

    quota = fake_db.store["quota"]["u1"][day]
    assert quota["freeDaily"] == 1
    assert quota["freeDailyByStyleSeason"] == {"casual|estate": 1}
    assert quota["freeDailyReservedAt"]["casual|estate"] > 0


def test_rollback_clears_reservation_timestamp(fake_db):
    m.reserve_free_daily_or_raise("u1", "casual", "estate")
    day = m.today_iso_rome()
    quota = fake_db.store["quota"]["u1"][day]
    assert quota["freeDailyReservedAt"]["casual|estate"] > 0

    m.rollback_free_daily_if_any("u1", "casual", "estate")

    quota = fake_db.store["quota"]["u1"][day]
    assert quota["freeDailyByStyleSeason"] == {"casual|estate": 0}
    assert "casual|estate" not in quota["freeDailyReservedAt"]
    assert quota["freeDaily"] == 0


def test_cap_still_enforced_for_new_slots_but_not_stale_reclaim(fake_db):
    import time as _time

    now = _time.time()
    slots = {
        "streetwear|estate": 1,
        "casual|estate": 1,
        "elegante|estate": 1,
        "sportivo|estate": 1,
    }
    day = _seed_quota(
        fake_db,
        slots,
        reserved_at={k: now for k in slots},
    )

    # New distinct slot at cap: blocked.
    with pytest.raises(m.HTTPException) as exc:
        m.reserve_free_daily_or_raise("u1", "sportivo", "inverno")
    assert exc.value.status_code == 429
    assert exc.value.detail["reason"] == "daily_cap"

    # Stale reclaim of an already-counted slot at cap: allowed, no
    # double count.
    quota = fake_db.store["quota"]["u1"][day]
    quota["freeDailyReservedAt"]["casual|estate"] = now - 3600
    m.reserve_free_daily_or_raise("u1", "casual", "estate")
    quota = fake_db.store["quota"]["u1"][day]
    assert quota["freeDaily"] == 4
    assert quota["freeDailyReservedAt"]["casual|estate"] > now - 3600


def test_polling_reserve_retry_only_every_fourth_iteration(monkeypatch):
    """Sync Firestore calls in the wait loop go via asyncio.to_thread,
    cache is polled each iteration but reserve is retried only every
    FREE_DAILY_RESERVE_RETRY_EVERY iterations (plus the final one)."""
    monkeypatch.setattr(m, "FREE_DAILY_CACHE_RETRY_ATTEMPTS", 8)
    monkeypatch.setattr(m, "FREE_DAILY_CACHE_RETRY_DELAY_SEC", 0)
    monkeypatch.setattr(m, "FREE_DAILY_RESERVE_RETRY_EVERY", 4)

    calls = {"reserve": 0, "read": 0, "to_thread": []}

    def busy_reserve(user_id, stile_l, stagione_l):
        calls["reserve"] += 1
        raise m.HTTPException(
            status_code=409,
            detail={
                "code": "BUSY",
                "reason": "style_season_reserved",
                "feature": "freeDaily",
            },
            headers={"Retry-After": "2"},
        )

    def no_cache(user_id, stile_l, stagione_l, requested_style=None):
        calls["read"] += 1
        return None, None

    async def recording_to_thread(func, *args, **kwargs):
        calls["to_thread"].append(func.__name__)
        return func(*args, **kwargs)

    monkeypatch.setattr(m, "reserve_free_daily_or_raise", busy_reserve)
    monkeypatch.setattr(m, "read_cached_daily_outfit", no_cache)
    monkeypatch.setattr(m.asyncio, "to_thread", recording_to_thread)

    with pytest.raises(m.HTTPException) as exc:
        asyncio.run(
            m._reserve_free_daily_or_wait_cache(
                "u1", "casual", "estate", requested_style="casual"
            )
        )

    assert exc.value.status_code == 409
    assert exc.value.detail["code"] == "BUSY"
    # Cache polled every iteration; reserve only initial + iterations 4, 8.
    assert calls["read"] == 8
    assert calls["reserve"] == 3
    # Every sync Firestore call in the path went through to_thread.
    assert calls["to_thread"].count("no_cache") == 8
    assert calls["to_thread"].count("busy_reserve") == 3


def test_polling_and_stale_defaults():
    # ~10s cache polling at 0.75s intervals (to resize to ~2x measured
    # p95), reserve retry every 4 iterations (~3s), 60s stale threshold,
    # 2s BUSY Retry-After.
    assert m.FREE_DAILY_CACHE_RETRY_ATTEMPTS == 13
    assert m.FREE_DAILY_CACHE_RETRY_DELAY_SEC == 0.75
    total_wait = (
        m.FREE_DAILY_CACHE_RETRY_ATTEMPTS * m.FREE_DAILY_CACHE_RETRY_DELAY_SEC
    )
    assert 9.0 <= total_wait <= 11.0
    assert m.FREE_DAILY_RESERVE_RETRY_EVERY == 4
    assert m.FREE_DAILY_RESERVATION_STALE_SEC == 60
    assert m.FREE_DAILY_BUSY_RETRY_AFTER_SEC == 2


def test_quota_txn_retry_on_contention(monkeypatch):
    # Smoke emulatore 2026-12-09 scenario B: stili diversi in parallelo
    # contendono quota/{userId} e Firestore abortisce il commit.
    calls = {"n": 0}
    monkeypatch.setattr(m.time, "sleep", lambda *_: None)
    monkeypatch.setattr(m, "db", type("DB", (), {"transaction": lambda self: object()})())

    def flaky(txn, ref, day):
        calls["n"] += 1
        if calls["n"] < 3:
            raise Exception("Failed to commit transaction in 5 attempts.")
        return "ok"

    assert m._run_quota_txn_with_retry(flaky, object(), "2026-12-09") == "ok"
    assert calls["n"] == 3


def test_quota_txn_retry_does_not_retry_http(monkeypatch):
    calls = {"n": 0}
    monkeypatch.setattr(m.time, "sleep", lambda *_: None)
    monkeypatch.setattr(m, "db", type("DB", (), {"transaction": lambda self: object()})())

    def busy(txn, ref, day):
        calls["n"] += 1
        raise m.HTTPException(status_code=409, detail={"code": "BUSY"})

    with pytest.raises(m.HTTPException):
        m._run_quota_txn_with_retry(busy, object(), "2026-12-09")
    assert calls["n"] == 1
