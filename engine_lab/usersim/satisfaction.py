"""
Evidence-driven metric engine.

All satisfaction / trust / engagement / frustration / churn_risk updates are
deterministic functions of observable facts + persona trait weights.
No arbitrary or random emotional walks — metrics are replayable from events.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from engine_lab.normalize import item_id
from engine_lab.usersim.personas import BehavioralProfile, Persona

METRIC_KEYS = ("satisfaction", "trust", "engagement", "frustration", "churnRisk")


def clamp01(x: float) -> float:
    return max(0.0, min(1.0, float(x)))


@dataclass
class MetricState:
    satisfaction: float = 0.55
    trust: float = 0.55
    engagement: float = 0.60
    frustration: float = 0.10
    churn_risk: float = 0.05

    def to_dict(self) -> dict[str, float]:
        return {
            "satisfaction": round(self.satisfaction, 6),
            "trust": round(self.trust, 6),
            "engagement": round(self.engagement, 6),
            "frustration": round(self.frustration, 6),
            "churnRisk": round(self.churn_risk, 6),
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any] | None) -> MetricState:
        d = d or {}
        return cls(
            satisfaction=float(d.get("satisfaction", 0.55)),
            trust=float(d.get("trust", 0.55)),
            engagement=float(d.get("engagement", 0.60)),
            frustration=float(d.get("frustration", 0.10)),
            churn_risk=float(d.get("churnRisk", d.get("churn_risk", 0.05))),
        )

    def apply_deltas(self, deltas: dict[str, float]) -> MetricState:
        mapping = {
            "satisfaction": "satisfaction",
            "trust": "trust",
            "engagement": "engagement",
            "frustration": "frustration",
            "churnRisk": "churn_risk",
        }
        out = MetricState(
            satisfaction=self.satisfaction,
            trust=self.trust,
            engagement=self.engagement,
            frustration=self.frustration,
            churn_risk=self.churn_risk,
        )
        for k, attr in mapping.items():
            if k in deltas:
                setattr(out, attr, clamp01(getattr(out, attr) + float(deltas[k])))
        return out


@dataclass
class EvidenceBundle:
    """Observable facts for one generation / decision point."""

    engine_ok: bool
    engine_error: str | None = None
    engine_score: float | None = None
    outfit_signature: str | None = None
    item_ids: list[str] = field(default_factory=list)
    shoe_id: str | None = None
    repeat_outfit_count_14d: int = 0
    shoe_wear_share_14d: float = 0.0
    session_regen_count: int = 0
    style_match: float = 0.5
    comfort_match: float = 0.5
    wardrobe_size: int = 0
    wardrobe_coverage: float = 0.0  # distinct items worn / wardrobe size
    days_since_last_open: int = 0
    reject_streak: int = 0
    accept_streak: int = 0
    unique_outfits_14d: int = 0
    active_days_14d: int = 0
    ignored_item_count: int = 0
    ignored_item_share: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "engineOk": self.engine_ok,
            "engineError": self.engine_error,
            "engineScore": self.engine_score,
            "outfitSignature": self.outfit_signature,
            "itemIds": list(self.item_ids),
            "shoeId": self.shoe_id,
            "repeatOutfitCount14d": self.repeat_outfit_count_14d,
            "shoeWearShare14d": round(self.shoe_wear_share_14d, 4),
            "sessionRegenCount": self.session_regen_count,
            "styleMatch": round(self.style_match, 4),
            "comfortMatch": round(self.comfort_match, 4),
            "wardrobeSize": self.wardrobe_size,
            "wardrobeCoverage": round(self.wardrobe_coverage, 4),
            "daysSinceLastOpen": self.days_since_last_open,
            "rejectStreak": self.reject_streak,
            "acceptStreak": self.accept_streak,
            "uniqueOutfits14d": self.unique_outfits_14d,
            "activeDays14d": self.active_days_14d,
            "ignoredItemCount": self.ignored_item_count,
            "ignoredItemShare": round(self.ignored_item_share, 4),
        }


def outfit_signature_from_ids(item_ids: dict[str, str | None] | list[str] | None) -> str:
    if item_ids is None:
        return ""
    if isinstance(item_ids, dict):
        parts = [f"{k}:{v}" for k, v in sorted(item_ids.items()) if v]
        return "|".join(parts)
    return "|".join(sorted(str(x) for x in item_ids if x))


def extract_item_ids_from_outfit(outfit: dict[str, Any] | None) -> dict[str, str | None]:
    from engine_lab.normalize import outfit_item_ids

    return outfit_item_ids(outfit)


def score_style_comfort_match(
    outfit: dict[str, Any] | None,
    persona: Persona,
) -> tuple[float, float]:
    """Observable: fraction of pieces matching preferred stile / comfort heuristic."""
    if not outfit:
        return 0.0, 0.0
    pieces = []
    for k in ("top", "bottom", "layer", "shoes", "pezzoUnico", "piece", "base"):
        it = outfit.get(k) if isinstance(outfit, dict) else None
        if isinstance(it, dict):
            pieces.append(it)
    if not pieces:
        return 0.0, 0.0
    stile = persona.preferred_stile
    style_hits = sum(1 for p in pieces if (p.get("stile") or "") == stile)
    style_match = style_hits / len(pieces)

    # Comfort heuristic: casual/sportivo stile + sneaker-like shoe names/colors
    comfort_hits = 0
    for p in pieces:
        cat = p.get("categoria")
        st = p.get("stile") or ""
        if st in ("casual", "sportivo"):
            comfort_hits += 1
        if cat == "scarpe" and "sneaker" in str(p.get("nome") or "").lower():
            comfort_hits += 1
    comfort_match = clamp01(comfort_hits / max(1, len(pieces)))
    return style_match, comfort_match


def normalize_engine_score(score: float | None) -> float:
    """Map typical outfit_score range (~0–20) into [0,1] for formulas."""
    if score is None:
        return 0.0
    return clamp01(float(score) / 15.0)


@dataclass
class MetricUpdate:
    deltas: dict[str, float]
    metrics_after: dict[str, float]
    evidence: dict[str, Any]
    formula: str
    session_quality: float  # [0,1] instantaneous quality from evidence


def evaluate_generation(
    metrics: MetricState,
    traits: BehavioralProfile,
    evidence: EvidenceBundle,
) -> MetricUpdate:
    """
    Deterministic delta from observable evidence.

    session_quality aggregates novelty, score, style/comfort fit, failure penalty.
    Trait weights scale how strongly each observable moves each metric.
    """
    ev = evidence.to_dict()
    inputs: dict[str, Any] = {}

    if not evidence.engine_ok:
        session_quality = 0.05
        inputs["engineFailure"] = evidence.engine_error or "unknown"
    else:
        score_n = normalize_engine_score(evidence.engine_score)
        # Novelty: fewer repeats → higher
        novelty = clamp01(1.0 - (evidence.repeat_outfit_count_14d / 3.0) * (1.0 - traits.repetition_tolerance))
        shoe_pen = clamp01(evidence.shoe_wear_share_14d * (1.0 - traits.repetition_tolerance))
        # Fit blend by comfort_vs_style
        cvs = traits.comfort_vs_style
        fit = evidence.style_match * cvs + evidence.comfort_match * (1.0 - cvs)
        regen_pen = clamp01(evidence.session_regen_count * 0.12 * (1.0 - traits.patience))
        session_quality = clamp01(
            0.35 * score_n + 0.30 * novelty + 0.25 * fit + 0.10 * (1.0 - shoe_pen) - regen_pen
        )
        inputs.update(
            {
                "scoreNorm": round(score_n, 4),
                "novelty": round(novelty, 4),
                "fit": round(fit, 4),
                "shoePenalty": round(shoe_pen, 4),
                "regenPenalty": round(regen_pen, 4),
            }
        )

    # Deltas — all proportional to (session_quality - 0.5) or explicit penalties
    q = session_quality
    fs = traits.frustration_sensitivity
    sat_delta = (q - 0.5) * 0.22
    trust_delta = (q - 0.5) * 0.12
    if evidence.session_regen_count >= 2:
        trust_delta -= 0.04 * evidence.session_regen_count * (1.0 - traits.patience)
    frust_delta = (0.5 - q) * 0.18 * fs
    if not evidence.engine_ok:
        frust_delta += 0.12 * fs
    if evidence.repeat_outfit_count_14d >= 2:
        frust_delta += 0.06 * (1.0 - traits.repetition_tolerance) * fs
    if evidence.shoe_wear_share_14d >= 0.4:
        frust_delta += 0.05 * (1.0 - traits.repetition_tolerance) * fs
    if evidence.ignored_item_share >= 0.5 and evidence.wardrobe_size >= 12:
        frust_delta += 0.04 * traits.fashion_interest * fs

    eng_delta = (q - 0.45) * 0.08 * traits.fashion_interest
    # Engagement also tracks open cadence evidence (handled in day_skip / accept)

    # Provisional apply to compute churn risk from updated frustration + streaks
    provisional = metrics.apply_deltas(
        {
            "satisfaction": sat_delta,
            "trust": trust_delta,
            "engagement": eng_delta,
            "frustration": frust_delta,
        }
    )
    churn_target = _churn_risk_from_state(
        provisional,
        reject_streak=evidence.reject_streak,
        days_since_last_open=evidence.days_since_last_open,
        session_regen_count=evidence.session_regen_count,
        unique_outfits_14d=evidence.unique_outfits_14d,
        active_days_14d=evidence.active_days_14d,
        traits=traits,
    )
    churn_delta = churn_target - metrics.churn_risk

    deltas = {
        "satisfaction": round(sat_delta, 6),
        "trust": round(trust_delta, 6),
        "engagement": round(eng_delta, 6),
        "frustration": round(frust_delta, 6),
        "churnRisk": round(churn_delta, 6),
    }
    after = metrics.apply_deltas(deltas)
    formula = (
        "session_quality = clamp(0.35*scoreNorm + 0.30*novelty + 0.25*fit "
        "+ 0.10*(1-shoePenalty) - regenPenalty); "
        "deltas proportional to (q-0.5) and trait-weighted evidence penalties; "
        "churnRisk = f(frustration, rejectStreak, daysSinceLastOpen, regen, variety)"
    )
    evidence_out = {
        **ev,
        "sessionQuality": round(session_quality, 4),
        "traitWeights": traits.to_dict(),
        "formula": formula,
        "inputs": inputs,
    }
    return MetricUpdate(
        deltas=deltas,
        metrics_after=after.to_dict(),
        evidence=evidence_out,
        formula=formula,
        session_quality=session_quality,
    )


def evaluate_accept(metrics: MetricState, traits: BehavioralProfile, evidence: EvidenceBundle) -> MetricUpdate:
    """Accept / save boosts — still tied to observables (accept itself + quality)."""
    q = clamp01(
        0.55
        + 0.2 * normalize_engine_score(evidence.engine_score)
        + 0.15 * (1.0 if evidence.repeat_outfit_count_14d == 0 else 0.0)
    )
    sat = 0.06 + 0.04 * q
    trust = 0.05 + 0.03 * q
    frust = -0.08 * (0.5 + 0.5 * (1.0 - traits.frustration_sensitivity))
    eng = 0.03 * traits.fashion_interest
    provisional = metrics.apply_deltas(
        {"satisfaction": sat, "trust": trust, "engagement": eng, "frustration": frust}
    )
    churn_target = _churn_risk_from_state(
        provisional,
        reject_streak=0,
        days_since_last_open=0,
        session_regen_count=evidence.session_regen_count,
        unique_outfits_14d=evidence.unique_outfits_14d,
        active_days_14d=evidence.active_days_14d,
        traits=traits,
    )
    deltas = {
        "satisfaction": round(sat, 6),
        "trust": round(trust, 6),
        "engagement": round(eng, 6),
        "frustration": round(frust, 6),
        "churnRisk": round(churn_target - metrics.churn_risk, 6),
    }
    after = metrics.apply_deltas(deltas)
    formula = "accept: +sat/trust from engineScore+novelty; -frustration; churnRisk recomputed"
    return MetricUpdate(
        deltas=deltas,
        metrics_after=after.to_dict(),
        evidence={**evidence.to_dict(), "sessionQuality": round(q, 4), "formula": formula, "reason": "accept"},
        formula=formula,
        session_quality=q,
    )


def evaluate_reject(metrics: MetricState, traits: BehavioralProfile, evidence: EvidenceBundle) -> MetricUpdate:
    sat = -0.07 * (0.5 + 0.5 * traits.frustration_sensitivity)
    trust = -0.04
    frust = 0.10 * traits.frustration_sensitivity
    if evidence.session_regen_count >= 2:
        frust += 0.05 * (1.0 - traits.patience)
    eng = -0.04
    provisional = metrics.apply_deltas(
        {"satisfaction": sat, "trust": trust, "engagement": eng, "frustration": frust}
    )
    churn_target = _churn_risk_from_state(
        provisional,
        reject_streak=evidence.reject_streak + 1,
        days_since_last_open=evidence.days_since_last_open,
        session_regen_count=evidence.session_regen_count,
        unique_outfits_14d=evidence.unique_outfits_14d,
        active_days_14d=evidence.active_days_14d,
        traits=traits,
    )
    deltas = {
        "satisfaction": round(sat, 6),
        "trust": round(trust, 6),
        "engagement": round(eng, 6),
        "frustration": round(frust, 6),
        "churnRisk": round(churn_target - metrics.churn_risk, 6),
    }
    after = metrics.apply_deltas(deltas)
    formula = "reject: -sat/trust/+frustration from reject (+regen fatigue); churnRisk recomputed"
    return MetricUpdate(
        deltas=deltas,
        metrics_after=after.to_dict(),
        evidence={
            **evidence.to_dict(),
            "formula": formula,
            "reason": "reject",
            "rejectStreakAfter": evidence.reject_streak + 1,
        },
        formula=formula,
        session_quality=clamp01(0.35 - 0.1 * evidence.session_regen_count),
    )


def evaluate_save(metrics: MetricState, traits: BehavioralProfile, evidence: EvidenceBundle) -> MetricUpdate:
    sat = 0.04 * traits.fashion_interest
    trust = 0.03
    eng = 0.04 * traits.fashion_interest
    deltas = {
        "satisfaction": round(sat, 6),
        "trust": round(trust, 6),
        "engagement": round(eng, 6),
        "frustration": 0.0,
        "churnRisk": round(-0.02 * traits.fashion_interest, 6),
    }
    after = metrics.apply_deltas(deltas)
    formula = "save: +sat/trust/engagement ∝ fashion_interest; slight -churnRisk"
    return MetricUpdate(
        deltas=deltas,
        metrics_after=after.to_dict(),
        evidence={**evidence.to_dict(), "formula": formula, "reason": "save"},
        formula=formula,
        session_quality=0.7,
    )


def evaluate_day_skip(
    metrics: MetricState,
    traits: BehavioralProfile,
    *,
    days_since_last_open: int,
    active_days_14d: int,
) -> MetricUpdate:
    """Inactivity is observable — engagement decays with days_since_last_open."""
    gap = max(0, days_since_last_open)
    eng = -0.015 * min(gap, 10) * (1.0 - 0.3 * traits.engagement_base)
    sat = -0.005 * min(gap, 10)
    frust = 0.0
    provisional = metrics.apply_deltas({"satisfaction": sat, "engagement": eng, "frustration": frust})
    churn_target = _churn_risk_from_state(
        provisional,
        reject_streak=0,
        days_since_last_open=gap,
        session_regen_count=0,
        unique_outfits_14d=0,
        active_days_14d=active_days_14d,
        traits=traits,
    )
    deltas = {
        "satisfaction": round(sat, 6),
        "trust": 0.0,
        "engagement": round(eng, 6),
        "frustration": 0.0,
        "churnRisk": round(churn_target - metrics.churn_risk, 6),
    }
    after = metrics.apply_deltas(deltas)
    formula = "day_skip: engagement/satisfaction decay ∝ daysSinceLastOpen; churnRisk recomputed"
    evidence = {
        "daysSinceLastOpen": gap,
        "activeDays14d": active_days_14d,
        "formula": formula,
        "traitWeights": {"engagement_base": traits.engagement_base},
    }
    return MetricUpdate(
        deltas=deltas,
        metrics_after=after.to_dict(),
        evidence=evidence,
        formula=formula,
        session_quality=0.5,
    )


def _churn_risk_from_state(
    metrics: MetricState,
    *,
    reject_streak: int,
    days_since_last_open: int,
    session_regen_count: int,
    unique_outfits_14d: int,
    active_days_14d: int,
    traits: BehavioralProfile,
) -> float:
    """Deterministic churn risk from current metrics + streak/gap/variety evidence."""
    variety = 1.0
    if active_days_14d >= 3:
        variety = clamp01(unique_outfits_14d / max(1, active_days_14d))
    risk = (
        0.45 * metrics.frustration
        + 0.20 * (1.0 - metrics.satisfaction)
        + 0.15 * (1.0 - metrics.engagement)
        + 0.10 * clamp01(reject_streak / 4.0)
        + 0.05 * clamp01(days_since_last_open / 14.0)
        + 0.05 * clamp01(session_regen_count / 5.0) * (1.0 - traits.patience)
        + 0.10 * (1.0 - variety) * (1.0 - traits.repetition_tolerance)
    )
    risk *= 0.7 + 0.6 * traits.frustration_sensitivity
    return clamp01(risk)


def infer_churn_reason(evidence_history: list[dict[str, Any]], metrics: MetricState) -> tuple[str, dict[str, Any]]:
    """
    Pick primary abandonment cause from accumulated observable evidence.
    Returns (reason, supporting_evidence).
    """
    # Aggregate last metrics_update / generation evidences
    repeats = 0
    shoe_shares: list[float] = []
    regens = 0
    failures = 0
    ignored_shares: list[float] = []
    uniques = 0
    actives = 0
    for ev in evidence_history:
        e = ev.get("evidence") or {}
        repeats = max(repeats, int(e.get("repeatOutfitCount14d") or 0))
        if e.get("shoeWearShare14d") is not None:
            shoe_shares.append(float(e["shoeWearShare14d"]))
        regens = max(regens, int(e.get("sessionRegenCount") or 0))
        if e.get("engineOk") is False:
            failures += 1
        if e.get("ignoredItemShare") is not None:
            ignored_shares.append(float(e["ignoredItemShare"]))
        uniques = max(uniques, int(e.get("uniqueOutfits14d") or 0))
        actives = max(actives, int(e.get("activeDays14d") or 0))

    max_shoe = max(shoe_shares) if shoe_shares else 0.0
    max_ignored = max(ignored_shares) if ignored_shares else 0.0
    variety = (uniques / actives) if actives else 1.0

    candidates: list[tuple[float, str, dict[str, Any]]] = [
        (float(repeats), "repetitive_outfits", {"repeatOutfitCount14d": repeats}),
        (max_shoe * 5, "overused_shoes", {"shoeWearShare14d": max_shoe}),
        (float(regens) * (1.2 if metrics.satisfaction < 0.4 else 0.8), "excessive_regenerations", {"sessionRegenCount": regens}),
        ((1.0 - variety) * 4 if actives >= 5 else 0.0, "low_variety", {"uniqueOutfits14d": uniques, "activeDays14d": actives}),
        (float(failures) * 2, "engine_failures", {"failureEvents": failures}),
        (max_ignored * 4, "ignored_wardrobe_frustration", {"ignoredItemShare": max_ignored}),
        ((1.0 - metrics.engagement) * 3, "low_engagement", {"engagement": metrics.engagement}),
        (
            (regens * 0.5 + (1.0 - metrics.satisfaction) * 2) if regens >= 3 and metrics.satisfaction < 0.45 else 0.0,
            "perfectionism_unmet",
            {"sessionRegenCount": regens, "satisfaction": metrics.satisfaction},
        ),
    ]
    candidates.sort(key=lambda x: x[0], reverse=True)
    best = candidates[0]
    if best[0] <= 0:
        return "low_engagement", {"engagement": metrics.engagement, "note": "fallback"}
    return best[1], best[2]


def replay_metrics(events: list[dict[str, Any]], *, initial: MetricState | None = None) -> MetricState:
    """Reconstruct final metrics by applying event deltas in order (auditability)."""
    state = initial or MetricState()
    for ev in events:
        deltas = ev.get("deltas")
        if not deltas:
            # Prefer authoritative metricsAfter when present
            if ev.get("metricsAfter"):
                state = MetricState.from_dict(ev["metricsAfter"])
            continue
        state = state.apply_deltas(deltas)
        # If metricsAfter present, prefer it (guards float drift)
        if ev.get("metricsAfter"):
            state = MetricState.from_dict(ev["metricsAfter"])
    return state


def decision_from_session_quality(
    session_quality: float,
    traits: BehavioralProfile,
    *,
    session_regen_count: int,
    rnd_roll: float,
) -> str:
    """
    Map quality + traits → action. rnd_roll must be seeded RNG in [0,1] for
    stochastic choice among evidence-threshold bands (not for inventing emotion).
    Returns: accept | regenerate | reject | leave
    """
    # Patience caps regenerations
    max_regen = int(1 + traits.patience * 3 + traits.regen_propensity * 2)
    if session_quality >= 0.62:
        return "accept"
    if session_quality >= 0.42:
        # Mid band: regen if propensity and patience allow
        if session_regen_count < max_regen and rnd_roll < traits.regen_propensity:
            return "regenerate"
        if rnd_roll < 0.35 + 0.4 * session_quality:
            return "accept"
        return "reject"
    # Low quality
    if session_regen_count < max_regen and rnd_roll < (traits.regen_propensity * 0.9 + 0.1):
        return "regenerate"
    if traits.patience < 0.35 and session_regen_count >= 1:
        return "leave"
    return "reject"
