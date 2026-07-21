"""Daily Outfit ritual simulation runner (Engine Lab)."""

from __future__ import annotations

import json
import os
import random
import time
from datetime import date, timedelta
from pathlib import Path
from typing import Any
from uuid import uuid4

from engine_lab.adapters import build_outfit_run_record
from engine_lab.context import trace_session
from engine_lab.daily_outfit import machine as fsm
from engine_lab.daily_outfit.personas import RitualPersona, generate_ritual_personas
from engine_lab.daily_outfit.report import write_reports
from engine_lab.engines.outfit_core import run_outfit_core
from engine_lab.exporters import append_ndjson
from engine_lab.normalize import item_id
from engine_lab.usersim.wardrobe import generate_wardrobe


def _ensure_offline() -> None:
    os.environ.setdefault("ENGINE_LAB_OFFLINE", "1")


def _iso_day(start: date, day_index: int) -> str:
    return (start + timedelta(days=day_index)).isoformat()


def _incomplete_wardrobe(stile: str, stagione: str = "primavera") -> list[dict[str, Any]]:
    """Too few items to complete an outfit (no shoes / no bottom)."""
    return [
        {
            "docId": "incomplete_top_1",
            "id": "incomplete_top_1",
            "categoria": "topBase",
            "stile": stile,
            "stagione": stagione,
            "colore": "bianco",
            "nome": "Maglietta sola",
            "isDirty": False,
            "userId": "x",
        },
        {
            "docId": "incomplete_top_2",
            "id": "incomplete_top_2",
            "categoria": "topBase",
            "stile": stile,
            "stagione": stagione,
            "colore": "nero",
            "nome": "Camicia sola",
            "isDirty": False,
            "userId": "x",
        },
    ]


def _persona_to_wardrobe_persona(p: RitualPersona):
    """Adapt ritual persona to usersim wardrobe generator interface."""
    from engine_lab.usersim.personas import BehavioralProfile, Persona

    return Persona(
        user_id=p.user_id,
        archetype=p.archetype,
        traits=BehavioralProfile(
            patience=0.5,
            fashion_interest=0.5,
            regen_propensity=0.3,
            repetition_tolerance=0.5,
            comfort_vs_style=0.4,
            exploration_drive=0.4,
            engagement_base=0.7,
            frustration_sensitivity=0.5,
        ),
        preferred_stile=p.preferred_stile,
        preferred_palette=["bianco", "nero", "blu", "beige"],
        occasions=[p.preferred_occasion],
        wardrobe_size=max(8, p.wardrobe_size),
        churn_frustration_threshold=0.8,
        churn_low_engagement_days=14,
        weekend_bias=1.0,
        notes=p.notes,
        meta=dict(p.meta),
    )


def _try_generate_outfit(
    *,
    user_id: str,
    items: list[dict[str, Any]],
    stile: str,
    stagione: str,
    seed: str,
    day: int,
) -> tuple[bool, str | None, dict[str, Any] | None, str | None]:
    """
    Returns (ok, suggestion_id, run_record_dict, error_code).
    error_code: blocked | fail | None
    """
    run_id = str(uuid4())
    # Minimal inventory gate (mirrors free-path spirit)
    cats = {}
    for it in items:
        if it.get("isDirty"):
            continue
        if (it.get("stile") or "").lower() != stile.lower():
            # allow any style in incomplete wardrobes
            pass
        c = it.get("categoria")
        cats[c] = cats.get(c, 0) + 1
    has_shoes = cats.get("scarpe", 0) >= 1
    has_set = cats.get("pezzoUnico", 0) >= 1 or (
        cats.get("topBase", 0) >= 1 and cats.get("bottom", 0) >= 1
    )
    if not (has_shoes and has_set):
        return False, None, None, "blocked"

    with trace_session(run_id=run_id):
        core = run_outfit_core(
            items,
            stile=stile,
            stagione=stagione,
            seed=seed,
            prefer_palette=None,
            exclude_ids=None,
            recent_ids=None,
            max_outfits=1,
            lang="it",
            mode="best",
        )
        rec = build_outfit_run_record(
            core,
            request={
                "stile": stile,
                "stagione": stagione,
                "lang": "it",
                "seed": seed,
                "day": day,
                "userId": user_id,
                "source": "daily_outfit_lab",
            },
            inventory={"source": "daily_outfit_lab", "userId": user_id, "itemCount": len(items)},
            run_id=run_id,
            meta_extra={"dailyOutfitLab": True, "day": day},
        )
    payload = rec.to_dict()
    if not core.ok or not core.selected:
        return False, None, payload, "fail"
    sid = f"lab_{user_id}_{day}_{run_id[:8]}"
    return True, sid, payload, None


def _emit_event(path: Path, event: dict[str, Any]) -> None:
    append_ndjson(event, path)


def simulate_user_day(
    persona: RitualPersona,
    *,
    day: int,
    date_iso: str,
    items: list[dict[str, Any]],
    rnd: random.Random,
    events_path: Path,
    runs_path: Path,
) -> dict[str, Any]:
    """Simulate one ritual day; return day summary with UX signals."""
    ritual = fsm.RitualState(
        user_id=persona.user_id,
        date=date_iso,
        notif_enabled=persona.notif_enabled,
    )
    ux_all: list[str] = []
    transitions: list[dict[str, Any]] = []
    technical_issues: list[str] = []

    def apply(ev: str, **kwargs: Any) -> fsm.TransitionResult:
        tr = fsm.apply_event(ritual, ev, **kwargs)
        transitions.append(tr.to_dict())
        ux_all.extend(tr.ux_signals)
        _emit_event(
            events_path,
            {
                "schemaVersion": "daily_outfit.event.v1",
                "userId": persona.user_id,
                "archetype": persona.archetype,
                "day": day,
                "date": date_iso,
                "type": "transition",
                "ok": tr.ok,
                "event": ev,
                "fromState": tr.from_state,
                "toState": tr.to_state,
                "error": tr.error,
                "uxSignals": list(tr.ux_signals),
                "state": ritual.state,
                "occasion": ritual.occasion,
            },
        )
        if not tr.ok and tr.error not in {"day_closed", "intent_locked", "unknown_event"}:
            # intent_locked is also a UX finding, still technical-ish
            pass
        if not tr.ok:
            technical_issues.append(f"{ev}:{tr.error}")
        return tr

    # Evening phase
    apply(fsm.EVENING_WINDOW_OPEN, notif_enabled=persona.notif_enabled)

    if rnd.random() < persona.evening_open_p:
        apply(fsm.OPEN_APP_EVENING)
        if rnd.random() < persona.select_occasion_p:
            apply(fsm.SELECT_OCCASION, occasion=persona.preferred_occasion)
        else:
            apply(fsm.DISMISS_INTENT)
    else:
        apply(fsm.EVENING_TIMEOUT)

    # Plan change before gen
    if ritual.state in {fsm.INTENT_CAPTURED, fsm.INTENT_IGNORED} and rnd.random() < persona.change_occasion_p:
        alt = "evening" if persona.preferred_occasion != "evening" else "casual"
        apply(fsm.CHANGE_OCCASION, occasion=alt)

    # Night generation
    apply(fsm.SCHEDULE_GEN)
    apply(fsm.START_GEN)

    stile = persona.preferred_stile
    ok, sid, run_rec, err = _try_generate_outfit(
        user_id=persona.user_id,
        items=items,
        stile=stile,
        stagione="primavera",
        seed=f"{persona.user_id}:{date_iso}",
        day=day,
    )
    if run_rec:
        append_ndjson(run_rec, runs_path)

    if err == "blocked":
        apply(fsm.GEN_BLOCKED, error_message="wardrobe_insufficient")
    elif not ok:
        apply(fsm.GEN_FAIL, error_message="engine_fail")
        technical_issues.append("engine_fail")
    else:
        apply(fsm.GEN_OK, suggestion_id=sid)

    # Second plan change after ready (pre-surface) — plan_changer stress
    if ritual.state == fsm.READY and rnd.random() < (persona.change_occasion_p * 0.5):
        apply(fsm.CHANGE_OCCASION, occasion="work")
        if ritual.state == fsm.QUEUED:
            apply(fsm.START_GEN)
            ok2, sid2, run2, err2 = _try_generate_outfit(
                user_id=persona.user_id,
                items=items,
                stile=stile,
                stagione="primavera",
                seed=f"{persona.user_id}:{date_iso}:regen",
                day=day,
            )
            if run2:
                append_ndjson(run2, runs_path)
            if err2 == "blocked":
                apply(fsm.GEN_BLOCKED)
            elif not ok2:
                apply(fsm.GEN_FAIL)
            else:
                apply(fsm.GEN_OK, suggestion_id=sid2)

    # Morning
    opened = False
    if ritual.state == fsm.READY and persona.notif_enabled and rnd.random() < persona.push_tap_p:
        apply(fsm.OPEN_FROM_PUSH)
        opened = ritual.state in {fsm.MORNING_SURFACED, fsm.PENDING_FEEDBACK}
    elif rnd.random() < persona.morning_open_p:
        apply(fsm.OPEN_APP_MORNING)
        # Lazy gen path may leave QUEUED
        if ritual.state == fsm.QUEUED:
            apply(fsm.START_GEN)
            ok3, sid3, run3, err3 = _try_generate_outfit(
                user_id=persona.user_id,
                items=items,
                stile=stile,
                stagione="primavera",
                seed=f"{persona.user_id}:{date_iso}:lazy",
                day=day,
            )
            if run3:
                append_ndjson(run3, runs_path)
            if err3 == "blocked":
                apply(fsm.GEN_BLOCKED)
            elif not ok3:
                apply(fsm.GEN_FAIL)
            else:
                apply(fsm.GEN_OK, suggestion_id=sid3)
                apply(fsm.OPEN_APP_MORNING)
        opened = ritual.state in {fsm.MORNING_SURFACED, fsm.PENDING_FEEDBACK, fsm.WARDROBE_BLOCKED, fsm.GENERATION_FAILED}

    if opened and ritual.state == fsm.MORNING_SURFACED:
        apply("mark_pending_feedback")

    # Feedback
    retention_flags: list[str] = []
    if ritual.state == fsm.PENDING_FEEDBACK:
        r = rnd.random()
        if r < persona.feedback_worn_p:
            apply(fsm.FEEDBACK_WORN)
            if rnd.random() < persona.feedback_save_p:
                apply(fsm.FEEDBACK_SAVED)
        elif r < persona.feedback_worn_p + persona.feedback_skip_p:
            apply(fsm.FEEDBACK_SKIPPED)
        elif r < persona.feedback_worn_p + persona.feedback_skip_p + persona.feedback_save_p:
            apply(fsm.FEEDBACK_SAVED)
        # else: no feedback → abandon at day end

    # Day end (preserve wardrobe_blocked as terminal — don't collapse into abandon)
    if ritual.state == fsm.WARDROBE_BLOCKED:
        retention_flags.append("blocked_cold_start")
        terminal = ritual.state
    else:
        apply(fsm.DAY_END)
        terminal = ritual.state

    if terminal == fsm.CLOSED_WORN:
        retention_flags.append("worn_success")
    elif terminal == fsm.CLOSED_SAVED:
        retention_flags.append("saved_success")
    elif terminal == fsm.CLOSED_SKIPPED:
        retention_flags.append("skipped_conscious")
    elif terminal == fsm.DAY_ABANDONED:
        retention_flags.append("abandoned")
        if "ready_but_unseen_retention_leak" in ux_all:
            retention_flags.append("leak_ready_unseen")
        if any(
            "seen_without_feedback" in str(t.get("notes") or []) for t in transitions
        ) or "missing_feedback_prompt" in ux_all:
            retention_flags.append("leak_no_feedback")
    elif terminal == fsm.WARDROBE_BLOCKED:
        pass  # already flagged

    summary = {
        "userId": persona.user_id,
        "archetype": persona.archetype,
        "day": day,
        "date": date_iso,
        "terminalState": terminal,
        "occasion": fsm.effective_occasion(ritual),
        "notifEnabled": persona.notif_enabled,
        "suggestionId": ritual.suggestion_id,
        "feedback": ritual.feedback,
        "uxSignals": sorted(set(ux_all)),
        "technicalIssues": technical_issues,
        "retentionFlags": retention_flags,
        "transitionCount": len(transitions),
    }
    _emit_event(
        events_path,
        {
            "schemaVersion": "daily_outfit.event.v1",
            "type": "day_summary",
            **summary,
        },
    )
    return summary


def run_daily_outfit_sim(
    *,
    users: int = 24,
    days: int = 21,
    seed: int = 42,
    out_dir: Path | str = "lab_out/daily_outfit",
) -> dict[str, Any]:
    _ensure_offline()
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    events_path = out / "events.ndjson"
    runs_path = out / "runs.ndjson"
    for p in (events_path, runs_path):
        if p.exists():
            p.unlink()

    rnd = random.Random(seed)
    personas = generate_ritual_personas(users, seed=seed)
    start = date(2026, 3, 1)
    t0 = time.time()

    day_summaries: list[dict[str, Any]] = []
    wardrobes: dict[str, list[dict[str, Any]]] = {}

    for p in personas:
        if not p.wardrobe_complete or p.meta.get("forceIncomplete"):
            wardrobes[p.user_id] = _incomplete_wardrobe(p.preferred_stile)
        else:
            wp = _persona_to_wardrobe_persona(p)
            items = generate_wardrobe(wp, seed=seed + hash(p.user_id) % 10000)
            # ensure userId on items
            for it in items:
                it["userId"] = p.user_id
                if not it.get("docId"):
                    it["docId"] = item_id(it)
            wardrobes[p.user_id] = items

    cohort = {
        "schemaVersion": "daily_outfit.cohort.v1",
        "seed": seed,
        "users": users,
        "days": days,
        "personas": [p.to_dict() for p in personas],
    }
    (out / "cohort.json").write_text(json.dumps(cohort, ensure_ascii=False, indent=2), encoding="utf-8")

    for day in range(days):
        date_iso = _iso_day(start, day)
        for p in personas:
            day_summaries.append(
                simulate_user_day(
                    p,
                    day=day,
                    date_iso=date_iso,
                    items=wardrobes[p.user_id],
                    rnd=rnd,
                    events_path=events_path,
                    runs_path=runs_path,
                )
            )

    reports = write_reports(out_dir=out, cohort=cohort, day_summaries=day_summaries)
    elapsed = time.time() - t0
    summary = {
        "schemaVersion": "daily_outfit.sim_summary.v1",
        "users": users,
        "days": days,
        "seed": seed,
        "elapsedSec": round(elapsed, 3),
        "daySummaries": len(day_summaries),
        "paths": {
            "out": str(out),
            "cohort": str(out / "cohort.json"),
            "events": str(events_path),
            "runs": str(runs_path),
            **reports,
        },
    }
    (out / "sim_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return summary
