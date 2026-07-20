"""Extract comparable KPIs from a usersim output directory."""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


def _load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _load_ndjson(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def extract_kpis(out_dir: str | Path) -> dict[str, Any]:
    """Compute A/B metrics from sim artifacts (aggregate + events + runs)."""
    out = Path(out_dir)
    agg = _load_json(out / "aggregate_report.json")
    events = _load_ndjson(out / "events.ndjson")
    runs = _load_ndjson(out / "runs.ndjson")

    user_reports = agg.get("userReports") or []
    n_users = int(agg.get("userCount") or len(user_reports) or 1)

    # Issue incidence
    issue_inc = dict(agg.get("uxIssueIncidence") or {})
    repetitive_users = issue_inc.get("repetitive_outfits", 0) / n_users
    overused_shoe_users = issue_inc.get("overused_shoes", 0) / n_users
    low_variety_users = issue_inc.get("low_variety", 0) / n_users

    # Continuous shares from accept evidence / wear
    top_sig_shares: list[float] = []
    top_shoe_shares: list[float] = []
    variety_ratios: list[float] = []
    for ur in user_reports:
        for iss in ur.get("uxIssues") or []:
            if iss.get("id") == "repetitive_outfits":
                top_sig_shares.append(float((iss.get("evidence") or {}).get("share") or 0))
            if iss.get("id") == "overused_shoes":
                top_shoe_shares.append(float((iss.get("evidence") or {}).get("share") or 0))
            if iss.get("id") == "low_variety":
                variety_ratios.append(float((iss.get("evidence") or {}).get("ratio") or 0))

    # Shoe share for ALL users with accepts (not only those over threshold)
    wear_shoes: dict[str, Counter] = defaultdict(Counter)
    wear_sigs: dict[str, Counter] = defaultdict(Counter)
    active_days: dict[str, set] = defaultdict(set)
    for e in events:
        if e.get("type") in ("outfit_accept", "quickpair_accept"):
            uid = e["userId"]
            ev = e.get("evidence") or {}
            if ev.get("shoeId"):
                wear_shoes[uid][ev["shoeId"]] += 1
            if ev.get("outfitSignature"):
                wear_sigs[uid][ev["outfitSignature"]] += 1
        if e.get("type") == "day_start":
            active_days[e["userId"]].add(int(e["day"]))

    all_shoe_shares = []
    all_sig_shares = []
    all_variety = []
    for uid, c in wear_shoes.items():
        tot = sum(c.values())
        if tot:
            all_shoe_shares.append(c.most_common(1)[0][1] / tot)
    for uid, c in wear_sigs.items():
        tot = sum(c.values())
        if tot:
            all_sig_shares.append(c.most_common(1)[0][1] / tot)
            act = len(active_days.get(uid) or [])
            if act >= 1:
                all_variety.append(len(c) / act)

    fails = sum(1 for r in runs if not (r.get("meta") or {}).get("ok", True))
    fail_rate = fails / max(1, len(runs))
    fail_errs = Counter(
        (r.get("meta") or {}).get("error")
        for r in runs
        if not (r.get("meta") or {}).get("ok", True)
    )

    def _mean(xs: list[float]) -> float | None:
        return round(sum(xs) / len(xs), 4) if xs else None

    def _percentile(xs: list[float], p: float) -> float | None:
        if not xs:
            return None
        s = sorted(xs)
        idx = int(round((len(s) - 1) * p))
        idx = max(0, min(len(s) - 1, idx))
        return round(s[idx], 4)

    # Selected outfit scores (ok runs only) — quality of engine proposals
    selected_scores: list[float] = []
    for r in runs:
        if not (r.get("meta") or {}).get("ok", True):
            continue
        sc = (r.get("selected") or {}).get("score")
        if sc is not None:
            selected_scores.append(float(sc))

    # Scores at accept time (user-facing proposals that stuck)
    accepted_scores: list[float] = []
    for e in events:
        if e.get("type") in ("outfit_accept", "quickpair_accept"):
            sc = (e.get("evidence") or {}).get("engineScore")
            if sc is not None:
                accepted_scores.append(float(sc))

    score_dist = {
        "n": len(selected_scores),
        "mean": _mean(selected_scores),
        "p10": _percentile(selected_scores, 0.10),
        "p50": _percentile(selected_scores, 0.50),
        "p90": _percentile(selected_scores, 0.90),
    }
    accepted_dist = {
        "n": len(accepted_scores),
        "mean": _mean(accepted_scores),
        "p10": _percentile(accepted_scores, 0.10),
        "p50": _percentile(accepted_scores, 0.50),
        "p90": _percentile(accepted_scores, 0.90),
    }

    kpi = agg.get("kpi") or {}
    return {
        "users": n_users,
        "days": agg.get("days"),
        "seed": agg.get("seed"),
        "runs": len(runs),
        "failRate": round(fail_rate, 4),
        "failCount": fails,
        "failErrors": dict(fail_errs),
        "churnRate": kpi.get("churnRate"),
        "retentionD7": kpi.get("retentionD7"),
        "retentionD30": kpi.get("retentionD30"),
        "meanSatisfaction": kpi.get("meanSatisfaction"),
        "repetitiveUsers": round(repetitive_users, 4),
        "overusedShoeUsers": round(overused_shoe_users, 4),
        "lowVarietyUsers": round(low_variety_users, 4),
        "meanTopSignatureShare": _mean(all_sig_shares),
        "meanTopShoeShare": _mean(all_shoe_shares),
        "meanVarietyRatio": _mean(all_variety),
        "issueRepetitiveShareAmongFlagged": _mean(top_sig_shares),
        "issueShoeShareAmongFlagged": _mean(top_shoe_shares),
        "issueVarietyAmongFlagged": _mean(variety_ratios),
        "churnByReason": dict(agg.get("churnByReason") or {}),
        "uxIssueIncidence": issue_inc,
        "selectedScore": score_dist,
        "acceptedScore": accepted_dist,
        # Flat keys for comparison table
        "scoreMean": score_dist["mean"],
        "scoreP10": score_dist["p10"],
        "scoreP50": score_dist["p50"],
        "scoreP90": score_dist["p90"],
        "acceptedScoreMean": accepted_dist["mean"],
        "acceptedScoreP50": accepted_dist["p50"],
    }


def delta(baseline: dict[str, Any], other: dict[str, Any], key: str) -> float | None:
    b, o = baseline.get(key), other.get(key)
    if b is None or o is None:
        return None
    return round(float(o) - float(b), 4)
