"""
Engine Lab QA pipeline — one command: simulate → analyze → findings report.

Entry points:
  python -m engine_lab
  python -m engine_lab qa ...
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from engine_lab.analyzer.finding import SEVERITY_ORDER


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _resolve_fixtures(patterns: list[str], root: Path) -> list[str]:
    fixture_paths: list[str] = []
    for pattern in patterns:
        matched = glob.glob(pattern)
        if not matched:
            matched = glob.glob(str(root / pattern))
        fixture_paths.extend(matched)
    return sorted(set(fixture_paths))


def write_findings_by_severity(report: dict[str, Any], out_path: str | Path) -> Path:
    """Write a QA-facing findings report sorted by severity (critical → info)."""
    path = Path(out_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    findings = list(report.get("findings") or [])
    findings.sort(key=lambda f: (SEVERITY_ORDER.get(f.get("severity"), 99), f.get("detectorId") or ""))

    summary = report.get("summary") or {}
    metrics = report.get("metrics") or {}
    lines: list[str] = [
        "# Engine Lab QA — Findings by Severity",
        "",
        f"- Created: `{report.get('createdAt') or _utcnow()}`",
        f"- Source: `{report.get('source')}`",
        f"- Runs: **{metrics.get('runs', 0)}** (ok={metrics.get('ok', 0)})",
        f"- Findings: **{summary.get('findingCount', len(findings))}**",
        f"- Gate fail (≥ high): **{summary.get('gateFail')}**",
        "",
    ]

    by_sev = summary.get("bySeverity") or {}
    if by_sev:
        lines.append("## Severity counts")
        lines.append("")
        for sev in ("critical", "high", "medium", "low", "info"):
            if sev in by_sev:
                lines.append(f"- `{sev}`: {by_sev[sev]}")
        lines.append("")

    by_conf = summary.get("byConfidenceLevel") or {}
    by_ev = summary.get("byEvidenceStrength") or {}
    by_repro = summary.get("reproduction") or {}
    if by_conf or by_ev or by_repro:
        lines.append("## Confidence & Evidence")
        lines.append("")
        if by_conf:
            lines.append("- Confidence: " + ", ".join(f"`{k}`={v}" for k, v in by_conf.items()))
        if by_ev:
            lines.append("- Evidence strength: " + ", ".join(f"`{k}`={v}" for k, v in by_ev.items()))
        if by_repro:
            lines.append("- Reproduction: " + ", ".join(f"`{k}`={v}" for k, v in by_repro.items()))
        lines.append("")

    lines.append("## Findings (ordered by severity)")
    lines.append("")
    if not findings:
        lines.append("_No findings._")
        lines.append("")
    else:
        for i, f in enumerate(findings, start=1):
            lines.append(f"### {i}. [{f.get('severity')}] {f.get('title')}")
            lines.append("")
            lines.append(f"- Detector: `{f.get('detectorId')}`")
            lines.append(f"- Category: `{f.get('category')}`")
            lines.append(
                f"- Confidence: **{f.get('confidenceLevel') or '?'}** ({f.get('confidence')}) · "
                f"Evidence: **{f.get('evidenceStrength') or '?'}**"
            )
            suspect = f.get("suspectedFunction") or ""
            if suspect:
                lines.append(f"- Suspected function: `{suspect}`")
            repro_status = (f.get("reproduction") or {}).get("status")
            if repro_status:
                lines.append(f"- Reproduction: `{repro_status}`")
            if f.get("hypothesis"):
                lines.append(f"- Hypothesis: {f.get('hypothesis')}")
            pack = f.get("evidencePack") or {}
            run_ids = pack.get("runIds") or (f.get("evidence") or {}).get("runIds") or []
            if run_ids:
                shown = ", ".join(f"`{r}`" for r in run_ids[:8])
                extra = f" (+{len(run_ids) - 8})" if len(run_ids) > 8 else ""
                lines.append(f"- Involved runs: {shown}{extra}")
            script = pack.get("reproScriptPath") or ""
            if script:
                lines.append(f"- Repro script: `{script}`")
            nxt = f.get("suggestedNext") or ""
            if nxt:
                lines.append(f"- Next: {nxt}")
            lines.append("")

    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def run_qa_pipeline(
    *,
    out_dir: str | Path = "lab_out/qa",
    fixtures: list[str] | None = None,
    engine: str = "both",
    runs: int = 10,
    seed_base: int = 42,
    formats: list[str] | None = None,
    pretty_each: bool = False,
    lang: str = "it",
    selection: str = "best",
    candidates_top: int = 25,
    occasion: str | None = None,
    kb_path: str | Path | None = None,
    no_kb: bool = False,
    no_reproduce: bool = False,
    gate_severity: str = "high",
    mark_absent_resolved: bool = False,
) -> dict[str, Any]:
    """
    Full QA loop: simulate batch → diagnose (evidence + reproduce) → findings report.
    Does not modify the styling engine.
    """
    root = _repo_root()
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    os.environ.setdefault("ENGINE_LAB_OFFLINE", "1")

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    formats = formats or ["ndjson", "csv"]

    if engine == "both":
        engines: list[str] = ["outfit", "quickpair"]
    else:
        engines = [engine]

    patterns = fixtures or ["fixtures/inventories/*.json"]
    fixture_paths = _resolve_fixtures(patterns, root)
    if not fixture_paths:
        raise FileNotFoundError(f"No fixtures matched {patterns}")

    from engine_lab.simulator.runner import run_batch

    print(f"[engine_lab.qa] simulate → {out} ({runs} runs, engines={engines})")
    sim_summary = run_batch(
        fixtures=fixture_paths,
        engines=engines,  # type: ignore[arg-type]
        runs=max(1, int(runs)),
        seed_base=seed_base,
        out_dir=out,
        formats=formats,
        pretty_each=pretty_each,
        lang=lang,
        occasion=occasion,
        selection=selection,
        candidates_top=candidates_top,
    )

    from engine_lab.analyzer.diagnose import diagnose_batch

    print(f"[engine_lab.qa] analyze → diagnose + evidence")
    report = diagnose_batch(
        out,
        out_dir=out,
        gate_severity=gate_severity,
        kb_path=kb_path,
        no_kb=no_kb,
        mark_absent_resolved=mark_absent_resolved,
        reproduce=not no_reproduce,
    )

    findings_path = write_findings_by_severity(report, out / "findings.md")
    paths = dict(report.get("_paths") or {})
    paths["findings"] = str(findings_path)
    paths["ndjson"] = str(out / "runs.ndjson")
    paths["batchMeta"] = str(out / "batch_meta.json")
    report["_paths"] = paths

    result = {
        "ok": True,
        "createdAt": _utcnow(),
        "outDir": str(out.resolve()),
        "simulation": sim_summary,
        "findingCount": (report.get("summary") or {}).get("findingCount"),
        "bySeverity": (report.get("summary") or {}).get("bySeverity"),
        "byConfidenceLevel": (report.get("summary") or {}).get("byConfidenceLevel"),
        "byEvidenceStrength": (report.get("summary") or {}).get("byEvidenceStrength"),
        "reproduction": (report.get("summary") or {}).get("reproduction"),
        "gateFail": (report.get("summary") or {}).get("gateFail"),
        "paths": paths,
        "findingsMd": str(findings_path),
        "reportJson": paths.get("json"),
        "reportMd": paths.get("md"),
    }
    (out / "qa_summary.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return result


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="python -m engine_lab",
        description="Engine Lab QA: simulate → analyze → findings report (lab infrastructure only)",
    )
    sub = p.add_subparsers(dest="command")

    qa = sub.add_parser("qa", help="Full QA pipeline (default)")
    qa.add_argument("--out", default="lab_out/qa", help="Output directory (default: lab_out/qa)")
    qa.add_argument(
        "--fixtures",
        nargs="+",
        default=["fixtures/inventories/*.json"],
        help="Fixture paths or globs",
    )
    qa.add_argument("--engine", choices=("outfit", "quickpair", "both"), default="both")
    qa.add_argument("--runs", type=int, default=10, help="Total simulation runs (default: 10)")
    qa.add_argument("--seed-base", type=int, default=42)
    qa.add_argument("--formats", default="ndjson,csv", help="Comma-separated: ndjson,csv,json")
    qa.add_argument("--pretty-each", action="store_true")
    qa.add_argument("--candidates-top", type=int, default=25)
    qa.add_argument("--lang", default="it")
    qa.add_argument("--occasion", default="")
    qa.add_argument("--selection", choices=("best", "explore"), default="best")
    qa.add_argument("--kb", default="", help="Knowledge Base path (default: lab_knowledge/kb.json)")
    qa.add_argument("--no-kb", action="store_true", help="Skip Knowledge Base persistence")
    qa.add_argument("--no-reproduce", action="store_true", help="Skip automatic reproduction")
    qa.add_argument(
        "--gate",
        default="high",
        choices=["critical", "high", "medium", "low", "info"],
        help="Minimum severity that sets gateFail (default: high)",
    )
    qa.add_argument("--mark-absent-resolved", action="store_true")
    qa.add_argument("--fail-on-gate", action="store_true", help="Exit 2 when gateFail is true")
    qa.add_argument("--fail-on-new", action="store_true", help="Exit 3 when KB reports new anomalies")
    qa.set_defaults(_qa=True)

    # Keep discoverability for existing entry points
    sub.add_parser("simulator", help="Simulator only (see: python -m engine_lab.simulator)")
    sub.add_parser("analyzer", help="Analyzer only (see: python -m engine_lab.analyzer)")
    sub.add_parser("usersim", help="Virtual-user simulator (see: python -m engine_lab.usersim)")
    sub.add_parser(
        "daily_outfit",
        help="Daily Outfit ritual simulator (see: python -m engine_lab.daily_outfit)",
    )

    sw = sub.add_parser(
        "synthetic",
        help="Synthetic Wardrobes benchmark (outfit/refresh/QuickPair/30-day)",
    )
    sw.add_argument("--out", default="lab_out/synthetic_wardrobes")
    sw.add_argument("--wardrobe", nargs="+", default=None)
    sw.add_argument("--days", type=int, default=30)
    sw.add_argument("--outfit-seeds", type=int, default=20)
    sw.add_argument("--refresh-per-seed", type=int, default=2)
    sw.add_argument("--quickpair-runs", type=int, default=15)
    sw.add_argument("--seed", type=int, default=42)
    sw.add_argument("--write-fixtures-only", action="store_true")
    sw.add_argument("--list", action="store_true")
    sw.set_defaults(_synthetic=True)

    return p


def main(argv: list[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

    argv = list(sys.argv[1:] if argv is None else argv)
    # Default subcommand: qa
    if not argv or argv[0].startswith("-"):
        argv = ["qa", *argv]
    elif argv[0] not in (
        "qa",
        "simulator",
        "analyzer",
        "usersim",
        "synthetic",
        "daily_outfit",
    ):
        argv = ["qa", *argv]

    if argv and argv[0] == "usersim":
        from engine_lab.usersim.cli import main as usersim_main

        return usersim_main(argv[1:])

    if argv and argv[0] == "daily_outfit":
        from engine_lab.daily_outfit.cli import main as daily_outfit_main

        return daily_outfit_main(argv[1:])

    if argv and argv[0] == "synthetic":
        from engine_lab.synthetic_wardrobes.cli import main as sw_main

        return sw_main(argv[1:])

    parser = build_parser()
    args = parser.parse_args(argv)

    if getattr(args, "_synthetic", False) or args.command == "synthetic":
        from engine_lab.synthetic_wardrobes.cli import main as sw_main

        # Re-dispatch with the same flags (parser already consumed argv via set_defaults)
        fwd: list[str] = []
        if args.list:
            fwd.append("--list")
        if args.write_fixtures_only:
            fwd.append("--write-fixtures-only")
        if args.wardrobe:
            fwd.extend(["--wardrobe", *args.wardrobe])
        fwd.extend(
            [
                "--out",
                str(args.out),
                "--days",
                str(args.days),
                "--outfit-seeds",
                str(args.outfit_seeds),
                "--refresh-per-seed",
                str(args.refresh_per_seed),
                "--quickpair-runs",
                str(args.quickpair_runs),
                "--seed",
                str(args.seed),
            ]
        )
        return sw_main(fwd)

    if args.command == "simulator":
        print(
            "Use the simulator entry point:\n"
            "  python -m engine_lab.simulator --engine both --runs 10 --out lab_out/batch\n"
            "Or the full QA pipeline:\n"
            "  python -m engine_lab qa",
            file=sys.stderr,
        )
        return 2
    if args.command == "analyzer":
        print(
            "Use the analyzer entry point:\n"
            "  python -m engine_lab.analyzer diagnose lab_out/qa\n"
            "Or the full QA pipeline:\n"
            "  python -m engine_lab qa",
            file=sys.stderr,
        )
        return 2
    if args.command == "usersim":
        from engine_lab.usersim.cli import main as usersim_main

        return usersim_main([])

    if args.command == "daily_outfit":
        from engine_lab.daily_outfit.cli import main as daily_outfit_main

        return daily_outfit_main([])

    formats = [x.strip() for x in str(args.formats).split(",") if x.strip()]
    try:
        result = run_qa_pipeline(
            out_dir=args.out,
            fixtures=list(args.fixtures),
            engine=args.engine,
            runs=args.runs,
            seed_base=args.seed_base,
            formats=formats,
            pretty_each=bool(args.pretty_each),
            lang=args.lang,
            selection=args.selection,
            candidates_top=args.candidates_top,
            occasion=args.occasion or None,
            kb_path=args.kb or None,
            no_kb=bool(args.no_kb),
            no_reproduce=bool(args.no_reproduce),
            gate_severity=args.gate,
            mark_absent_resolved=bool(args.mark_absent_resolved),
        )
    except FileNotFoundError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1

    print(json.dumps(result, ensure_ascii=False, indent=2))
    print(f"\n[engine_lab.qa] Findings report: {result.get('findingsMd')}")
    print(f"[engine_lab.qa] Full report:     {result.get('reportMd')}")

    if args.fail_on_gate and result.get("gateFail"):
        return 2
    if args.fail_on_new:
        # Reload knowledge counts from report file if present
        report_json = result.get("reportJson")
        if report_json and Path(report_json).exists():
            data = json.loads(Path(report_json).read_text(encoding="utf-8"))
            new_n = ((data.get("summary") or {}).get("knowledge") or {}).get("new", 0)
            if new_n:
                return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
