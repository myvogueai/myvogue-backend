"""
Automatic reproduction + repro-script generation for Engine Lab findings.

Lab-only: re-runs cores via simulator fixtures / static probes; never patches the engine.
"""

from __future__ import annotations

import math
import re
import traceback
from pathlib import Path
from typing import Any

from engine_lab.analyzer.evidence import (
    EvidencePack,
    build_evidence_pack,
    calibrate_confidence_level,
    score_evidence_strength,
)
from engine_lab.analyzer.finding import Finding
from engine_lab.analyzer.index import RunIndex
from engine_lab.analyzer.oracles.color_policy import (
    hard_filter_rejects_identical,
    policies_aligned,
)
from engine_lab.analyzer.suspects import suspected_function_for
from engine_lab.normalize import outfit_item_ids

_BREAKDOWN_TOL = 1e-3


def _safe_slug(text: str, *, max_len: int = 80) -> str:
    s = re.sub(r"[^a-zA-Z0-9._-]+", "_", text).strip("_")
    return (s or "finding")[:max_len]


def _records_by_id(index: RunIndex) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for rec in index.records:
        rid = rec.get("runId")
        if rid:
            out[str(rid)] = rec
    return out


def _item_sig(item_ids: dict[str, Any] | None) -> tuple:
    if not item_ids:
        return ()
    keys = ("pezzoUnico", "top", "bottom", "layer", "shoes")
    return tuple((k, item_ids.get(k)) for k in keys)


def _outfit_complete(outfit: dict[str, Any] | None) -> bool:
    if not outfit:
        return False
    shoes = outfit.get("shoes")
    piece = outfit.get("pezzoUnico")
    top = outfit.get("top")
    bottom = outfit.get("bottom")
    if not shoes:
        return False
    if piece:
        return True
    return bool(top and bottom)


# --- Predicate checks (mirror detectors; used for offline + live confirmation) ---


def _check_integrity_on_record(detector_id: str, rec: dict[str, Any]) -> bool:
    meta = rec.get("meta") or {}
    selected = rec.get("selected") or {}
    ok = meta.get("ok")
    score = selected.get("score")
    outfit = selected.get("outfit")

    if detector_id == "integrity.ok_missing_score":
        return ok is True and score is None
    if detector_id == "integrity.invalid_score":
        return ok is True and isinstance(score, float) and (math.isnan(score) or math.isinf(score))
    if detector_id == "integrity.ok_missing_outfit":
        return ok is True and not outfit
    if detector_id == "integrity.incomplete_outfit":
        return ok is True and isinstance(outfit, dict) and not _outfit_complete(outfit)
    if detector_id == "integrity.breakdown_mismatch":
        if not (ok is True and isinstance(selected.get("breakdown"), dict) and isinstance(score, (int, float))):
            return False
        bd = selected["breakdown"]
        components = [float(v) for k, v in bd.items() if k != "total" and isinstance(v, (int, float))]
        comp_sum = sum(components)
        if abs(comp_sum - float(score)) > _BREAKDOWN_TOL:
            return True
        total_field = bd.get("total")
        return isinstance(total_field, (int, float)) and abs(float(total_field) - float(score)) > _BREAKDOWN_TOL
    if detector_id == "integrity.selected_not_in_candidates":
        if not (ok is True and outfit and (rec.get("candidates") or [])):
            return False
        sel_sig = _item_sig(outfit_item_ids(outfit))
        for cand in rec.get("candidates") or []:
            c_ids = cand.get("itemIds")
            if not c_ids and isinstance(cand.get("outfit"), dict):
                c_ids = outfit_item_ids(cand["outfit"])
            if _item_sig(c_ids) == sel_sig:
                return False
        return True
    if detector_id == "integrity.selected_score_vs_candidate":
        if not (ok is True and outfit and isinstance(score, (int, float))):
            return False
        sel_sig = _item_sig(outfit_item_ids(outfit))
        for cand in rec.get("candidates") or []:
            c_ids = cand.get("itemIds")
            if not c_ids and isinstance(cand.get("outfit"), dict):
                c_ids = outfit_item_ids(cand["outfit"])
            if _item_sig(c_ids) != sel_sig:
                continue
            c_score = cand.get("score")
            return (
                isinstance(c_score, (int, float))
                and abs(float(c_score) - float(score)) > _BREAKDOWN_TOL
            )
        return False
    if detector_id == "integrity.fail_missing_error":
        return ok is False and not meta.get("error")
    return False


def _check_rule_on_record(detector_id: str, rec: dict[str, Any]) -> bool:
    if (rec.get("meta") or {}).get("ok") is False:
        return False
    selected = rec.get("selected") or {}
    outfit = selected.get("outfit")

    if detector_id == "rule.style_target_ignored_without_mismatch":
        req = rec.get("request") or {}
        target = (req.get("stile") or (rec.get("meta") or {}).get("stile") or "").strip().lower()
        if not target or not isinstance(outfit, dict):
            return False
        styles = []
        for slot in ("pezzoUnico", "top", "bottom", "layer", "shoes"):
            it = outfit.get(slot)
            if isinstance(it, dict) and it.get("stile"):
                styles.append(str(it.get("stile")).strip().lower())
        if not styles or any(s == target for s in styles):
            return False
        sm = (selected.get("breakdown") or {}).get("style_mismatch", 0.0)
        return isinstance(sm, (int, float)) and float(sm) == 0.0
    if detector_id == "rule.same_color_hard_filter_vs_mono_bonus":
        # Static policy finding — not per-record.
        return False
    return False


def anomaly_holds_on_record(detector_id: str, rec: dict[str, Any]) -> bool:
    if detector_id.startswith("integrity."):
        return _check_integrity_on_record(detector_id, rec)
    if detector_id.startswith("rule."):
        return _check_rule_on_record(detector_id, rec)
    return False


def _reproduce_static(finding: Finding) -> dict[str, Any]:
    """Reproduce QA-01-style static contradiction (or confirm it is resolved)."""
    logs: list[str] = []
    attempts: list[dict[str, Any]] = []

    rejects = hard_filter_rejects_identical("nero", "nero")
    attempts.append({"kind": "oracle", "pair": ["nero", "nero"], "rejectsIdentical": rejects})
    logs.append(f"oracle hard_filter_rejects_identical(nero,nero)={rejects}")
    logs.append(f"policies_aligned={policies_aligned()}")

    main_result: bool | None = None
    main_error: str | None = None
    try:
        from main import are_compatible  # type: ignore

        main_result = bool(are_compatible("nero", "nero"))
        attempts.append(
            {
                "kind": "main.are_compatible",
                "result": main_result,
                "expectTrue": True,
                "productPolicy": "monochrome allowed",
            }
        )
        logs.append(f"main.are_compatible(nero,nero)={main_result}")
    except Exception as exc:  # pragma: no cover
        main_error = f"{type(exc).__name__}: {exc}"
        attempts.append({"kind": "main.are_compatible", "error": main_error})
        logs.append(f"main.are_compatible probe failed: {main_error}")

    # Finding claims contradiction: confirmed only if filter still rejects identical
    # while we expect product policy to allow mono.
    contradiction_holds = rejects is True or main_result is False
    if main_result is True and rejects is False:
        contradiction_holds = False

    return {
        "status": "confirmed_static" if contradiction_holds else "failed",
        "method": "static_probe",
        "confirmed": contradiction_holds,
        "attempts": attempts,
        "logs": logs,
        "error": main_error,
        "aligned": not contradiction_holds,
    }


def _resolve_inventory_path(path_str: str | None, *, cwd: Path | None = None) -> Path | None:
    if not path_str:
        return None
    p = Path(path_str)
    if p.exists():
        return p
    # Relative to repo root (parent of engine_lab)
    repo = Path(__file__).resolve().parents[2]
    cand = repo / path_str
    if cand.exists():
        return cand
    if cwd:
        cand2 = Path(cwd) / path_str
        if cand2.exists():
            return cand2
    return None


def _replay_run(repro: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
    """Re-execute a single lab run from repro metadata. Returns (record_dict, logs)."""
    logs: list[str] = []
    inv_path = _resolve_inventory_path(repro.get("inventoryPath"))
    engine = repro.get("engine")
    if not inv_path or engine not in ("outfit", "quickpair"):
        logs.append("skip replay: missing inventoryPath or engine")
        return None, logs

    from engine_lab.inventory.fixture import load_fixture
    from engine_lab.simulator.runner import run_single

    req = repro.get("request") or {}
    seed = repro.get("seed") or req.get("seed")
    logs.append(f"replay fixture={inv_path} engine={engine} seed={seed}")

    bundle = load_fixture(inv_path)
    record = run_single(
        bundle,
        engine=engine,
        seed=str(seed) if seed is not None else None,
        stile=req.get("stile"),
        stagione=req.get("stagione"),
        lang=req.get("lang") or "it",
        selection=req.get("selection") or "best",
        base_id=req.get("baseId"),
    )
    d = record.to_dict()
    logs.append(f"replay ok={ (d.get('meta') or {}).get('ok') } runId={d.get('runId')}")
    return d, logs


def _reproduce_from_runs(finding: Finding, index: RunIndex, by_id: dict[str, dict[str, Any]]) -> dict[str, Any]:
    run_ids = (finding.evidence or {}).get("runIds") or []
    if not isinstance(run_ids, list) or not run_ids:
        return {
            "status": "skipped",
            "method": "none",
            "confirmed": False,
            "attempts": [],
            "logs": ["no runIds on finding"],
        }

    logs: list[str] = []
    attempts: list[dict[str, Any]] = []
    offline_hits = 0
    live_hits = 0
    live_tries = 0

    for rid in [str(x) for x in run_ids[:3]]:
        rec = by_id.get(rid)
        if not rec:
            logs.append(f"run {rid} missing from index")
            continue
        offline = anomaly_holds_on_record(finding.detector_id, rec)
        attempts.append({"kind": "offline_recheck", "runId": rid, "holds": offline})
        logs.append(f"offline_recheck {rid} holds={offline}")
        if offline:
            offline_hits += 1

        repro = finding.repro if finding.repro.get("runId") == rid else None
        if repro is None:
            # Prefer sample repro matching this run, else finding.repro if same run, else build from rec
            inv = rec.get("inventory") or {}
            req = rec.get("request") or {}
            repro = {
                "engine": rec.get("engine"),
                "runId": rid,
                "seed": req.get("seed") or (rec.get("meta") or {}).get("seed"),
                "fixtureId": inv.get("fixtureId"),
                "inventoryPath": inv.get("path"),
                "request": {k: req.get(k) for k in ("stile", "stagione", "baseId", "selection", "lang") if k in req},
            }

        if not repro.get("inventoryPath"):
            logs.append(f"no inventoryPath for {rid}; live replay skipped")
            continue

        live_tries += 1
        try:
            replayed, rlogs = _replay_run(repro)
            logs.extend(rlogs)
            if replayed is None:
                attempts.append({"kind": "live_replay", "runId": rid, "status": "skipped"})
                continue
            holds = anomaly_holds_on_record(finding.detector_id, replayed)
            attempts.append(
                {
                    "kind": "live_replay",
                    "runId": rid,
                    "replayRunId": replayed.get("runId"),
                    "holds": holds,
                    "ok": (replayed.get("meta") or {}).get("ok"),
                    "score": (replayed.get("selected") or {}).get("score"),
                }
            )
            logs.append(f"live_replay {rid} holds={holds}")
            if holds:
                live_hits += 1
        except Exception as exc:
            err = f"{type(exc).__name__}: {exc}"
            attempts.append({"kind": "live_replay", "runId": rid, "error": err})
            logs.append(f"live_replay error {rid}: {err}")
            logs.append(traceback.format_exc(limit=4))

    if live_hits > 0:
        status = "confirmed"
    elif offline_hits > 0 and live_tries == 0:
        status = "confirmed_offline"
    elif offline_hits > 0 and live_hits == 0 and live_tries > 0:
        # Present in batch but not on fresh replay (flaky / seed drift)
        status = "not_reproduced"
    elif offline_hits > 0:
        status = "confirmed_offline"
    else:
        status = "failed"

    return {
        "status": status,
        "method": "live_replay" if live_tries else "offline_recheck",
        "confirmed": status in ("confirmed", "confirmed_offline"),
        "attempts": attempts,
        "logs": logs,
        "offlineHits": offline_hits,
        "liveHits": live_hits,
        "liveTries": live_tries,
    }


def reproduce_finding(finding: Finding, index: RunIndex, by_id: dict[str, dict[str, Any]]) -> dict[str, Any]:
    if finding.detector_id == "rule.same_color_hard_filter_vs_mono_bonus":
        return _reproduce_static(finding)
    if finding.evidence.get("scope") == "batch_static":
        return _reproduce_static(finding)
    return _reproduce_from_runs(finding, index, by_id)


def generate_repro_script(finding: Finding, pack: EvidencePack, reproduction: dict[str, Any]) -> str:
    """Emit a standalone Python script the user can re-run offline."""
    det = finding.detector_id
    repro = finding.repro or {}
    inv = repro.get("inventoryPath") or ""
    engine = repro.get("engine") or ""
    seed = repro.get("seed")
    req = repro.get("request") or {}
    suspect = finding.suspected_function or pack.suspected_function

    lines = [
        "#!/usr/bin/env python3",
        '"""Auto-generated Engine Lab repro script — does not modify the engine."""',
        "from __future__ import annotations",
        "",
        f"# Finding: {finding.title}",
        f"# Detector: {det}",
        f"# Suspected: {suspect}",
        f"# ConfidenceLevel: {finding.confidence_level}",
        f"# EvidenceStrength: {finding.evidence_strength}",
        f"# Reproduction status: {reproduction.get('status')}",
        "",
    ]

    if det == "rule.same_color_hard_filter_vs_mono_bonus" or finding.evidence.get("scope") == "batch_static":
        lines.extend(
            [
                "from engine_lab.analyzer.oracles.color_policy import (",
                "    hard_filter_rejects_identical,",
                "    policies_aligned,",
                ")",
                "",
                "def main() -> None:",
                "    print('policies_aligned:', policies_aligned())",
                "    print('oracle rejects nero↔nero:', hard_filter_rejects_identical('nero', 'nero'))",
                "    try:",
                "        from main import are_compatible",
                "        print('are_compatible(nero,nero):', are_compatible('nero', 'nero'))",
                "        print('expect True (monochrome allowed)')",
                "    except Exception as exc:",
                "        print('main probe skipped:', exc)",
                "",
                "if __name__ == '__main__':",
                "    main()",
                "",
            ]
        )
        return "\n".join(lines)

    if inv and engine in ("outfit", "quickpair"):
        lines.extend(
            [
                "from engine_lab.analyzer.reproduce import anomaly_holds_on_record",
                "from engine_lab.inventory.fixture import load_fixture",
                "from engine_lab.simulator.runner import run_single",
                "",
                f"DETECTOR_ID = {det!r}",
                f"INVENTORY = {inv!r}",
                f"ENGINE = {engine!r}",
                f"SEED = {seed!r}",
                f"STILE = {req.get('stile')!r}",
                f"STAGIONE = {req.get('stagione')!r}",
                f"BASE_ID = {req.get('baseId')!r}",
                f"SELECTION = {req.get('selection') or 'best'!r}",
                "",
                "def main() -> None:",
                "    bundle = load_fixture(INVENTORY)",
                "    record = run_single(",
                "        bundle,",
                "        engine=ENGINE,",
                "        seed=None if SEED is None else str(SEED),",
                "        stile=STILE,",
                "        stagione=STAGIONE,",
                "        selection=SELECTION,",
                "        base_id=BASE_ID,",
                "    )",
                "    d = record.to_dict()",
                "    holds = anomaly_holds_on_record(DETECTOR_ID, d)",
                "    print('runId', d.get('runId'))",
                "    print('ok', (d.get('meta') or {}).get('ok'))",
                "    print('score', (d.get('selected') or {}).get('score'))",
                "    print('anomaly_holds', holds)",
                "",
                "if __name__ == '__main__':",
                "    main()",
                "",
            ]
        )
        return "\n".join(lines)

    # Fallback: offline assert against recorded run ids
    run_ids = pack.run_ids[:5]
    lines.extend(
        [
            "import json",
            "from pathlib import Path",
            "",
            "from engine_lab.analyzer.reproduce import anomaly_holds_on_record",
            "",
            f"DETECTOR_ID = {det!r}",
            f"RUN_IDS = {run_ids!r}",
            "NDJSON = Path('runs.ndjson')  # adjust to batch path",
            "",
            "def main() -> None:",
            "    by_id = {}",
            "    for line in NDJSON.read_text(encoding='utf-8').splitlines():",
            "        if not line.strip():",
            "            continue",
            "        rec = json.loads(line)",
            "        by_id[str(rec.get('runId'))] = rec",
            "    for rid in RUN_IDS:",
            "        rec = by_id.get(rid)",
            "        if not rec:",
            "            print(rid, 'MISSING')",
            "            continue",
            "        print(rid, 'holds=', anomaly_holds_on_record(DETECTOR_ID, rec))",
            "",
            "if __name__ == '__main__':",
            "    main()",
            "",
        ]
    )
    return "\n".join(lines)


def write_repro_script(
    finding: Finding,
    pack: EvidencePack,
    reproduction: dict[str, Any],
    out_dir: Path,
) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    slug = _safe_slug(finding.fingerprint or finding.detector_id)
    path = out_dir / f"repro_{slug}.py"
    script = generate_repro_script(finding, pack, reproduction)
    path.write_text(script, encoding="utf-8")
    return path


def enrich_findings_with_evidence(
    findings: list[Finding],
    index: RunIndex,
    *,
    evidence_dir: str | Path | None = None,
    reproduce: bool = True,
) -> list[Finding]:
    """
    For each finding: attach suspected function, evidence pack, auto-reproduce,
    write repro script, and set confidenceLevel + evidenceStrength.
    """
    by_id = _records_by_id(index)
    dest = Path(evidence_dir) if evidence_dir else None
    if dest:
        dest.mkdir(parents=True, exist_ok=True)

    for finding in findings:
        if not finding.suspected_function:
            finding.suspected_function = suspected_function_for(finding.detector_id)

        pack = build_evidence_pack(
            finding_evidence=finding.evidence,
            records_by_id=by_id,
            suspected_function=finding.suspected_function,
        )

        if reproduce:
            reproduction = reproduce_finding(finding, index, by_id)
        else:
            reproduction = {
                "status": "skipped",
                "method": "disabled",
                "confirmed": False,
                "attempts": [],
                "logs": ["reproduction disabled"],
            }

        # Merge reproduction logs into pack
        for line in reproduction.get("logs") or []:
            pack.logs.append({"source": "reproduction", "message": str(line)})

        if dest is not None:
            script_path = write_repro_script(finding, pack, reproduction, dest)
            pack.repro_script_path = str(script_path)
            pack.repro_script = script_path.name
        else:
            pack.repro_script = generate_repro_script(finding, pack, reproduction)

        status = str(reproduction.get("status") or "unknown")
        finding.evidence_pack = pack
        finding.reproduction = reproduction
        finding.confidence_level = calibrate_confidence_level(finding.confidence, reproduction_status=status)
        finding.evidence_strength = score_evidence_strength(pack, reproduction_status=status)

        # Mirror key fields into evidence for KB / older consumers
        finding.evidence = {
            **finding.evidence,
            "pack": {
                "runIds": pack.run_ids,
                "suspectedFunction": pack.suspected_function,
                "reproScriptPath": pack.repro_script_path,
                "inputCount": len(pack.inputs),
                "outputCount": len(pack.outputs),
                "logCount": len(pack.logs),
            },
            "reproductionStatus": status,
            "confidenceLevel": finding.confidence_level,
            "evidenceStrength": finding.evidence_strength,
        }

    return findings
