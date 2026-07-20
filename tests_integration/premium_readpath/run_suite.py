"""
Integration Test Suite — Premium read-path.

Esegue endpoint reali (/outfit, /quickpair, /outfit-scan) contro Firestore
emulator (o progetto di test). Non mocka is_effectively_premium.

Usage:
  # con emulator già in ascolto:
  set FIRESTORE_EMULATOR_HOST=127.0.0.1:8080
  python -m tests_integration.premium_readpath.run_suite

  # oppure lascia che il runner avvii l'emulator (serve Java):
  python -m tests_integration.premium_readpath.run_suite --start-emulator
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import traceback
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[2]
SUITE_DIR = Path(__file__).resolve().parent
REPORT_JSON = ROOT / "lab_out" / "premium_readpath_it_report.json"
REPORT_MD = ROOT / "lab_out" / "premium_readpath_it_report.md"
JRE_JAVA = ROOT / ".tools" / "jre17" / "bin" / "java.exe"


@dataclass
class CaseResult:
    id: str
    title: str
    status: str  # PASS | FAIL | SKIP
    detail: str = ""
    endpoint: str = ""


@dataclass
class SuiteReport:
    started_at: str
    finished_at: str = ""
    firestore_mode: str = ""
    results: list[CaseResult] = field(default_factory=list)

    @property
    def passed(self) -> int:
        return sum(1 for r in self.results if r.status == "PASS")

    @property
    def failed(self) -> int:
        return sum(1 for r in self.results if r.status == "FAIL")

    @property
    def skipped(self) -> int:
        return sum(1 for r in self.results if r.status == "SKIP")


def _find_java() -> str | None:
    if JRE_JAVA.is_file():
        return str(JRE_JAVA)
    from shutil import which

    return which("java")


def _emulator_up(host: str) -> bool:
    import socket

    if ":" in host:
        h, p = host.rsplit(":", 1)
        port = int(p)
    else:
        h, port = host, 8080
    try:
        with socket.create_connection((h, port), timeout=1.5):
            return True
    except OSError:
        return False


def start_emulator() -> subprocess.Popen | None:
    java = _find_java()
    if not java:
        print("ERROR: Java non trovato (serve per Firestore emulator).", file=sys.stderr)
        return None

    env = os.environ.copy()
    env["JAVA_HOME"] = str(Path(java).resolve().parents[1])
    env["PATH"] = str(Path(java).resolve().parent) + os.pathsep + env.get("PATH", "")

    # firebase-tools on Windows
    firebase = "firebase.cmd" if os.name == "nt" else "firebase"
    cmd = [
        firebase,
        "emulators:start",
        "--only",
        "firestore",
        "--project",
        "myvogue-premium-it",
    ]
    print("Starting Firestore emulator:", " ".join(cmd))
    proc = subprocess.Popen(
        cmd,
        cwd=str(SUITE_DIR),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    host = os.environ.get("FIRESTORE_EMULATOR_HOST", "127.0.0.1:8080")
    deadline = time.time() + 90
    while time.time() < deadline:
        if proc.poll() is not None:
            out = proc.stdout.read() if proc.stdout else ""
            print(out, file=sys.stderr)
            return None
        if _emulator_up(host.split("//")[-1]):
            print("Firestore emulator is up:", host)
            return proc
        time.sleep(0.5)
    print("ERROR: emulator timeout", file=sys.stderr)
    proc.terminate()
    return None


def write_report(report: SuiteReport) -> None:
    REPORT_JSON.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "started_at": report.started_at,
        "finished_at": report.finished_at,
        "firestore_mode": report.firestore_mode,
        "summary": {
            "passed": report.passed,
            "failed": report.failed,
            "skipped": report.skipped,
            "total": len(report.results),
        },
        "results": [asdict(r) for r in report.results],
    }
    REPORT_JSON.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    lines = [
        "# Premium read-path — Integration Test Report",
        "",
        f"- Started: `{report.started_at}`",
        f"- Finished: `{report.finished_at}`",
        f"- Firestore: `{report.firestore_mode}`",
        f"- Summary: **{report.passed} PASS** / **{report.failed} FAIL** / "
        f"{report.skipped} SKIP / {len(report.results)} total",
        "",
        "| ID | Status | Endpoint | Title | Detail |",
        "|----|--------|----------|-------|--------|",
    ]
    for r in report.results:
        detail = (r.detail or "").replace("|", "\\|").replace("\n", " ")
        lines.append(
            f"| {r.id} | {r.status} | `{r.endpoint}` | {r.title} | {detail} |"
        )
    lines.append("")
    REPORT_MD.write_text("\n".join(lines), encoding="utf-8")
    print(f"\nReport written:\n  {REPORT_MD}\n  {REPORT_JSON}")


def run_case(
    report: SuiteReport,
    case_id: str,
    title: str,
    endpoint: str,
    fn: Callable[[], str | None],
) -> None:
    try:
        detail = fn() or ""
        report.results.append(
            CaseResult(
                id=case_id, title=title, status="PASS", detail=detail, endpoint=endpoint
            )
        )
        print(f"  PASS  {case_id}: {title}")
    except Exception as exc:
        tb = traceback.format_exc(limit=4)
        report.results.append(
            CaseResult(
                id=case_id,
                title=title,
                status="FAIL",
                detail=f"{exc}\n{tb}",
                endpoint=endpoint,
            )
        )
        print(f"  FAIL  {case_id}: {title} — {exc}")


def run_all_cases(report: SuiteReport) -> None:
    from fastapi.testclient import TestClient

    from tests_integration.premium_readpath.harness import (
        auth_headers,
        bind_real_firestore,
        capture_premium_logs,
        cleanup_user,
        future_until,
        past_until,
        seed_user,
        spy_is_effectively_premium,
        stub_firebase_auth,
        unique_uid,
    )

    main_mod, db = bind_real_firestore()
    # raise_server_exceptions=False: errori post-gate (es. tzdata) non mascherano il gate Premium
    client = TestClient(main_mod.app, raise_server_exceptions=False)

    def assert_outfit_premium(uid: str) -> str:
        with stub_firebase_auth(uid):
            r = client.get(
                "/outfit",
                params={"userId": uid, "stagione": "estate"},
                headers=auth_headers(),
            )
        body = r.json() if r.content else {}
        err = str(body.get("error") or "")
        if r.status_code != 400 or "stile" not in err.lower():
            raise AssertionError(
                f"expected Premium gate (400 stile required), got "
                f"{r.status_code} body={body}"
            )
        return f"status={r.status_code} premium_gate=stile_required"

    def assert_outfit_free(uid: str) -> str:
        with stub_firebase_auth(uid):
            r = client.get(
                "/outfit",
                params={"userId": uid, "stagione": "estate"},
                headers=auth_headers(),
            )
        body = r.json() if r.content else {}
        err = str(body.get("error") or "")
        # Free must NOT hit the Premium-only stile requirement
        if r.status_code == 400 and "stile" in err.lower() and "premium" in err.lower():
            raise AssertionError(f"Free user hit Premium stile gate: {body}")
        # Free branch marks premium false when it returns structured free payload
        if body.get("premium") is True:
            raise AssertionError(f"expected Free branch, got premium=true: {body}")
        return f"status={r.status_code} premium_field={body.get('premium')} error={err[:80]}"

    def assert_qp_premium(uid: str) -> str:
        with stub_firebase_auth(uid):
            r = client.get(
                "/quickpair",
                params={
                    "userId": uid,
                    "baseId": "missing-base",
                    "stagione": "estate",
                    "variants": 3,
                },
                headers=auth_headers(),
            )
        # Premium clears the variants=3 gate → 404 missing base (not 403 PREMIUM_REQUIRED)
        if r.status_code == 403:
            raise AssertionError(f"Premium blocked as Free: {r.status_code} {r.text}")
        if r.status_code != 404:
            raise AssertionError(f"expected 404 after Premium gate, got {r.status_code} {r.text}")
        return f"status={r.status_code} (past PREMIUM_REQUIRED gate)"

    def assert_qp_free(uid: str) -> str:
        with stub_firebase_auth(uid):
            r = client.get(
                "/quickpair",
                params={
                    "userId": uid,
                    "baseId": "missing-base",
                    "stagione": "estate",
                    "variants": 3,
                },
                headers=auth_headers(),
            )
        if r.status_code != 403:
            raise AssertionError(f"expected 403 PREMIUM_REQUIRED, got {r.status_code} {r.text}")
        detail = r.json().get("detail") if r.content else {}
        code = detail.get("code") if isinstance(detail, dict) else None
        if code != "PREMIUM_REQUIRED":
            raise AssertionError(f"expected PREMIUM_REQUIRED, got {detail}")
        return "status=403 PREMIUM_REQUIRED"

    def assert_scan_premium(uid: str) -> str:
        with stub_firebase_auth(uid):
            r = client.post(
                "/outfit-scan",
                headers=auth_headers(),
                json={
                    "userId": uid,
                    "imagePath": f"scans/{uid}/it.jpg",
                },
            )
        # Gate Premium: non deve essere 403 PREMIUM_REQUIRED
        if r.status_code == 403:
            detail = r.json().get("detail") if r.content else {}
            code = detail.get("code") if isinstance(detail, dict) else None
            if code == "PREMIUM_REQUIRED":
                raise AssertionError(f"Premium blocked on outfit-scan: {r.text}")
        if r.status_code == 200:
            return f"status=200 success={r.json().get('success')}"
        # Accetta altri errori post-gate (quota/storage/tz) purché non sia PREMIUM_REQUIRED
        return f"status={r.status_code} (past PREMIUM_REQUIRED gate)"

    def assert_scan_free(uid: str) -> str:
        with stub_firebase_auth(uid):
            r = client.post(
                "/outfit-scan",
                headers=auth_headers(),
                json={
                    "userId": uid,
                    "imagePath": f"scans/{uid}/it.jpg",
                },
            )
        if r.status_code != 403:
            raise AssertionError(f"expected 403, got {r.status_code} {r.text}")
        detail = r.json().get("detail") if r.content else {}
        code = detail.get("code") if isinstance(detail, dict) else None
        if code != "PREMIUM_REQUIRED":
            raise AssertionError(f"expected PREMIUM_REQUIRED, got {detail}")
        return "status=403 PREMIUM_REQUIRED"

    # ----- Case 1 -----
    def case_1() -> str:
        uid = unique_uid("c1")
        try:
            seed_user(
                db,
                uid,
                {"isPremium": True, "premiumUntil": future_until()},
            )
            return assert_outfit_premium(uid)
        finally:
            cleanup_user(db, uid)

    run_case(
        report,
        "IT-1",
        "isPremium=true + premiumUntil futuro -> /outfit Premium",
        "/outfit",
        case_1,
    )

    # ----- Case 2 -----
    def case_2() -> str:
        uid = unique_uid("c2")
        try:
            seed_user(
                db,
                uid,
                {"isPremium": True, "premiumUntil": past_until()},
            )
            return assert_outfit_free(uid)
        finally:
            cleanup_user(db, uid)

    run_case(
        report,
        "IT-2",
        "isPremium=true + premiumUntil passato -> /outfit Free",
        "/outfit",
        case_2,
    )

    # ----- Case 3 -----
    def case_3() -> str:
        uid = unique_uid("c3")
        try:
            seed_user(
                db,
                uid,
                {"isPremium": False, "premiumUntil": future_until()},
            )
            return assert_outfit_free(uid)
        finally:
            cleanup_user(db, uid)

    run_case(
        report,
        "IT-3",
        "isPremium=false + premiumUntil futuro -> Free",
        "/outfit",
        case_3,
    )

    # ----- Case 4 legacy + log -----
    def case_4() -> str:
        uid = unique_uid("c4")
        try:
            seed_user(db, uid, {"isPremium": True})
            with capture_premium_logs() as logs:
                detail = assert_outfit_premium(uid)
            joined = "\n".join(logs.messages)
            if "LEGACY_PREMIUM_NO_EXPIRY" not in joined:
                raise AssertionError(
                    f"missing LEGACY_PREMIUM_NO_EXPIRY in logs: {logs.messages!r}"
                )
            if uid not in joined:
                raise AssertionError(f"legacy log missing uid: {joined}")
            return detail + " | log=LEGACY_PREMIUM_NO_EXPIRY"
        finally:
            cleanup_user(db, uid)

    run_case(
        report,
        "IT-4",
        "Legacy isPremium=true senza premiumUntil -> Premium + LEGACY log",
        "/outfit",
        case_4,
    )

    # ----- Case 5 invalid until + log -----
    def case_5() -> str:
        uid = unique_uid("c5")
        try:
            seed_user(
                db,
                uid,
                {"isPremium": True, "premiumUntil": "not-a-date"},
            )
            with capture_premium_logs() as logs:
                detail = assert_outfit_free(uid)
            joined = "\n".join(logs.messages)
            if "INVALID_PREMIUM_UNTIL" not in joined:
                raise AssertionError(
                    f"missing INVALID_PREMIUM_UNTIL in logs: {logs.messages!r}"
                )
            return detail + " | log=INVALID_PREMIUM_UNTIL"
        finally:
            cleanup_user(db, uid)

    run_case(
        report,
        "IT-5",
        "premiumUntil invalido -> Free + INVALID log",
        "/outfit",
        case_5,
    )

    # ----- Case 6 missing doc -----
    def case_6() -> str:
        uid = unique_uid("c6_missing")
        try:
            seed_user(db, uid, None)
            return assert_outfit_free(uid)
        finally:
            cleanup_user(db, uid)

    run_case(
        report,
        "IT-6",
        "doc utente assente -> Free (fail-closed)",
        "/outfit",
        case_6,
    )

    # ----- Case 7: all endpoints go through is_effectively_premium -----
    def case_7() -> str:
        uid = unique_uid("c7")
        try:
            seed_user(
                db,
                uid,
                {"isPremium": True, "premiumUntil": future_until()},
            )
            with spy_is_effectively_premium() as calls:
                with stub_firebase_auth(uid):
                    r1 = client.get(
                        "/outfit",
                        params={"userId": uid, "stagione": "estate"},
                        headers=auth_headers(),
                    )
                    r2 = client.get(
                        "/quickpair",
                        params={
                            "userId": uid,
                            "baseId": "x",
                            "stagione": "estate",
                            "variants": 3,
                        },
                        headers=auth_headers(),
                    )
                    r3 = client.post(
                        "/outfit-scan",
                        headers=auth_headers(),
                        json={
                            "userId": uid,
                            "imagePath": f"scans/{uid}/it.jpg",
                        },
                    )
            if calls.count(uid) < 3:
                raise AssertionError(
                    f"is_effectively_premium not called for all endpoints; "
                    f"calls={calls} statuses={[r1.status_code, r2.status_code, r3.status_code]}"
                )
            # Ensure real function ran (Premium behaviour observable)
            if r1.status_code != 400:
                raise AssertionError(f"/outfit unexpected {r1.status_code}")
            if r2.status_code == 403:
                raise AssertionError("/quickpair still Free-gated")
            if r3.status_code == 403:
                detail = r3.json().get("detail") if r3.content else {}
                if isinstance(detail, dict) and detail.get("code") == "PREMIUM_REQUIRED":
                    raise AssertionError("/outfit-scan still Free-gated")
            return (
                f"calls={len(calls)} statuses="
                f"{r1.status_code}/{r2.status_code}/{r3.status_code}"
            )
        finally:
            cleanup_user(db, uid)

    run_case(
        report,
        "IT-7",
        "/outfit + /quickpair + /outfit-scan passano da is_effectively_premium()",
        "/outfit,/quickpair,/outfit-scan",
        case_7,
    )

    # Extra matrix: same Free/Premium signals on quickpair + outfit-scan
    def case_7b_qp_scan_expired() -> str:
        uid = unique_uid("c7b")
        try:
            seed_user(
                db,
                uid,
                {"isPremium": True, "premiumUntil": past_until()},
            )
            d1 = assert_qp_free(uid)
            d2 = assert_scan_free(uid)
            return f"quickpair[{d1}] outfit-scan[{d2}]"
        finally:
            cleanup_user(db, uid)

    run_case(
        report,
        "IT-7b",
        "premiumUntil passato -> Free anche su /quickpair e /outfit-scan",
        "/quickpair,/outfit-scan",
        case_7b_qp_scan_expired,
    )

    def case_7c_qp_scan_active() -> str:
        uid = unique_uid("c7c")
        try:
            seed_user(
                db,
                uid,
                {"isPremium": True, "premiumUntil": future_until()},
            )
            d1 = assert_qp_premium(uid)
            d2 = assert_scan_premium(uid)
            return f"quickpair[{d1}] outfit-scan[{d2}]"
        finally:
            cleanup_user(db, uid)

    run_case(
        report,
        "IT-7c",
        "premiumUntil futuro -> Premium anche su /quickpair e /outfit-scan",
        "/quickpair,/outfit-scan",
        case_7c_qp_scan_active,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Premium read-path integration suite")
    parser.add_argument(
        "--start-emulator",
        action="store_true",
        help="Avvia Firestore emulator se non già in ascolto",
    )
    parser.add_argument(
        "--emulator-host",
        default=os.environ.get("FIRESTORE_EMULATOR_HOST", "127.0.0.1:8080"),
    )
    args = parser.parse_args(argv)

    report = SuiteReport(started_at=datetime.now(timezone.utc).isoformat())
    emu_proc: subprocess.Popen | None = None

    try:
        host = args.emulator_host.strip()
        cred = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS", "").strip()

        if args.start_emulator or not cred:
            os.environ["FIRESTORE_EMULATOR_HOST"] = host
            os.environ.setdefault("GCLOUD_PROJECT", "myvogue-premium-it")
            os.environ.setdefault("GOOGLE_CLOUD_PROJECT", "myvogue-premium-it")
            if not _emulator_up(host):
                if not args.start_emulator and not cred:
                    # auto-start when no credentials
                    args.start_emulator = True
                if args.start_emulator:
                    emu_proc = start_emulator()
                    if emu_proc is None:
                        report.firestore_mode = "unavailable"
                        report.results.append(
                            CaseResult(
                                id="IT-SETUP",
                                title="Firestore emulator/credentials availability",
                                status="FAIL",
                                detail="Cannot start emulator (Java/firebase) and no credentials",
                                endpoint="setup",
                            )
                        )
                        report.finished_at = datetime.now(timezone.utc).isoformat()
                        write_report(report)
                        return 2
                else:
                    report.firestore_mode = "unavailable"
                    report.results.append(
                        CaseResult(
                            id="IT-SETUP",
                            title="Firestore availability",
                            status="SKIP",
                            detail="Set FIRESTORE_EMULATOR_HOST or pass --start-emulator",
                            endpoint="setup",
                        )
                    )
                    report.finished_at = datetime.now(timezone.utc).isoformat()
                    write_report(report)
                    return 0
            report.firestore_mode = f"emulator:{host}"
        else:
            report.firestore_mode = f"credentials:{cred}"

        print(f"Firestore mode: {report.firestore_mode}")
        print("Running integration cases...")
        run_all_cases(report)
    except Exception as exc:
        report.results.append(
            CaseResult(
                id="IT-SETUP",
                title="Suite bootstrap",
                status="FAIL",
                detail=f"{exc}\n{traceback.format_exc(limit=6)}",
                endpoint="setup",
            )
        )
        print(f"SETUP FAIL: {exc}")
    finally:
        report.finished_at = datetime.now(timezone.utc).isoformat()
        write_report(report)
        if emu_proc is not None and emu_proc.poll() is None:
            emu_proc.terminate()
            try:
                emu_proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                emu_proc.kill()

    print(
        f"\nDone: {report.passed} PASS / {report.failed} FAIL / {report.skipped} SKIP"
    )
    return 0 if report.failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
