"""Offline analyzers over lab NDJSON/CSV exports (no UI)."""

from __future__ import annotations

import argparse
import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Iterable


def iter_ndjson(path: str | Path) -> Iterable[dict[str, Any]]:
    path = Path(path)
    with path.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            yield json.loads(line)


def summarize_runs(records: Iterable[dict[str, Any]]) -> dict[str, Any]:
    scores: list[float] = []
    by_engine: dict[str, list[float]] = defaultdict(list)
    branches: Counter[str] = Counter()
    errors: Counter[str] = Counter()
    contrib_sums: dict[str, list[float]] = defaultdict(list)
    timings: list[float] = []
    n = 0
    ok_n = 0

    for rec in records:
        n += 1
        engine = str(rec.get("engine") or "?")
        meta = rec.get("meta") or {}
        selected = rec.get("selected") or {}
        if meta.get("ok") is False:
            errors[str(meta.get("error") or "unknown")] += 1
            continue
        ok_n += 1
        score = selected.get("score")
        if isinstance(score, (int, float)):
            scores.append(float(score))
            by_engine[engine].append(float(score))
        sel = selected.get("selection") or {}
        branch = sel.get("branch") or meta.get("branch")
        if branch:
            branches[str(branch)] += 1
        breakdown = selected.get("breakdown") or {}
        for k, v in breakdown.items():
            if k == "total":
                continue
            if isinstance(v, (int, float)):
                contrib_sums[k].append(float(v))
        t = (rec.get("timingsMs") or {}).get("total")
        if isinstance(t, (int, float)):
            timings.append(float(t))

    def _stat(xs: list[float]) -> dict[str, float] | None:
        if not xs:
            return None
        return {
            "n": len(xs),
            "mean": statistics.fmean(xs),
            "min": min(xs),
            "max": max(xs),
            "stdev": statistics.stdev(xs) if len(xs) > 1 else 0.0,
        }

    contrib_means = {
        k: round(statistics.fmean(vs), 6)
        for k, vs in sorted(contrib_sums.items())
        if vs
    }

    # outliers: scores beyond mean ± 2 stdev
    outliers = []
    if len(scores) > 2:
        mu = statistics.fmean(scores)
        sd = statistics.stdev(scores)
        if sd > 0:
            for rec_score in scores:
                if abs(rec_score - mu) >= 2 * sd:
                    outliers.append(rec_score)

    return {
        "runs": n,
        "ok": ok_n,
        "errors": dict(errors),
        "score": _stat(scores),
        "scoreByEngine": {k: _stat(v) for k, v in by_engine.items()},
        "branchFrequency": dict(branches.most_common()),
        "breakdownMeans": contrib_means,
        "timingTotalMs": _stat(timings),
        "outlierScores": outliers[:20],
        "outlierCount": len(outliers),
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Summarize Engine Lab NDJSON runs")
    p.add_argument("ndjson", help="Path to runs.ndjson")
    p.add_argument("--out", default="", help="Optional JSON output path")
    args = p.parse_args(argv)

    summary = summarize_runs(iter_ndjson(args.ndjson))
    text = json.dumps(summary, ensure_ascii=False, indent=2)
    print(text)
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
