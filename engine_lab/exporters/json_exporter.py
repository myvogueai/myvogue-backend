"""JSON / NDJSON exporters for lab run records."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterable

from engine_lab.schema import RunRecord


def write_run_json(record: RunRecord | dict[str, Any], path: str | Path, *, pretty: bool = True) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = record.to_dict() if isinstance(record, RunRecord) else record
    with path.open("w", encoding="utf-8") as f:
        if pretty:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.write("\n")
        else:
            json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
            f.write("\n")
    return path


def append_ndjson(record: RunRecord | dict[str, Any], path: str | Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = record.to_dict() if isinstance(record, RunRecord) else record
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(data, ensure_ascii=False, separators=(",", ":")))
        f.write("\n")
    return path


def write_ndjson_batch(records: Iterable[RunRecord | dict[str, Any]], path: str | Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for record in records:
            data = record.to_dict() if isinstance(record, RunRecord) else record
            f.write(json.dumps(data, ensure_ascii=False, separators=(",", ":")))
            f.write("\n")
    return path
