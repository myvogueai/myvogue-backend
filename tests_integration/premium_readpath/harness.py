"""
Harness per integration test Premium read-path.

- Nessun mock di is_effectively_premium (solo spy con wraps).
- Auth Firebase stubbata (verify_id_token) — fuori scope Premium.
- Firestore reale via emulator (FIRESTORE_EMULATOR_HOST) o client già configurato.
"""

from __future__ import annotations

import logging
import os
import sys
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from functools import wraps
from pathlib import Path
from typing import Any, Callable, Iterator
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Emulator host must be visible before Firestore client creation.
_DEFAULT_EMU = "127.0.0.1:8080"
if not os.environ.get("FIRESTORE_EMULATOR_HOST", "").strip():
    # Caller/runner may set this; leave unset if using a real test project.
    pass

os.environ.setdefault("OUTFIT_SCAN_USE_VISION", "false")
os.environ.setdefault("ENGINE_LAB_OFFLINE", "0")
# Avoid empty-string credentials path quirks
if not os.environ.get("GOOGLE_APPLICATION_CREDENTIALS", "").strip():
    os.environ.pop("GOOGLE_APPLICATION_CREDENTIALS", None)


def firestore_ready() -> tuple[bool, str]:
    host = os.environ.get("FIRESTORE_EMULATOR_HOST", "").strip()
    cred = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS", "").strip()
    if host:
        return True, f"emulator:{host}"
    if cred and Path(cred).is_file():
        return True, f"credentials:{cred}"
    return False, "neither FIRESTORE_EMULATOR_HOST nor GOOGLE_APPLICATION_CREDENTIALS"


def bind_real_firestore():
    """
    Assicura che main.db sia un client Firestore reale (emulator o progetto).
    Non modifica i sorgenti di produzione: solo rebinding a runtime nel processo di test.
    """
    from google.auth.credentials import AnonymousCredentials
    from google.cloud import firestore as gc_firestore

    import main as main_mod

    project = (
        os.environ.get("GCLOUD_PROJECT")
        or os.environ.get("GOOGLE_CLOUD_PROJECT")
        or "myvogue-premium-it"
    )
    host = os.environ.get("FIRESTORE_EMULATOR_HOST", "").strip()
    if host:
        # Emulator: no ADC required
        client = gc_firestore.Client(
            project=project, credentials=AnonymousCredentials()
        )
    else:
        # Real test project: Application Default / service account
        client = gc_firestore.Client(project=project)

    # Smoke read against emulator/project
    list(client.collections())
    main_mod.db = client
    return main_mod, client


@contextmanager
def stub_firebase_auth(uid: str) -> Iterator[None]:
    """Stub solo verify_id_token — non tocca is_effectively_premium."""
    import main as main_mod

    with patch.object(
        main_mod.firebase_auth,
        "verify_id_token",
        return_value={"uid": uid},
    ):
        yield


@contextmanager
def spy_is_effectively_premium() -> Iterator[list[str]]:
    """
    Spy con wraps: registra le chiamate e delega alla funzione reale.
    Non è un mock del comportamento.
    """
    import main as main_mod

    calls: list[str] = []
    real = main_mod.is_effectively_premium

    @wraps(real)
    def spied(userId: str) -> bool:
        calls.append(userId)
        return real(userId)

    with patch.object(main_mod, "is_effectively_premium", new=spied):
        yield calls


class LogCapture(logging.Handler):
    def __init__(self) -> None:
        super().__init__(level=logging.WARNING)
        self.messages: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.messages.append(record.getMessage())


@contextmanager
def capture_premium_logs() -> Iterator[LogCapture]:
    handler = LogCapture()
    loggers = [
        logging.getLogger("premium"),
        logging.getLogger(),
    ]
    for lg in loggers:
        lg.addHandler(handler)
        lg.setLevel(logging.WARNING)
    try:
        yield handler
    finally:
        for lg in loggers:
            lg.removeHandler(handler)


def unique_uid(prefix: str) -> str:
    return f"it_{prefix}_{uuid.uuid4().hex[:12]}"


def seed_user(db, uid: str, data: dict[str, Any] | None) -> None:
    ref = db.collection("users").document(uid)
    if data is None:
        # ensure absent
        ref.delete()
        return
    ref.set(data)


def cleanup_user(db, uid: str) -> None:
    try:
        db.collection("users").document(uid).delete()
    except Exception:
        pass
    # best-effort quota docs
    try:
        db.collection("quotas").document(uid).delete()
    except Exception:
        pass


def auth_headers() -> dict[str, str]:
    return {"Authorization": "Bearer test-token"}


def future_until() -> datetime:
    return datetime.now(timezone.utc) + timedelta(days=30)


def past_until() -> datetime:
    return datetime.now(timezone.utc) - timedelta(days=1)
