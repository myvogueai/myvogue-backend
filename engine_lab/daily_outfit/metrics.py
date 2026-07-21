"""Aggregate metrics + findings for Daily Outfit ritual simulations."""

from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any


def build_aggregate(day_summaries: list[dict[str, Any]], *, cohort: dict[str, Any]) -> dict[str, Any]:
    terminals = Counter(s["terminalState"] for s in day_summaries)
    by_arch: dict[str, Counter] = defaultdict(Counter)
    ux_counter: Counter = Counter()
    tech_counter: Counter = Counter()
    retention_counter: Counter = Counter()

    for s in day_summaries:
        by_arch[s["archetype"]][s["terminalState"]] += 1
        for u in s.get("uxSignals") or []:
            ux_counter[u] += 1
        for t in s.get("technicalIssues") or []:
            tech_counter[t] += 1
        for r in s.get("retentionFlags") or []:
            retention_counter[r] += 1

    n = max(1, len(day_summaries))
    worn = terminals.get("closed_worn", 0) + terminals.get("closed_saved", 0)
    skipped = terminals.get("closed_skipped", 0)
    abandoned = terminals.get("day_abandoned", 0)
    blocked = terminals.get("wardrobe_blocked", 0)

    kpi = {
        "daysSimulated": len(day_summaries),
        "users": cohort.get("users"),
        "horizonDays": cohort.get("days"),
        "wornOrSavedRate": round(worn / n, 4),
        "skipRate": round(skipped / n, 4),
        "abandonRate": round(abandoned / n, 4),
        "blockedRate": round(blocked / n, 4),
        "feedbackCloseRate": round((worn + skipped) / n, 4),
        "readyUnseenLeakShare": round(retention_counter.get("leak_ready_unseen", 0) / n, 4),
        "noFeedbackLeakShare": round(retention_counter.get("leak_no_feedback", 0) / n, 4),
    }

    findings = _derive_findings(kpi, ux_counter, tech_counter, retention_counter, terminals, by_arch, n)
    return {
        "schemaVersion": "daily_outfit.aggregate.v1",
        "kpi": kpi,
        "terminalStates": dict(terminals),
        "byArchetype": {k: dict(v) for k, v in by_arch.items()},
        "uxSignalIncidence": dict(ux_counter.most_common(40)),
        "technicalIssueIncidence": dict(tech_counter.most_common(40)),
        "retentionFlags": dict(retention_counter),
        "findings": findings,
    }


def _derive_findings(
    kpi: dict[str, Any],
    ux: Counter,
    tech: Counter,
    retention: Counter,
    terminals: Counter,
    by_arch: dict[str, Counter],
    n: int,
) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []

    def add(
        *,
        severity: str,
        category: str,
        title: str,
        evidence: dict[str, Any],
        recommendation: str,
    ) -> None:
        findings.append(
            {
                "severity": severity,
                "category": category,
                "title": title,
                "evidence": evidence,
                "recommendation": recommendation,
            }
        )

    if kpi["abandonRate"] >= 0.35:
        add(
            severity="high",
            category="retention",
            title="High day-abandon rate on the daily ritual",
            evidence={"abandonRate": kpi["abandonRate"], "terminals": dict(terminals)},
            recommendation=(
                "Reduce evening friction; ensure morning surface works with notif off; "
                "prompt soft feedback after surface."
            ),
        )

    if kpi["readyUnseenLeakShare"] >= 0.15:
        add(
            severity="high",
            category="retention",
            title="Looks become Ready but users never open (retention leak)",
            evidence={"readyUnseenLeakShare": kpi["readyUnseenLeakShare"]},
            recommendation=(
                "Improve morning reachability (in-app banner when notif off); "
                "do not count Ready as engagement."
            ),
        )

    if kpi["blockedRate"] >= 0.08:
        add(
            severity="high",
            category="ux",
            title="Wardrobe gate blocks the ritual for a material share of days",
            evidence={
                "blockedRate": kpi["blockedRate"],
                "incompleteArch": dict(by_arch.get("incomplete_wardrobe") or {}),
            },
            recommendation=(
                "Gate Daily Outfit promise until closet is completable; "
                "CTA to add shoes/bottom instead of empty Lookbook error."
            ),
        )

    if kpi["wornOrSavedRate"] < 0.25 and kpi["feedbackCloseRate"] < 0.40:
        add(
            severity="medium",
            category="retention",
            title="Low wear/save closure — ritual rarely completes",
            evidence={
                "wornOrSavedRate": kpi["wornOrSavedRate"],
                "feedbackCloseRate": kpi["feedbackCloseRate"],
            },
            recommendation="Make Indosso/Non oggi one-tap after surface; avoid burying feedback under votes only.",
        )

    if ux.get("intent_locked_friction", 0) + ux.get("change_occasion_after_surface_blocked", 0) > n * 0.05:
        add(
            severity="medium",
            category="ux",
            title="Plan changes after morning surface create friction",
            evidence={
                "intent_locked_friction": ux.get("intent_locked_friction", 0),
                "change_occasion_after_surface_blocked": ux.get(
                    "change_occasion_after_surface_blocked", 0
                ),
            },
            recommendation="Offer explicit 'Altro look' instead of silent occasion rewrite post-surface.",
        )

    if ux.get("passive_ignore_ok", 0) > n * 0.2 and kpi["wornOrSavedRate"] >= 0.2:
        add(
            severity="info",
            category="ux",
            title="Passive evening ignore still yields viable mornings",
            evidence={"passive_ignore_ok": ux.get("passive_ignore_ok", 0)},
            recommendation="Keep V1 evening optional; do not require occasion selection.",
        )

    if ux.get("organic_open_notif_off", 0) > 0 and by_arch.get("notif_off"):
        notif_terms = by_arch["notif_off"]
        notif_n = sum(notif_terms.values()) or 1
        notif_abandon = notif_terms.get("day_abandoned", 0) / notif_n
        if notif_abandon >= 0.4:
            add(
                severity="high",
                category="retention",
                title="Notif-off cohort abandons more often",
                evidence={"notifOffAbandonShare": round(notif_abandon, 4), "terminals": dict(notif_terms)},
                recommendation="Ship in-app 'Oggi è pronto' banner independent of push permission.",
            )

    if tech:
        add(
            severity="medium",
            category="technical",
            title="Technical transition/engine issues observed in ritual sim",
            evidence={"topIssues": dict(Counter(tech).most_common(10))},
            recommendation="Inspect failed transitions and engine_fail days before optimizing scoring.",
        )

    if kpi["skipRate"] >= 0.25:
        add(
            severity="medium",
            category="ux",
            title="High conscious skip rate",
            evidence={"skipRate": kpi["skipRate"]},
            recommendation=(
                "Skipping is healthier than silent abandon; investigate if skips cluster on "
                "repetition or wrong occasion defaults."
            ),
        )

    # Severity sort
    order = {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4}
    findings.sort(key=lambda f: (order.get(f["severity"], 9), f["title"]))
    return findings
