"""
Daily Outfit V1 — Firestore persistence for the ritual FSM.

Gated by DAILY_OUTFIT_V1 in main.py. Shared transition rules live in
engine_lab.daily_outfit.machine (also used by the Engine Lab suite).
"""

from __future__ import annotations

from typing import Any

from engine_lab.daily_outfit import machine as fsm


def ritual_doc_id(user_id: str, date_iso: str) -> str:
    return f"{user_id}_{date_iso}"


def ritual_from_firestore(data: dict[str, Any] | None, *, user_id: str, date_iso: str) -> fsm.RitualState:
    if not data:
        return fsm.RitualState(user_id=user_id, date=date_iso)
    # Accept both snake and camel from stored docs
    merged = dict(data)
    merged.setdefault("user_id", data.get("userId") or user_id)
    merged.setdefault("date", data.get("date") or date_iso)
    return fsm.RitualState.from_dict(merged)


def ritual_to_firestore(ritual: fsm.RitualState) -> dict[str, Any]:
    d = ritual.to_dict()
    # Dual keys for client readability
    return {
        "schemaVersion": d.get("schemaVersion"),
        "userId": ritual.user_id,
        "date": ritual.date,
        "state": ritual.state,
        "occasion": ritual.occasion,
        "suggestionId": ritual.suggestion_id,
        "notifEnabled": ritual.notif_enabled,
        "intentLocked": ritual.intent_locked,
        "seen": ritual.seen,
        "feedback": ritual.feedback,
        "lastEvent": ritual.last_event,
        "lastError": ritual.last_error,
        "history": list(ritual.history),
        "meta": dict(ritual.meta),
        # snake mirrors for lab/debug
        "user_id": ritual.user_id,
        "suggestion_id": ritual.suggestion_id,
        "notif_enabled": ritual.notif_enabled,
        "intent_locked": ritual.intent_locked,
        "last_event": ritual.last_event,
        "last_error": ritual.last_error,
    }


def apply_and_serialize(
    ritual: fsm.RitualState,
    event: str,
    *,
    occasion: str | None = None,
    suggestion_id: str | None = None,
    notif_enabled: bool | None = None,
    error_message: str | None = None,
) -> dict[str, Any]:
    tr = fsm.apply_event(
        ritual,
        event,
        occasion=occasion,
        suggestion_id=suggestion_id,
        notif_enabled=notif_enabled,
        error_message=error_message,
    )
    return {
        "ok": tr.ok,
        "event": tr.event,
        "fromState": tr.from_state,
        "toState": tr.to_state,
        "error": tr.error,
        "notes": list(tr.notes),
        "uxSignals": list(tr.ux_signals),
        "ritual": ritual_to_firestore(tr.state),
    }
