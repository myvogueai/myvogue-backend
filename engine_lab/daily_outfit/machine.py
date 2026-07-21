"""
Daily Outfit V1 — pure state machine (no I/O).

Shared by the product API (when DAILY_OUTFIT_V1 is on) and Engine Lab simulations.
Do not optimize until the lab report shows sufficient evidence.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

SCHEMA_VERSION = "daily_outfit.fsm.v1"

# --- States (V1) ---
IDLE = "idle"
AWAITING_EVENING_INTENT = "awaiting_evening_intent"
INTENT_CAPTURED = "intent_captured"
INTENT_IGNORED = "intent_ignored"
QUEUED = "queued"
GENERATING = "generating"
READY = "ready"
GENERATION_FAILED = "generation_failed"
WARDROBE_BLOCKED = "wardrobe_blocked"
MORNING_SURFACED = "morning_surfaced"
PENDING_FEEDBACK = "pending_feedback"
CLOSED_WORN = "closed_worn"
CLOSED_SKIPPED = "closed_skipped"
CLOSED_SAVED = "closed_saved"
DAY_ABANDONED = "day_abandoned"

ALL_STATES = frozenset(
    {
        IDLE,
        AWAITING_EVENING_INTENT,
        INTENT_CAPTURED,
        INTENT_IGNORED,
        QUEUED,
        GENERATING,
        READY,
        GENERATION_FAILED,
        WARDROBE_BLOCKED,
        MORNING_SURFACED,
        PENDING_FEEDBACK,
        CLOSED_WORN,
        CLOSED_SKIPPED,
        CLOSED_SAVED,
        DAY_ABANDONED,
    }
)

CLOSED_STATES = frozenset({CLOSED_WORN, CLOSED_SKIPPED, CLOSED_SAVED, DAY_ABANDONED})
PRE_GEN_STATES = frozenset(
    {IDLE, AWAITING_EVENING_INTENT, INTENT_CAPTURED, INTENT_IGNORED, QUEUED}
)

DEFAULT_OCCASION = "casual"
OCCASIONS = frozenset(
    {"everyday", "work", "evening", "elegant", "casual", "rainy", "cold", "warm"}
)

# --- Events ---
EVENING_WINDOW_OPEN = "evening_window_open"
SELECT_OCCASION = "select_occasion"
CHANGE_OCCASION = "change_occasion"
DISMISS_INTENT = "dismiss_intent"
EVENING_TIMEOUT = "evening_timeout"
SCHEDULE_GEN = "schedule_gen"
START_GEN = "start_gen"
GEN_OK = "gen_ok"
GEN_FAIL = "gen_fail"
GEN_BLOCKED = "gen_blocked"
RETRY_GEN = "retry_gen"
OPEN_APP_EVENING = "open_app_evening"
OPEN_APP_MORNING = "open_app_morning"
OPEN_FROM_PUSH = "open_from_push"
OPEN_APP = "open_app"
FEEDBACK_WORN = "feedback_worn"
FEEDBACK_SKIPPED = "feedback_skipped"
FEEDBACK_SAVED = "feedback_saved"
DAY_END = "day_end"
DAY_ROLLOVER = "day_rollover"


@dataclass
class RitualState:
    """In-memory ritual for one (userId, date)."""

    user_id: str
    date: str  # YYYY-MM-DD
    state: str = IDLE
    occasion: str | None = None
    suggestion_id: str | None = None
    notif_enabled: bool = True
    intent_locked: bool = False
    seen: bool = False
    feedback: str | None = None  # worn | skipped | saved
    last_event: str | None = None
    last_error: str | None = None
    history: list[dict[str, Any]] = field(default_factory=list)
    meta: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["schemaVersion"] = SCHEMA_VERSION
        return d

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> RitualState:
        return cls(
            user_id=str(data.get("user_id") or data.get("userId") or ""),
            date=str(data.get("date") or ""),
            state=str(data.get("state") or IDLE),
            occasion=data.get("occasion"),
            suggestion_id=data.get("suggestion_id") or data.get("suggestionId"),
            notif_enabled=bool(data.get("notif_enabled", data.get("notifEnabled", True))),
            intent_locked=bool(data.get("intent_locked", data.get("intentLocked", False))),
            seen=bool(data.get("seen", False)),
            feedback=data.get("feedback"),
            last_event=data.get("last_event") or data.get("lastEvent"),
            last_error=data.get("last_error") or data.get("lastError"),
            history=list(data.get("history") or []),
            meta=dict(data.get("meta") or {}),
        )


@dataclass(frozen=True)
class TransitionResult:
    ok: bool
    state: RitualState
    event: str
    from_state: str
    to_state: str
    error: str | None = None
    notes: list[str] = field(default_factory=list)
    ux_signals: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "event": self.event,
            "fromState": self.from_state,
            "toState": self.to_state,
            "error": self.error,
            "notes": list(self.notes),
            "uxSignals": list(self.ux_signals),
            "ritual": self.state.to_dict(),
        }


def _norm_occasion(raw: str | None) -> str | None:
    if raw is None:
        return None
    o = str(raw).strip().lower()
    if not o:
        return None
    if o not in OCCASIONS:
        return None
    return o


def effective_occasion(ritual: RitualState) -> str:
    return ritual.occasion or DEFAULT_OCCASION


def _append_history(ritual: RitualState, event: str, from_s: str, to_s: str, **extra: Any) -> None:
    ritual.history.append(
        {
            "event": event,
            "from": from_s,
            "to": to_s,
            **extra,
        }
    )
    # Cap history for V1 payloads
    if len(ritual.history) > 40:
        ritual.history = ritual.history[-40:]


def apply_event(
    ritual: RitualState,
    event: str,
    *,
    occasion: str | None = None,
    suggestion_id: str | None = None,
    notif_enabled: bool | None = None,
    error_message: str | None = None,
) -> TransitionResult:
    """
    Apply one event to the ritual. Returns a new-ish mutated ritual (same object)
    plus transition metadata. Invalid transitions leave state unchanged (ok=False)
    unless noted.
    """
    event = (event or "").strip()
    from_state = ritual.state
    notes: list[str] = []
    ux: list[str] = []

    if notif_enabled is not None:
        ritual.notif_enabled = bool(notif_enabled)

    def _ok(to: str, *extra_notes: str, extra_ux: list[str] | None = None) -> TransitionResult:
        ritual.state = to
        ritual.last_event = event
        ritual.last_error = None
        for n in extra_notes:
            notes.append(n)
        if extra_ux:
            ux.extend(extra_ux)
        _append_history(ritual, event, from_state, to)
        return TransitionResult(
            ok=True,
            state=ritual,
            event=event,
            from_state=from_state,
            to_state=to,
            notes=list(notes),
            ux_signals=list(ux),
        )

    def _fail(code: str, *extra_notes: str, extra_ux: list[str] | None = None) -> TransitionResult:
        ritual.last_event = event
        ritual.last_error = code
        for n in extra_notes:
            notes.append(n)
        if extra_ux:
            ux.extend(extra_ux)
        return TransitionResult(
            ok=False,
            state=ritual,
            event=event,
            from_state=from_state,
            to_state=from_state,
            error=code,
            notes=list(notes),
            ux_signals=list(ux),
        )

    # --- Rollover: always allowed → fresh idle for new date (caller sets date) ---
    if event == DAY_ROLLOVER:
        ritual.state = IDLE
        ritual.occasion = None
        ritual.suggestion_id = None
        ritual.intent_locked = False
        ritual.seen = False
        ritual.feedback = None
        ritual.last_error = None
        ritual.meta = {}
        ritual.history = []
        return _ok(IDLE, "new_day")

    # --- Closed days reject most mutations (allow save-after-worn) ---
    if from_state in CLOSED_STATES and event not in {
        DAY_ROLLOVER,
        DAY_END,
        FEEDBACK_SAVED,
    }:
        return _fail(
            "day_closed",
            "Ritual already closed for this date.",
            extra_ux=["closed_day_mutation_attempt"],
        )
    if from_state in CLOSED_STATES and event == FEEDBACK_SAVED and from_state != CLOSED_WORN:
        return _fail(
            "day_closed",
            "Save-after-feedback only allowed after worn.",
            extra_ux=["closed_day_mutation_attempt"],
        )

    # --- Evening window ---
    if event == EVENING_WINDOW_OPEN:
        if from_state == IDLE:
            return _ok(AWAITING_EVENING_INTENT)
        if from_state == AWAITING_EVENING_INTENT:
            return _ok(AWAITING_EVENING_INTENT, "idempotent")
        if from_state in {READY, MORNING_SURFACED, PENDING_FEEDBACK}:
            notes.append("evening_open_while_today_active")
            return _ok(from_state, "no_state_change_today_already_active")
        return _fail("invalid_evening_window", f"Cannot open evening from {from_state}")

    if event == OPEN_APP_EVENING:
        if from_state == IDLE:
            return _ok(
                AWAITING_EVENING_INTENT,
                "opened_app_in_evening",
                extra_ux=["evening_sheet_candidate"],
            )
        if from_state == AWAITING_EVENING_INTENT:
            return _ok(
                AWAITING_EVENING_INTENT,
                "reopen_evening_sheet",
                extra_ux=["evening_sheet_candidate"],
            )
        if from_state in {INTENT_CAPTURED, INTENT_IGNORED, QUEUED, READY}:
            return _ok(from_state, "evening_open_after_intent")
        return _ok(from_state, "evening_open_noop")

    # --- Intent ---
    if event == SELECT_OCCASION:
        occ = _norm_occasion(occasion)
        if occ is None:
            return _fail("invalid_occasion", "Occasion missing or unsupported.", extra_ux=["bad_occasion_input"])
        if from_state in CLOSED_STATES:
            return _fail("day_closed")
        if from_state in {READY, MORNING_SURFACED, PENDING_FEEDBACK} and ritual.intent_locked:
            return _fail(
                "intent_locked",
                "Occasion locked after morning surface; use change_occasion/regen path.",
                extra_ux=["intent_locked_friction"],
            )
        if from_state in {READY, GENERATING} and ritual.seen:
            return _fail("already_seen", extra_ux=["change_after_seen_needs_explicit_regen"])
        ritual.occasion = occ
        if from_state in {READY, GENERATING, GENERATION_FAILED}:
            # Pre-surface change invalidates ready look
            ritual.suggestion_id = None
            ritual.intent_locked = False
            return _ok(QUEUED, "occasion_changed_invalidate_ready", extra_ux=["regen_queued"])
        return _ok(INTENT_CAPTURED)

    if event == CHANGE_OCCASION:
        occ = _norm_occasion(occasion)
        if occ is None:
            return _fail("invalid_occasion", extra_ux=["bad_occasion_input"])
        if from_state in CLOSED_STATES:
            return _fail("day_closed")
        if from_state in {MORNING_SURFACED, PENDING_FEEDBACK} and ritual.intent_locked:
            return _fail(
                "intent_locked",
                extra_ux=["change_occasion_after_surface_blocked"],
            )
        ritual.occasion = occ
        if from_state in {READY, GENERATING, GENERATION_FAILED, QUEUED, MORNING_SURFACED, PENDING_FEEDBACK}:
            if from_state in {MORNING_SURFACED, PENDING_FEEDBACK}:
                return _fail(
                    "intent_locked",
                    "After surface, V1 requires explicit regen policy (not silent change).",
                    extra_ux=["silent_change_blocked_post_surface"],
                )
            ritual.suggestion_id = None
            return _ok(QUEUED, "change_occasion_pre_surface", extra_ux=["regen_queued"])
        return _ok(INTENT_CAPTURED, "change_occasion_pre_gen")

    if event == DISMISS_INTENT:
        if from_state not in {IDLE, AWAITING_EVENING_INTENT, INTENT_CAPTURED}:
            return _fail("cannot_dismiss", f"Dismiss not valid from {from_state}")
        ritual.occasion = ritual.occasion or DEFAULT_OCCASION
        return _ok(INTENT_IGNORED, "explicit_ignore", extra_ux=["ignore_uses_default"])

    if event == EVENING_TIMEOUT:
        if from_state in {IDLE, AWAITING_EVENING_INTENT}:
            ritual.occasion = ritual.occasion or DEFAULT_OCCASION
            return _ok(
                INTENT_IGNORED,
                "passive_timeout_default",
                extra_ux=["passive_ignore_ok"],
            )
        return _ok(from_state, "timeout_noop")

    # --- Generation pipeline ---
    if event == SCHEDULE_GEN:
        if from_state in {INTENT_CAPTURED, INTENT_IGNORED, IDLE, AWAITING_EVENING_INTENT}:
            if from_state in {IDLE, AWAITING_EVENING_INTENT}:
                ritual.occasion = ritual.occasion or DEFAULT_OCCASION
                notes.append("schedule_without_explicit_intent_uses_default")
                ux.append("auto_default_before_gen")
            return _ok(QUEUED)
        if from_state == QUEUED:
            return _ok(QUEUED, "idempotent")
        if from_state == READY:
            return _ok(READY, "already_ready")
        if from_state == WARDROBE_BLOCKED:
            return _fail("wardrobe_blocked", extra_ux=["gen_while_blocked"])
        return _fail("cannot_schedule", f"Cannot schedule from {from_state}")

    if event == START_GEN:
        if from_state in {QUEUED, GENERATION_FAILED, INTENT_CAPTURED, INTENT_IGNORED}:
            if from_state in {INTENT_CAPTURED, INTENT_IGNORED}:
                notes.append("start_gen_skipped_queue")
            return _ok(GENERATING)
        if from_state == GENERATING:
            return _ok(GENERATING, "idempotent")
        return _fail("cannot_start_gen", f"Cannot start gen from {from_state}")

    if event == GEN_OK:
        if from_state not in {GENERATING, QUEUED}:
            return _fail("gen_ok_invalid_state", f"gen_ok from {from_state}")
        if suggestion_id:
            ritual.suggestion_id = suggestion_id
        return _ok(READY, "look_cached")

    if event == GEN_FAIL:
        if from_state not in {GENERATING, QUEUED}:
            return _fail("gen_fail_invalid_state")
        ritual.last_error = error_message or "generation_failed"
        return _ok(GENERATION_FAILED, extra_ux=["morning_spinner_or_retry"])

    if event == GEN_BLOCKED:
        ritual.last_error = error_message or "wardrobe_insufficient"
        return _ok(
            WARDROBE_BLOCKED,
            "incomplete_inventory",
            extra_ux=["wardrobe_gate_before_promise", "do_not_push_look_ready"],
        )

    if event == RETRY_GEN:
        if from_state in {GENERATION_FAILED, WARDROBE_BLOCKED}:
            if from_state == WARDROBE_BLOCKED:
                ux.append("retry_while_blocked_may_fail_again")
            return _ok(QUEUED, "retry")
        return _fail("cannot_retry")

    # --- Morning / open ---
    if event in {OPEN_APP_MORNING, OPEN_FROM_PUSH, OPEN_APP}:
        if from_state == WARDROBE_BLOCKED:
            return _ok(
                WARDROBE_BLOCKED,
                "open_while_blocked",
                extra_ux=["show_complete_closet_cta"],
            )
        if from_state == GENERATION_FAILED:
            return _ok(
                GENERATION_FAILED,
                "open_while_failed",
                extra_ux=["show_retry_not_paywall_only"],
            )
        if from_state == READY:
            ritual.seen = True
            ritual.intent_locked = True
            if event == OPEN_FROM_PUSH and not ritual.notif_enabled:
                ux.append("push_open_with_notif_disabled_inconsistent")
            if event == OPEN_FROM_PUSH:
                ux.append("deep_link_to_today")
            if not ritual.notif_enabled and event != OPEN_FROM_PUSH:
                ux.append("organic_open_notif_off")
            return _ok(MORNING_SURFACED, "first_surface")
        if from_state == MORNING_SURFACED:
            return _ok(PENDING_FEEDBACK, "reopen_pending_feedback", extra_ux=["ask_feedback_softly"])
        if from_state == PENDING_FEEDBACK:
            return _ok(PENDING_FEEDBACK, "idempotent")
        if from_state in PRE_GEN_STATES:
            # Lazy path: open before night job → queue gen
            ritual.occasion = ritual.occasion or DEFAULT_OCCASION
            return _ok(
                QUEUED,
                "lazy_gen_on_open",
                extra_ux=["morning_wait_for_gen", "spinner_acceptable"],
            )
        if from_state == GENERATING:
            return _ok(GENERATING, "open_while_generating", extra_ux=["show_spinner"])
        return _fail("cannot_open", f"Open not valid from {from_state}")

    # Auto-advance surface → pending feedback (client may emit after dwell)
    if event == "mark_pending_feedback":
        if from_state == MORNING_SURFACED:
            return _ok(PENDING_FEEDBACK)
        if from_state == PENDING_FEEDBACK:
            return _ok(PENDING_FEEDBACK, "idempotent")
        return _fail("cannot_mark_pending")

    # --- Feedback ---
    if event == FEEDBACK_WORN:
        if from_state not in {MORNING_SURFACED, PENDING_FEEDBACK, READY}:
            return _fail("feedback_too_early", extra_ux=["feedback_before_surface"])
        if from_state == READY:
            ritual.seen = True
            ritual.intent_locked = True
            notes.append("feedback_from_ready_implies_surface")
        ritual.feedback = "worn"
        return _ok(CLOSED_WORN, extra_ux=["positive_retention_signal"])

    if event == FEEDBACK_SKIPPED:
        if from_state not in {MORNING_SURFACED, PENDING_FEEDBACK, READY}:
            return _fail("feedback_too_early")
        if from_state == READY:
            ritual.seen = True
            ritual.intent_locked = True
        ritual.feedback = "skipped"
        return _ok(
            CLOSED_SKIPPED,
            extra_ux=["skip_is_not_abandon", "do_not_punish_skip"],
        )

    if event == FEEDBACK_SAVED:
        if from_state not in {MORNING_SURFACED, PENDING_FEEDBACK, READY, CLOSED_WORN}:
            return _fail("feedback_too_early")
        if from_state == READY:
            ritual.seen = True
            ritual.intent_locked = True
        ritual.feedback = "saved" if from_state != CLOSED_WORN else "worn_and_saved"
        # Saved can close the day; if already worn, stay worn-ish but record saved
        if from_state == CLOSED_WORN:
            ritual.meta["alsoSaved"] = True
            return _ok(CLOSED_WORN, "saved_after_worn")
        return _ok(CLOSED_SAVED, extra_ux=["save_to_favorites"])

    # --- Day end ---
    if event == DAY_END:
        if from_state in CLOSED_STATES:
            return _ok(from_state, "already_closed")
        if from_state in {MORNING_SURFACED, PENDING_FEEDBACK}:
            return _ok(
                DAY_ABANDONED,
                "seen_without_feedback",
                extra_ux=["abandon_ne_skip", "missing_feedback_prompt"],
            )
        if from_state == READY:
            return _ok(
                DAY_ABANDONED,
                "ready_never_opened",
                extra_ux=[
                    "notif_may_be_off" if not ritual.notif_enabled else "push_ignored_or_busy",
                    "ready_but_unseen_retention_leak",
                ],
            )
        if from_state in PRE_GEN_STATES | {QUEUED, GENERATING, GENERATION_FAILED, WARDROBE_BLOCKED}:
            return _ok(
                DAY_ABANDONED,
                "never_reached_ready",
                extra_ux=["cold_start_or_blocked_or_no_open"],
            )
        return _ok(DAY_ABANDONED, "fallback_abandon")

    return _fail("unknown_event", f"Unknown event: {event}")
