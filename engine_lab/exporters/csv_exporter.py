"""CSV exporters for lab run summaries and candidates."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any, Iterable

from engine_lab.schema import RunRecord


_SUMMARY_FIELDS = [
    "runId",
    "engine",
    "createdAt",
    "fixtureId",
    "userId",
    "score",
    "branch",
    "rank",
    "poolSize",
    "filteredSize",
    "stile",
    "stagione",
    "baseId",
    "baseCategoria",
    "ok",
    "error",
    "timingTotalMs",
    "timingEnumMs",
    "timingSelMs",
    "stylingReason",
    "itemIds",
]


def _record_dict(record: RunRecord | dict[str, Any]) -> dict[str, Any]:
    return record.to_dict() if isinstance(record, RunRecord) else record


def flatten_summary(record: RunRecord | dict[str, Any]) -> dict[str, Any]:
    d = _record_dict(record)
    selected = d.get("selected") or {}
    selection = selected.get("selection") or {}
    inv = d.get("inventory") or {}
    req = d.get("request") or {}
    meta = d.get("meta") or {}
    timings = d.get("timingsMs") or {}
    outfit = selected.get("outfit") or {}
    ids = []
    for slot in ("pezzoUnico", "top", "bottom", "layer", "shoes"):
        it = outfit.get(slot) or {}
        if isinstance(it, dict) and it.get("id"):
            ids.append(f"{slot}:{it['id']}")
    return {
        "runId": d.get("runId"),
        "engine": d.get("engine"),
        "createdAt": d.get("createdAt"),
        "fixtureId": inv.get("fixtureId"),
        "userId": inv.get("userId"),
        "score": selected.get("score"),
        "branch": selection.get("branch") or meta.get("branch"),
        "rank": selection.get("rank"),
        "poolSize": selection.get("poolSize"),
        "filteredSize": selection.get("filteredSize"),
        "stile": req.get("stile") or meta.get("stile"),
        "stagione": req.get("stagione"),
        "baseId": req.get("baseId") or meta.get("baseId"),
        "baseCategoria": meta.get("baseCategoria"),
        "ok": meta.get("ok"),
        "error": meta.get("error"),
        "timingTotalMs": timings.get("total"),
        "timingEnumMs": timings.get("enumeration"),
        "timingSelMs": timings.get("selection"),
        "stylingReason": selected.get("stylingReason"),
        "itemIds": "|".join(ids),
    }


def write_summary_csv(records: Iterable[RunRecord | dict[str, Any]], path: str | Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = [flatten_summary(r) for r in records]
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=_SUMMARY_FIELDS, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
    return path


def append_summary_csv(record: RunRecord | dict[str, Any], path: str | Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    row = flatten_summary(record)
    write_header = not path.exists() or path.stat().st_size == 0
    with path.open("a", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=_SUMMARY_FIELDS, extrasaction="ignore")
        if write_header:
            writer.writeheader()
        writer.writerow(row)
    return path


def write_candidates_csv(records: Iterable[RunRecord | dict[str, Any]], path: str | Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = ["runId", "engine", "rank", "score", "itemIds"]
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for record in records:
            d = _record_dict(record)
            for cand in d.get("candidates") or []:
                ids = cand.get("itemIds") or {}
                writer.writerow({
                    "runId": d.get("runId"),
                    "engine": d.get("engine"),
                    "rank": cand.get("rank"),
                    "score": cand.get("score"),
                    "itemIds": "|".join(f"{k}:{v}" for k, v in ids.items() if v),
                })
    return path
