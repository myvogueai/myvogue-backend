"""UX / satisfaction / retention metrics reconstructed from event timelines."""

from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any

from engine_lab.usersim.satisfaction import replay_metrics
from engine_lab.usersim.state import UserState


def _events_of(state: UserState, *types: str) -> list[dict[str, Any]]:
    if not types:
        return list(state.events)
    return [e for e in state.events if e.get("type") in types]


def satisfaction_series(state: UserState) -> list[dict[str, Any]]:
    """Day-indexed metrics from metricsAfter on events (fully reconstructible)."""
    by_day: dict[int, dict[str, float]] = {}
    for ev in state.events:
        if ev.get("metricsAfter") is None:
            continue
        day = int(ev.get("day", 0))
        by_day[day] = dict(ev["metricsAfter"])
    return [{"day": d, **by_day[d]} for d in sorted(by_day)]


def compute_ux_issues(state: UserState, *, days: int) -> list[dict[str, Any]]:
    """Detect UX quality issues with evidence pointers into the timeline."""
    issues: list[dict[str, Any]] = []
    wear = state.wear_log
    if not wear and not state.churned:
        # Still check generation-only evidence
        pass

    # Repetitive outfits
    sigs = [w["signature"] for w in wear if w.get("signature")]
    if sigs:
        c = Counter(sigs)
        top_sig, top_n = c.most_common(1)[0]
        share = top_n / len(sigs)
        if top_n >= 3 or share >= 0.25:
            issues.append(
                {
                    "id": "repetitive_outfits",
                    "severity": "high" if share >= 0.35 or top_n >= 5 else "medium",
                    "title": "Outfit ripetitivi",
                    "evidence": {
                        "topSignature": top_sig,
                        "count": top_n,
                        "share": round(share, 4),
                        "totalAccepted": len(sigs),
                    },
                }
            )

    # Overused shoes
    shoes = [w["shoeId"] for w in wear if w.get("shoeId")]
    if shoes:
        sc = Counter(shoes)
        shoe, n = sc.most_common(1)[0]
        share = n / len(shoes)
        if share >= 0.40:
            issues.append(
                {
                    "id": "overused_shoes",
                    "severity": "high" if share >= 0.55 else "medium",
                    "title": "Scarpe sovrautilizzate",
                    "evidence": {"shoeId": shoe, "count": n, "share": round(share, 4)},
                }
            )

    # Ignored items
    wardrobe = len(state.items)
    worn = state.worn_item_ids()
    if wardrobe >= 8 and days >= 20:
        all_ids = _all_ids(state)
        ignored_ids = sorted(all_ids - worn)
        share = len(ignored_ids) / wardrobe
        if share >= 0.45:
            issues.append(
                {
                    "id": "ignored_items",
                    "severity": "medium" if share < 0.65 else "high",
                    "title": "Capi ignorati",
                    "evidence": {
                        "ignoredCount": len(ignored_ids),
                        "wardrobeSize": wardrobe,
                        "share": round(share, 4),
                        "sampleIgnoredIds": ignored_ids[:8],
                    },
                }
            )

    # Low variety
    active = len(state.active_days)
    unique = len(set(sigs))
    if active >= 8:
        ratio = unique / active
        if ratio < 0.45:
            issues.append(
                {
                    "id": "low_variety",
                    "severity": "high" if ratio < 0.3 else "medium",
                    "title": "Bassa varietà",
                    "evidence": {
                        "uniqueOutfits": unique,
                        "activeDays": active,
                        "ratio": round(ratio, 4),
                    },
                }
            )

    # Excessive regenerations
    gens = _events_of(
        state,
        "outfit_generate",
        "outfit_regenerate",
        "quickpair_generate",
        "quickpair_regenerate",
    )
    regens = [e for e in gens if "regenerate" in str(e.get("type"))]
    if gens:
        regen_rate = len(regens) / len(gens)
        if regen_rate >= 0.35 or len(regens) >= max(8, active):
            issues.append(
                {
                    "id": "excessive_regenerations",
                    "severity": "high" if regen_rate >= 0.5 else "medium",
                    "title": "Eccesso di rigenerazioni",
                    "evidence": {
                        "regenEvents": len(regens),
                        "generateEvents": len(gens),
                        "regenShare": round(regen_rate, 4),
                    },
                }
            )

    # Engine failures
    fails = [e for e in gens if (e.get("evidence") or {}).get("engineOk") is False]
    if fails:
        issues.append(
            {
                "id": "engine_failures",
                "severity": "high" if len(fails) >= 3 else "medium",
                "title": "Fallimenti del motore",
                "evidence": {
                    "failureEvents": len(fails),
                    "errors": Counter((e.get("evidence") or {}).get("engineError") for e in fails),
                },
            }
        )

    if state.churned:
        issues.append(
            {
                "id": "churn",
                "severity": "critical",
                "title": "Abbandono simulato",
                "evidence": {
                    "churnDay": state.churn_day,
                    "churnReason": state.churn_reason,
                },
            }
        )

    return issues


def _all_ids(state: UserState) -> set[str]:
    from engine_lab.normalize import item_id

    return {iid for it in state.items if (iid := item_id(it))}


def retention_stats(state: UserState, *, days: int) -> dict[str, Any]:
    active = sorted(state.active_days)
    retained_d7 = (state.churn_day is None or state.churn_day >= 7) and any(d <= 6 for d in active)
    retained_d30 = (state.churn_day is None or state.churn_day >= 30) and any(d <= 29 for d in active)
    # Still active in last 7 days of sim
    last_window = {d for d in active if d >= max(0, days - 7)}
    return {
        "activeDays": len(active),
        "activeDayShare": round(len(active) / max(1, days), 4),
        "retainedD7": bool(retained_d7),
        "retainedD30": bool(retained_d30),
        "activeInFinalWeek": len(last_window) > 0,
        "churned": state.churned,
        "churnDay": state.churn_day,
        "churnReason": state.churn_reason,
        "firstActiveDay": active[0] if active else None,
        "lastActiveDay": active[-1] if active else None,
    }


def satisfaction_stats(state: UserState) -> dict[str, Any]:
    series = satisfaction_series(state)
    if not series:
        m = state.metrics.to_dict()
        return {
            "final": m,
            "meanSatisfaction": m["satisfaction"],
            "minSatisfaction": m["satisfaction"],
            "maxSatisfaction": m["satisfaction"],
            "trendSlope": 0.0,
            "daysBelow04": 0,
            "replayedFinal": replay_metrics(state.events).to_dict(),
            "replayMatch": True,
        }
    sats = [row["satisfaction"] for row in series]
    n = len(sats)
    # Simple least-squares slope vs index
    mean_x = (n - 1) / 2
    mean_y = sum(sats) / n
    num = sum((i - mean_x) * (y - mean_y) for i, y in enumerate(sats))
    den = sum((i - mean_x) ** 2 for i in range(n)) or 1.0
    slope = num / den
    replayed = replay_metrics(state.events)
    final = state.metrics.to_dict()
    match = all(abs(replayed.to_dict()[k] - final[k]) < 1e-5 for k in final)
    return {
        "final": final,
        "meanSatisfaction": round(sum(sats) / n, 4),
        "minSatisfaction": round(min(sats), 4),
        "maxSatisfaction": round(max(sats), 4),
        "trendSlope": round(slope, 6),
        "daysBelow04": sum(1 for s in sats if s < 0.4),
        "series": series,
        "replayedFinal": replayed.to_dict(),
        "replayMatch": match,
    }


def action_counts(state: UserState) -> dict[str, int]:
    c: Counter = Counter(str(e.get("type")) for e in state.events)
    return dict(c)


def build_user_report(state: UserState, *, days: int) -> dict[str, Any]:
    sat = satisfaction_stats(state)
    ret = retention_stats(state, days=days)
    issues = compute_ux_issues(state, days=days)
    # Metric change log: only events with deltas
    metric_changes = [
        {
            "day": e.get("day"),
            "type": e.get("type"),
            "deltas": e.get("deltas"),
            "metricsAfter": e.get("metricsAfter"),
            "evidenceKeys": sorted((e.get("evidence") or {}).keys()),
            "formula": (e.get("evidence") or {}).get("formula"),
            "sessionQuality": (e.get("evidence") or {}).get("sessionQuality"),
            "reason": (e.get("evidence") or {}).get("reason"),
        }
        for e in state.events
        if e.get("deltas") or e.get("type") in ("churn", "sim_start", "sim_end")
    ]
    return {
        "schemaVersion": "usersim.user_report.v1",
        "userId": state.user_id,
        "archetype": state.persona.archetype,
        "traits": state.persona.traits.to_dict(),
        "satisfaction": sat,
        "retention": ret,
        "uxIssues": issues,
        "actionCounts": action_counts(state),
        "wardrobeSizeFinal": len(state.items),
        "favorites": len(state.favorites),
        "metricChanges": metric_changes,
        "abandonment": {
            "churned": state.churned,
            "day": state.churn_day,
            "reason": state.churn_reason,
            "evidence": next(
                (
                    (e.get("evidence") or {})
                    for e in state.events
                    if e.get("type") == "churn"
                ),
                None,
            ),
        },
    }


def build_aggregate_report(states: list[UserState], *, days: int, seed: int) -> dict[str, Any]:
    user_reports = [build_user_report(s, days=days) for s in states]
    churned = [r for r in user_reports if r["retention"]["churned"]]
    reason_counts = Counter(r["retention"]["churnReason"] for r in churned if r["retention"]["churnReason"])
    issue_counts: Counter = Counter()
    for r in user_reports:
        for iss in r["uxIssues"]:
            issue_counts[iss["id"]] += 1

    sats = [r["satisfaction"]["meanSatisfaction"] for r in user_reports]
    sats_sorted = sorted(sats)

    def pct(p: float) -> float:
        if not sats_sorted:
            return 0.0
        idx = min(len(sats_sorted) - 1, int(round((len(sats_sorted) - 1) * p)))
        return sats_sorted[idx]

    # Trait → outcome: mean satisfaction / churn by archetype
    by_arch: dict[str, dict[str, Any]] = {}
    groups: dict[str, list] = defaultdict(list)
    for r in user_reports:
        groups[r["archetype"]].append(r)
    for arch, rows in groups.items():
        by_arch[arch] = {
            "users": len(rows),
            "meanSatisfaction": round(sum(x["satisfaction"]["meanSatisfaction"] for x in rows) / len(rows), 4),
            "churnRate": round(sum(1 for x in rows if x["retention"]["churned"]) / len(rows), 4),
            "meanActiveDays": round(sum(x["retention"]["activeDays"] for x in rows) / len(rows), 2),
            "topIssues": dict(
                Counter(i["id"] for x in rows for i in x["uxIssues"]).most_common(5)
            ),
        }

    replay_ok = all(r["satisfaction"]["replayMatch"] for r in user_reports)

    return {
        "schemaVersion": "usersim.aggregate_report.v1",
        "seed": seed,
        "days": days,
        "userCount": len(states),
        "evidenceDriven": True,
        "replayAllMatch": replay_ok,
        "kpi": {
            "meanSatisfaction": round(sum(sats) / len(sats), 4) if sats else 0.0,
            "satisfactionP50": round(pct(0.5), 4),
            "satisfactionP90": round(pct(0.9), 4),
            "churnRate": round(len(churned) / max(1, len(states)), 4),
            "retentionD7": round(
                sum(1 for r in user_reports if r["retention"]["retainedD7"]) / max(1, len(states)), 4
            ),
            "retentionD30": round(
                sum(1 for r in user_reports if r["retention"]["retainedD30"]) / max(1, len(states)), 4
            ),
            "activeFinalWeekRate": round(
                sum(1 for r in user_reports if r["retention"]["activeInFinalWeek"]) / max(1, len(states)), 4
            ),
        },
        "churnByReason": dict(reason_counts),
        "uxIssueIncidence": dict(issue_counts),
        "byArchetype": by_arch,
        "userReports": user_reports,
    }
