"""Multi-day virtual-user simulation loop (evidence-driven)."""

from __future__ import annotations

import json
import os
import random
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from engine_lab.adapters import build_outfit_run_record, build_quickpair_run_record
from engine_lab.context import trace_session
from engine_lab.engines.outfit_core import run_outfit_core
from engine_lab.engines.quickpair_core import run_quickpair_core
from engine_lab.exporters import append_ndjson
from engine_lab.normalize import item_id
from engine_lab.usersim import behavior
from engine_lab.usersim.personas import Persona, generate_personas
from engine_lab.usersim.satisfaction import (
    evaluate_accept,
    evaluate_day_skip,
    evaluate_generation,
    evaluate_reject,
    evaluate_save,
    infer_churn_reason,
    MetricState,
)
from engine_lab.usersim.schema import make_event
from engine_lab.usersim.state import UserState
from engine_lab.usersim.wardrobe import generate_wardrobe, make_new_item


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


def _ensure_offline() -> None:
    os.environ.setdefault("ENGINE_LAB_OFFLINE", "1")


def _outfit_from_core(engine: str, core: Any) -> dict[str, Any] | None:
    if engine == "outfit":
        return core.selected
    if core.selected:
        from engine_lab.engines.quickpair_core import _cand_to_outfit_parts

        return _cand_to_outfit_parts(core.selected)
    return None


def _pick_quickpair_base(items: list[dict], rnd: random.Random) -> dict | None:
    bottoms = [it for it in items if it.get("categoria") == "bottom"]
    tops = [it for it in items if it.get("categoria") == "topBase"]
    pool = bottoms or tops or items
    return rnd.choice(pool) if pool else None


def _emit(state: UserState, events_path: Path, event: dict[str, Any]) -> None:
    state.events.append(event)
    append_ndjson(event, events_path)


def _apply_metric_event(
    state: UserState,
    *,
    event_type: str,
    day: int,
    update,
    run_id: str | None = None,
    extra_evidence: dict[str, Any] | None = None,
) -> dict[str, Any]:
    state.metrics = MetricState.from_dict(update.metrics_after)
    evidence = dict(update.evidence)
    if extra_evidence:
        evidence.update(extra_evidence)
    return make_event(
        event_type=event_type,  # type: ignore[arg-type]
        user_id=state.user_id,
        day=day,
        evidence=evidence,
        metrics_after=update.metrics_after,
        deltas=update.deltas,
        run_id=run_id,
    )


def _run_engine(
    state: UserState,
    *,
    engine: str,
    day: int,
    seed: str,
    regen: int,
    total_days: int,
    rnd: random.Random,
) -> tuple[Any, dict[str, Any], str]:
    """Call outfit/quickpair core; return (core, run_record_dict, run_id)."""
    run_id = str(uuid4())
    items = state.available_items(day)
    stagione = state.season_for_day(day, total_days)
    stile = state.stile_for_day(day)
    recent = state.recent_ids(day)
    dirty = state.dirty_ids(day)
    prefer = list(state.preferred_palette)

    with trace_session(run_id=run_id):
        if engine == "outfit":
            request = {
                "stile": stile,
                "stagione": stagione,
                "lang": "it",
                "seed": seed,
                "maxOutfits": 3,
                "day": day,
                "userId": state.user_id,
            }
            core = run_outfit_core(
                items,
                stile=stile,
                stagione=stagione,
                seed=seed,
                prefer_palette=prefer,
                exclude_ids=dirty,
                recent_ids=recent,
                max_outfits=3,
                lang="it",
                mode="top_k",
            )
            inv = {
                "source": "usersim",
                "userId": state.user_id,
                "itemCount": len(items),
                "stagione": stagione,
                "stileDefault": stile,
            }
            rec = build_outfit_run_record(
                core,
                request=request,
                inventory=inv,
                run_id=run_id,
                meta_extra={"usersim": True, "day": day, "regen": regen, "seed": seed},
            )
        else:
            base = _pick_quickpair_base(items, rnd)
            if not base:
                from engine_lab.engines.quickpair_core import QuickpairCoreResult

                core = QuickpairCoreResult(ok=False, error="NO_BASE_ITEM")
                request = {"stagione": stagione, "seed": seed, "day": day, "userId": state.user_id}
                inv = {"source": "usersim", "userId": state.user_id, "itemCount": len(items)}
                rec = build_quickpair_run_record(core, request=request, inventory=inv, run_id=run_id)
            else:
                others = [it for it in items if item_id(it) != item_id(base)]
                selection = behavior.selection_mode(state.persona)
                occasion = state.occasion_for_day(day)
                request = {
                    "stagione": stagione,
                    "lang": "it",
                    "seed": seed,
                    "selection": selection,
                    "occasion": occasion,
                    "baseId": item_id(base),
                    "day": day,
                    "userId": state.user_id,
                }
                core = run_quickpair_core(
                    others,
                    base,
                    stagione=stagione,
                    seed=seed,
                    occasion=occasion,
                    selection=selection,
                    lang="it",
                )
                inv = {
                    "source": "usersim",
                    "userId": state.user_id,
                    "itemCount": len(items),
                    "baseItemId": item_id(base),
                    "stagione": stagione,
                }
                rec = build_quickpair_run_record(
                    core,
                    request=request,
                    inventory=inv,
                    run_id=run_id,
                    meta_extra={"usersim": True, "day": day, "regen": regen, "seed": seed},
                )
    return core, rec.to_dict(), run_id


def simulate_user_day(
    state: UserState,
    *,
    day: int,
    total_days: int,
    seed_base: int,
    events_path: Path,
    runs_path: Path,
) -> None:
    rnd = random.Random(f"{seed_base}:{state.user_id}:{day}")

    # Laundry returns
    cleaned = state.mark_clean(day)
    if cleaned:
        _emit(
            state,
            events_path,
            make_event(
                event_type="item_clean",
                user_id=state.user_id,
                day=day,
                evidence={"cleanedItemIds": cleaned, "count": len(cleaned)},
                metrics_after=state.metrics.to_dict(),
            ),
        )

    if state.churned:
        return

    # Churn check from accumulated metrics before open
    do_churn, _ = behavior.should_churn(state, day)
    if do_churn:
        reason, support = infer_churn_reason(state.events, state.metrics)
        state.churned = True
        state.churn_day = day
        state.churn_reason = reason
        _emit(
            state,
            events_path,
            make_event(
                event_type="churn",
                user_id=state.user_id,
                day=day,
                evidence={
                    "reason": reason,
                    "supportingEvidence": support,
                    "metrics": state.metrics.to_dict(),
                    "rejectStreak": state.reject_streak,
                    "daysSinceLastOpen": (
                        0 if state.last_open_day is None else day - state.last_open_day
                    ),
                    "formula": "churn if frustration>=threshold OR (churnRisk>=0.85 & sat<0.4) "
                    "OR (gap>=lowEngDays & engagement<0.35) OR (rejectStreak>=5 & frust>0.55)",
                },
                metrics_after=state.metrics.to_dict(),
            ),
        )
        return

    if not behavior.should_open_today(state, day, rnd):
        days_since = 0 if state.last_open_day is None else day - state.last_open_day
        active_14 = len({d for d in state.active_days if d >= day - 14})
        upd = evaluate_day_skip(
            state.metrics,
            state.persona.traits,
            days_since_last_open=days_since + 1,
            active_days_14d=active_14,
        )
        ev = _apply_metric_event(state, event_type="day_skip", day=day, update=upd)
        _emit(state, events_path, ev)
        return

    # Open day
    state.active_days.add(day)
    state.last_open_day = day
    _emit(
        state,
        events_path,
        make_event(
            event_type="day_start",
            user_id=state.user_id,
            day=day,
            evidence={
                "engagement": state.metrics.engagement,
                "churnRisk": state.metrics.churn_risk,
                "wardrobeSize": len(state.items),
                "availableItems": len(state.available_items(day)),
            },
            metrics_after=state.metrics.to_dict(),
        ),
    )

    engine = behavior.choose_engine(state.persona, rnd)
    session_regen = 0
    max_attempts = 6
    left = False

    for attempt in range(max_attempts):
        seed = f"{seed_base}-{state.user_id}-d{day}-a{attempt}"
        core, run_dict, run_id = _run_engine(
            state,
            engine=engine,
            day=day,
            seed=seed,
            regen=session_regen,
            total_days=total_days,
            rnd=rnd,
        )
        append_ndjson(run_dict, runs_path)

        outfit = _outfit_from_core(engine, core)
        gen_type = (
            ("outfit_regenerate" if session_regen else "outfit_generate")
            if engine == "outfit"
            else ("quickpair_regenerate" if session_regen else "quickpair_generate")
        )
        evidence = state.build_evidence(
            day,
            engine_ok=bool(core.ok),
            engine_error=core.error,
            engine_score=core.selected_score,
            outfit=outfit,
            session_regen_count=session_regen,
        )
        upd = evaluate_generation(state.metrics, state.persona.traits, evidence)
        gen_ev = _apply_metric_event(
            state,
            event_type=gen_type,  # type: ignore[arg-type]
            day=day,
            update=upd,
            run_id=run_id,
        )
        _emit(state, events_path, gen_ev)

        decision = behavior.decide_after_generation(
            session_quality=upd.session_quality,
            persona=state.persona,
            session_regen_count=session_regen,
            rnd=rnd,
        )

        if decision == "regenerate":
            session_regen += 1
            continue

        if decision == "accept":
            acc = evaluate_accept(state.metrics, state.persona.traits, evidence)
            acc_type = "outfit_accept" if engine == "outfit" else "quickpair_accept"
            _emit(
                state,
                events_path,
                _apply_metric_event(state, event_type=acc_type, day=day, update=acc, run_id=run_id),
            )
            state.record_wear(day, outfit)
            state.reject_streak = 0
            state.accept_streak += 1
            # Update palette from accepted colors
            if outfit:
                for k in ("top", "bottom", "shoes", "layer", "pezzoUnico"):
                    it = outfit.get(k)
                    if isinstance(it, dict) and it.get("colore"):
                        col = str(it["colore"])
                        if col not in state.preferred_palette:
                            state.preferred_palette = (state.preferred_palette + [col])[-6:]

            if behavior.should_save(state.persona, upd.session_quality, rnd):
                sig = evidence.outfit_signature
                if sig:
                    state.favorites.append(sig)
                sav = evaluate_save(state.metrics, state.persona.traits, evidence)
                sav_type = "outfit_save" if engine == "outfit" else "quickpair_save"
                _emit(
                    state,
                    events_path,
                    _apply_metric_event(
                        state,
                        event_type=sav_type,
                        day=day,
                        update=sav,
                        run_id=run_id,
                        extra_evidence={"savedSignature": sig},
                    ),
                )
            break

        if decision == "leave":
            rej = evaluate_reject(state.metrics, state.persona.traits, evidence)
            leave_type = "outfit_leave" if engine == "outfit" else "quickpair_reject"
            _emit(
                state,
                events_path,
                _apply_metric_event(
                    state,
                    event_type=leave_type,
                    day=day,
                    update=rej,
                    run_id=run_id,
                    extra_evidence={"decision": "leave"},
                ),
            )
            state.reject_streak += 1
            state.accept_streak = 0
            left = True
            break

        # reject
        rej = evaluate_reject(state.metrics, state.persona.traits, evidence)
        rej_type = "outfit_reject" if engine == "outfit" else "quickpair_reject"
        _emit(
            state,
            events_path,
            _apply_metric_event(state, event_type=rej_type, day=day, update=rej, run_id=run_id),
        )
        state.reject_streak += 1
        state.accept_streak = 0
        break

    if left:
        pass

    # Optional wardrobe growth
    if behavior.should_add_item(state, rnd):
        new_it = make_new_item(state.persona, state.items, day=day, seed=seed_base)
        state.items.append(new_it)
        _emit(
            state,
            events_path,
            make_event(
                event_type="item_add",
                user_id=state.user_id,
                day=day,
                evidence={
                    "itemId": item_id(new_it),
                    "categoria": new_it.get("categoria"),
                    "colore": new_it.get("colore"),
                    "wardrobeSizeAfter": len(state.items),
                    "frustration": state.metrics.frustration,
                    "fashionInterest": state.persona.traits.fashion_interest,
                },
                metrics_after=state.metrics.to_dict(),
            ),
        )

    # Dirty mark event after wear
    dirty_now = [iid for iid, until in state.dirty_until.items() if until > day]
    if dirty_now:
        _emit(
            state,
            events_path,
            make_event(
                event_type="item_laundry",
                user_id=state.user_id,
                day=day,
                evidence={"dirtyItemIds": dirty_now, "count": len(dirty_now)},
                metrics_after=state.metrics.to_dict(),
            ),
        )


def run_usersim(
    *,
    users: int = 25,
    days: int = 60,
    seed: int = 42,
    out_dir: str | Path = "lab_out/usersim",
) -> dict[str, Any]:
    """Run full cohort simulation and write reports."""
    _ensure_offline()
    from engine_lab.usersim.report import write_reports

    t0 = time.perf_counter()
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    events_path = out / "events.ndjson"
    runs_path = out / "runs.ndjson"
    if events_path.exists():
        events_path.unlink()
    if runs_path.exists():
        runs_path.unlink()

    personas = generate_personas(users, seed=seed)
    states: list[UserState] = []
    for i, persona in enumerate(personas):
        items = generate_wardrobe(persona, seed=seed * 1000 + i)
        st = UserState(persona=persona, items=items)
        # Initial engagement from trait (documented starting point)
        st.metrics = MetricState(
            satisfaction=0.55,
            trust=0.55,
            engagement=0.40 + 0.45 * persona.traits.engagement_base,
            frustration=0.08,
            churn_risk=0.05 + 0.10 * persona.traits.frustration_sensitivity,
        )
        states.append(st)
        _emit(
            st,
            events_path,
            make_event(
                event_type="sim_start",
                user_id=st.user_id,
                day=0,
                evidence={
                    "archetype": persona.archetype,
                    "traits": persona.traits.to_dict(),
                    "wardrobeSize": len(items),
                    "initialMetricsFormula": {
                        "engagement": "0.40 + 0.45 * engagement_base",
                        "churnRisk": "0.05 + 0.10 * frustration_sensitivity",
                        "satisfaction": "0.55 constant baseline",
                        "trust": "0.55 constant baseline",
                        "frustration": "0.08 constant baseline",
                    },
                },
                metrics_after=st.metrics.to_dict(),
            ),
        )

    cohort = {
        "schemaVersion": "usersim.cohort.v1",
        "createdAt": _utcnow(),
        "seed": seed,
        "users": users,
        "days": days,
        "personas": [p.to_dict() for p in personas],
    }
    (out / "cohort.json").write_text(json.dumps(cohort, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    for day in range(days):
        for st in states:
            simulate_user_day(
                st,
                day=day,
                total_days=days,
                seed_base=seed,
                events_path=events_path,
                runs_path=runs_path,
            )

    for st in states:
        _emit(
            st,
            events_path,
            make_event(
                event_type="sim_end",
                user_id=st.user_id,
                day=days - 1,
                evidence={
                    "churned": st.churned,
                    "churnDay": st.churn_day,
                    "churnReason": st.churn_reason,
                    "activeDays": len(st.active_days),
                    "favorites": len(st.favorites),
                    "wardrobeSize": len(st.items),
                },
                metrics_after=st.metrics.to_dict(),
            ),
        )

    report_summary = write_reports(out, states=states, days=days, seed=seed)
    elapsed = time.perf_counter() - t0
    summary = {
        "ok": True,
        "createdAt": _utcnow(),
        "outDir": str(out.resolve()),
        "users": users,
        "days": days,
        "seed": seed,
        "elapsedSec": round(elapsed, 3),
        "churnedUsers": sum(1 for s in states if s.churned),
        "paths": {
            "cohort": str(out / "cohort.json"),
            "events": str(events_path),
            "runs": str(runs_path),
            "aggregateReportMd": str(out / "aggregate_report.md"),
            "aggregateReportJson": str(out / "aggregate_report.json"),
        },
        **report_summary,
    }
    (out / "sim_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return summary
