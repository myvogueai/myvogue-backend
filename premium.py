"""
Read-path unico per lo stato Premium utente.

Unica funzione autorizzata a decidere se un utente è Premium:
  is_effectively_premium(uid)  — richiede un getter Firestore (vedi main.py)

La logica pura vive in is_effectively_premium_from_user_doc per i test unitari.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Callable

logger = logging.getLogger(__name__)


def parse_premium_until(value: Any) -> datetime | None:
    """
    Normalizza premiumUntil in datetime UTC timezone-aware.

    Supporta:
    - datetime (naive → assume UTC; aware → convert to UTC)
    - Firestore Timestamp / DatetimeWithNanoseconds (.timestamp())
    - oggetti con .seconds / .nanoseconds
    - stringhe ISO-8601 (incl. Z)

    Ritorna None se assente o non interpretabile.
    """
    if value is None:
        return None

    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)

    if isinstance(value, str):
        s = value.strip()
        if not s:
            return None
        try:
            t = s.replace("Z", "+00:00")
            dt = datetime.fromisoformat(t)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone.utc)
        except (TypeError, ValueError):
            return None

    tn = getattr(value, "timestamp", None)
    if callable(tn):
        try:
            return datetime.fromtimestamp(float(tn()), tz=timezone.utc)
        except (TypeError, ValueError, OSError, OverflowError):
            pass

    sec = getattr(value, "seconds", None)
    if isinstance(sec, int):
        ns = getattr(value, "nanoseconds", 0) or 0
        try:
            return datetime.fromtimestamp(sec + int(ns) / 1e9, tz=timezone.utc)
        except (TypeError, ValueError, OSError, OverflowError):
            return None

    return None


def is_effectively_premium_from_user_doc(
    data: dict | None,
    *,
    uid: str = "",
    now: datetime | None = None,
) -> bool:
    """
    Decide Premium da un dict utente (senza I/O).

    Regole:
    - isPremium falso/assente → Free
    - isPremium true + premiumUntil futuro → Premium
    - isPremium true + premiumUntil passato o == now → Free
      (scadenza inclusiva: premiumUntil <= now → non Premium)
    - isPremium true + premiumUntil assente/null → Premium legacy
      (log LEGACY_PREMIUM_NO_EXPIRY; nessun write)
    - isPremium true + premiumUntil non valido → Free
      (log INVALID_PREMIUM_UNTIL)
    """
    if not data:
        return False

    if not bool(data.get("isPremium")):
        return False

    now_utc = now if now is not None else datetime.now(timezone.utc)
    if now_utc.tzinfo is None:
        now_utc = now_utc.replace(tzinfo=timezone.utc)
    else:
        now_utc = now_utc.astimezone(timezone.utc)

    if "premiumUntil" not in data or data.get("premiumUntil") is None:
        logger.warning(
            "LEGACY_PREMIUM_NO_EXPIRY uid=%s timestamp_utc=%s",
            uid or "unknown",
            now_utc.isoformat(),
        )
        return True

    raw = data.get("premiumUntil")
    until = parse_premium_until(raw)
    if until is None:
        logger.warning(
            "INVALID_PREMIUM_UNTIL uid=%s timestamp_utc=%s raw_type=%s",
            uid or "unknown",
            now_utc.isoformat(),
            type(raw).__name__,
        )
        return False

    # Scadenza inclusiva: uguale a now → Free
    return until > now_utc


def is_effectively_premium(
    uid: str,
    *,
    fetch_user_doc: Callable[[str], dict | None],
    now: datetime | None = None,
) -> bool:
    """
    Unica API di lettura Premium.

    fetch_user_doc(uid) deve restituire il dict del documento users/{uid},
    oppure None se mancante / errore (fail-closed → False).
    """
    if not uid:
        return False
    try:
        data = fetch_user_doc(uid)
    except Exception:
        return False
    if data is None:
        return False
    return is_effectively_premium_from_user_doc(data, uid=uid, now=now)
