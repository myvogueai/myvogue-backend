"""Unit test per il read-path Premium (premium.py) — senza Firebase."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from premium import (
    is_effectively_premium,
    is_effectively_premium_from_user_doc,
    parse_premium_until,
)

NOW = datetime(2026, 7, 21, 12, 0, 0, tzinfo=timezone.utc)
FUTURE = NOW + timedelta(days=30)
PAST = NOW - timedelta(days=1)


class _FakeTimestamp:
    """Simula un Firestore Timestamp con .timestamp()."""

    def __init__(self, dt: datetime):
        self._dt = dt.astimezone(timezone.utc)

    def timestamp(self) -> float:
        return self._dt.timestamp()


class _FakeProtoTimestamp:
    """Simula un oggetto con seconds/nanoseconds."""

    def __init__(self, dt: datetime):
        ts = dt.astimezone(timezone.utc).timestamp()
        self.seconds = int(ts)
        self.nanoseconds = int((ts - self.seconds) * 1e9)


def test_premium_true_until_future():
    assert is_effectively_premium_from_user_doc(
        {"isPremium": True, "premiumUntil": FUTURE},
        uid="u1",
        now=NOW,
    )


def test_premium_true_until_past_is_free():
    assert not is_effectively_premium_from_user_doc(
        {"isPremium": True, "premiumUntil": PAST},
        uid="u1",
        now=NOW,
    )


def test_premium_false_until_future_is_free():
    assert not is_effectively_premium_from_user_doc(
        {"isPremium": False, "premiumUntil": FUTURE},
        uid="u1",
        now=NOW,
    )


def test_legacy_missing_premium_until(caplog):
    with caplog.at_level(logging.WARNING):
        ok = is_effectively_premium_from_user_doc(
            {"isPremium": True},
            uid="legacy_uid",
            now=NOW,
        )
    assert ok is True
    assert any("LEGACY_PREMIUM_NO_EXPIRY" in r.message for r in caplog.records)
    assert any("legacy_uid" in r.message for r in caplog.records)
    assert any(NOW.isoformat() in r.message for r in caplog.records)


def test_legacy_null_premium_until(caplog):
    with caplog.at_level(logging.WARNING):
        ok = is_effectively_premium_from_user_doc(
            {"isPremium": True, "premiumUntil": None},
            uid="legacy_null",
            now=NOW,
        )
    assert ok is True
    assert any("LEGACY_PREMIUM_NO_EXPIRY" in r.message for r in caplog.records)


def test_missing_document_fail_closed():
    assert is_effectively_premium("u1", fetch_user_doc=lambda _uid: None) is False


def test_fetch_raises_fail_closed():
    def boom(_uid: str):
        raise RuntimeError("firestore down")

    assert is_effectively_premium("u1", fetch_user_doc=boom) is False


def test_empty_uid_fail_closed():
    assert is_effectively_premium("", fetch_user_doc=lambda _uid: {"isPremium": True}) is False


def test_premium_until_firestore_timestamp():
    assert is_effectively_premium_from_user_doc(
        {"isPremium": True, "premiumUntil": _FakeTimestamp(FUTURE)},
        uid="u1",
        now=NOW,
    )
    assert not is_effectively_premium_from_user_doc(
        {"isPremium": True, "premiumUntil": _FakeTimestamp(PAST)},
        uid="u1",
        now=NOW,
    )


def test_premium_until_seconds_nanoseconds():
    assert is_effectively_premium_from_user_doc(
        {"isPremium": True, "premiumUntil": _FakeProtoTimestamp(FUTURE)},
        uid="u1",
        now=NOW,
    )


def test_premium_until_datetime_aware():
    aware = datetime(2026, 8, 1, 0, 0, 0, tzinfo=timezone.utc)
    assert is_effectively_premium_from_user_doc(
        {"isPremium": True, "premiumUntil": aware},
        uid="u1",
        now=NOW,
    )


def test_premium_until_datetime_naive_assumed_utc():
    naive_future = datetime(2026, 8, 1, 12, 0, 0)  # no tzinfo
    parsed = parse_premium_until(naive_future)
    assert parsed == datetime(2026, 8, 1, 12, 0, 0, tzinfo=timezone.utc)
    assert is_effectively_premium_from_user_doc(
        {"isPremium": True, "premiumUntil": naive_future},
        uid="u1",
        now=NOW,
    )


def test_premium_until_iso_string():
    assert is_effectively_premium_from_user_doc(
        {"isPremium": True, "premiumUntil": "2026-08-15T00:00:00Z"},
        uid="u1",
        now=NOW,
    )
    assert not is_effectively_premium_from_user_doc(
        {"isPremium": True, "premiumUntil": "2020-01-01T00:00:00+00:00"},
        uid="u1",
        now=NOW,
    )


def test_premium_until_invalid_format_is_free(caplog):
    with caplog.at_level(logging.WARNING):
        ok = is_effectively_premium_from_user_doc(
            {"isPremium": True, "premiumUntil": "not-a-date"},
            uid="bad_until",
            now=NOW,
        )
    assert ok is False
    assert any("INVALID_PREMIUM_UNTIL" in r.message for r in caplog.records)


def test_premium_until_equal_now_is_free():
    """Scadenza inclusiva: premiumUntil == now → Free (documentato)."""
    assert not is_effectively_premium_from_user_doc(
        {"isPremium": True, "premiumUntil": NOW},
        uid="u1",
        now=NOW,
    )


def test_is_effectively_premium_wires_fetch():
    doc = {"isPremium": True, "premiumUntil": FUTURE}

    def fetch(uid: str):
        assert uid == "user_abc"
        return doc

    assert is_effectively_premium("user_abc", fetch_user_doc=fetch, now=NOW) is True


def test_parse_premium_until_none_and_empty():
    assert parse_premium_until(None) is None
    assert parse_premium_until("") is None
    assert parse_premium_until("   ") is None
    assert parse_premium_until(SimpleNamespace()) is None
