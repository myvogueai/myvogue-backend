"""Load lab.v1 NDJSON into a RunIndex for offline detectors."""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass, field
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


def resolve_ndjson(batch_or_ndjson: str | Path) -> Path:
    """Accept a batch dir (with runs.ndjson) or a direct .ndjson path."""
    p = Path(batch_or_ndjson)
    if p.is_dir():
        candidate = p / "runs.ndjson"
        if not candidate.exists():
            raise FileNotFoundError(f"No runs.ndjson under {p}")
        return candidate
    if not p.exists():
        raise FileNotFoundError(str(p))
    return p


@dataclass
class RunIndex:
    records: list[dict[str, Any]] = field(default_factory=list)
    source_path: str = ""

    @classmethod
    def from_ndjson(cls, path: str | Path) -> "RunIndex":
        ndjson = resolve_ndjson(path)
        records = list(iter_ndjson(ndjson))
        return cls(records=records, source_path=str(ndjson))

    @property
    def n(self) -> int:
        return len(self.records)

    def by_engine(self) -> dict[str, list[dict[str, Any]]]:
        out: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for rec in self.records:
            out[str(rec.get("engine") or "?")].append(rec)
        return dict(out)

    def ok_records(self) -> list[dict[str, Any]]:
        return [r for r in self.records if (r.get("meta") or {}).get("ok") is not False]

    def failed_records(self) -> list[dict[str, Any]]:
        return [r for r in self.records if (r.get("meta") or {}).get("ok") is False]
