"""Optional file sink when ENGINE_LAB=1 on API requests."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from engine_lab.exporters import append_ndjson, write_run_json
from engine_lab.schema import RunRecord


def lab_enabled() -> bool:
    return os.environ.get("ENGINE_LAB", "").strip() in ("1", "true", "TRUE", "yes", "YES")


def lab_out_dir() -> Path:
    return Path(os.environ.get("ENGINE_LAB_OUT", "lab_out/api"))


def emit_run_record(record: RunRecord | dict[str, Any]) -> None:
    if not lab_enabled():
        return
    out = lab_out_dir()
    try:
        append_ndjson(record, out / "runs.ndjson")
        data = record.to_dict() if isinstance(record, RunRecord) else record
        rid = data.get("runId") or "unknown"
        write_run_json(record, out / "runs" / f"{rid}.json", pretty=True)
    except Exception as ex:
        print(f"[ENGINE_LAB] emit skipped: {ex}")
