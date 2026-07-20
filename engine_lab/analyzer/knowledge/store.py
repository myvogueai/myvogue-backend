"""Filesystem Knowledge Base for Engine Lab anomalies (lab.kb.v1)."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

KB_SCHEMA_VERSION = "lab.kb.v1"
DEFAULT_KB_PATH = Path("lab_knowledge") / "kb.json"

AnomalyStatus = Literal["open", "resolved", "accepted", "muted"]


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


def default_kb_path() -> Path:
    env = os.environ.get("ENGINE_LAB_KB", "").strip()
    if env:
        return Path(env)
    return DEFAULT_KB_PATH


def empty_store() -> dict[str, Any]:
    return {
        "schemaVersion": KB_SCHEMA_VERSION,
        "updatedAt": _utcnow(),
        "anomalies": {},
        "batches": {},
    }


class KnowledgeBase:
    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path) if path else default_kb_path()
        self.data = empty_store()
        if self.path.exists():
            self.load()

    def load(self) -> None:
        raw = json.loads(self.path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ValueError(f"Invalid KB at {self.path}")
        self.data = raw
        self.data.setdefault("schemaVersion", KB_SCHEMA_VERSION)
        self.data.setdefault("anomalies", {})
        self.data.setdefault("batches", {})

    def save(self) -> Path:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.data["updatedAt"] = _utcnow()
        self.data["schemaVersion"] = KB_SCHEMA_VERSION
        tmp = self.path.with_suffix(self.path.suffix + ".tmp")
        tmp.write_text(json.dumps(self.data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tmp.replace(self.path)
        return self.path

    @property
    def anomalies(self) -> dict[str, Any]:
        return self.data.setdefault("anomalies", {})

    @property
    def batches(self) -> dict[str, Any]:
        return self.data.setdefault("batches", {})

    def get(self, anomaly_id: str) -> dict[str, Any] | None:
        return self.anomalies.get(anomaly_id)

    def list_anomalies(
        self,
        *,
        status: str | None = None,
        detector_id: str | None = None,
    ) -> list[dict[str, Any]]:
        rows = list(self.anomalies.values())
        if status:
            rows = [a for a in rows if a.get("status") == status]
        if detector_id:
            rows = [a for a in rows if a.get("detectorId") == detector_id]
        rows.sort(key=lambda a: (a.get("lastSeenAt") or "", a.get("id") or ""), reverse=True)
        return rows

    def set_status(self, anomaly_id: str, status: AnomalyStatus, *, note: str = "") -> dict[str, Any]:
        anom = self.anomalies.get(anomaly_id)
        if not anom:
            raise KeyError(anomaly_id)
        anom["status"] = status
        anom["statusUpdatedAt"] = _utcnow()
        if note:
            anom.setdefault("notes", []).append({"at": _utcnow(), "text": note, "status": status})
        self.save()
        return anom
