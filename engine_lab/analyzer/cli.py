"""CLI for Engine Lab analyzer: summary | diagnose | kb."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def _cmd_summary(args: argparse.Namespace) -> int:
    from engine_lab.analyzer.summary import iter_ndjson, summarize_runs

    summary = summarize_runs(iter_ndjson(args.ndjson))
    text = json.dumps(summary, ensure_ascii=False, indent=2)
    print(text)
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text + "\n", encoding="utf-8")
    return 0


def _cmd_diagnose(args: argparse.Namespace) -> int:
    from engine_lab.analyzer.diagnose import diagnose_batch

    report = diagnose_batch(
        args.batch,
        out_dir=args.out or None,
        gate_severity=args.gate,
        kb_path=args.kb or None,
        no_kb=bool(args.no_kb),
        mark_absent_resolved=bool(args.mark_absent_resolved),
        reproduce=not bool(args.no_reproduce),
    )
    paths = report.get("_paths") or {}
    summary = report.get("summary") or {}
    k_full = report.get("knowledge") or {}
    k_sum = summary.get("knowledge") or {}
    new_n = k_sum.get("new", (k_full.get("counts") or {}).get("new", 0))
    known_n = k_sum.get("known", (k_full.get("counts") or {}).get("known", 0))
    absent_n = k_sum.get("absent", (k_full.get("counts") or {}).get("absent", 0))
    print(
        json.dumps(
            {
                "source": report.get("source"),
                "reportJson": paths.get("json"),
                "reportMd": paths.get("md"),
                "diffJson": paths.get("diff"),
                "evidenceDir": paths.get("evidence"),
                "kbPath": paths.get("kb") or k_full.get("kbPath"),
                "findingCount": summary.get("findingCount"),
                "bySeverity": summary.get("bySeverity"),
                "byConfidenceLevel": summary.get("byConfidenceLevel"),
                "byEvidenceStrength": summary.get("byEvidenceStrength"),
                "reproduction": summary.get("reproduction"),
                "gateFail": summary.get("gateFail"),
                "knowledge": {
                    "batchId": k_sum.get("batchId") or k_full.get("batchId"),
                    "new": new_n,
                    "known": known_n,
                    "absent": absent_n,
                },
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    if args.fail_on_gate and summary.get("gateFail"):
        return 2
    if args.fail_on_new and new_n:
        return 3
    return 0


def _cmd_kb_list(args: argparse.Namespace) -> int:
    from engine_lab.analyzer.knowledge.store import KnowledgeBase

    kb = KnowledgeBase(args.kb or None)
    rows = kb.list_anomalies(status=args.status or None, detector_id=args.detector or None)
    out = [
        {
            "id": a.get("id"),
            "status": a.get("status"),
            "severity": a.get("severity"),
            "detectorId": a.get("detectorId"),
            "title": a.get("title"),
            "occurrenceCount": a.get("occurrenceCount"),
            "firstSeenAt": a.get("firstSeenAt"),
            "lastSeenAt": a.get("lastSeenAt"),
            "lastSeenBatchId": a.get("lastSeenBatchId"),
        }
        for a in rows
    ]
    print(json.dumps({"kbPath": str(kb.path), "count": len(out), "anomalies": out}, ensure_ascii=False, indent=2))
    return 0


def _cmd_kb_show(args: argparse.Namespace) -> int:
    from engine_lab.analyzer.knowledge.store import KnowledgeBase

    kb = KnowledgeBase(args.kb or None)
    anom = kb.get(args.id)
    if not anom:
        print(json.dumps({"error": "not_found", "id": args.id}, ensure_ascii=False))
        return 1
    print(json.dumps(anom, ensure_ascii=False, indent=2))
    return 0


def _cmd_kb_status(args: argparse.Namespace) -> int:
    from engine_lab.analyzer.knowledge.store import KnowledgeBase

    kb = KnowledgeBase(args.kb or None)
    anom = kb.set_status(args.id, args.status, note=args.note or "")
    print(json.dumps({"id": anom.get("id"), "status": anom.get("status")}, ensure_ascii=False, indent=2))
    return 0


def _cmd_kb_diff(args: argparse.Namespace) -> int:
    from engine_lab.analyzer.knowledge.diff import diff_batches, diff_reports, write_diff
    from engine_lab.analyzer.knowledge.store import KnowledgeBase

    if args.report_a and args.report_b:
        result = diff_reports(args.report_a, args.report_b)
    elif args.batch_a and args.batch_b:
        kb = KnowledgeBase(args.kb or None)
        result = diff_batches(kb, args.batch_a, args.batch_b)
    else:
        print(
            json.dumps(
                {"error": "Provide --report-a/--report-b or --batch-a/--batch-b"},
                ensure_ascii=False,
            )
        )
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if args.out:
        write_diff(result, args.out)
    return 0


def _cmd_kb_batches(args: argparse.Namespace) -> int:
    from engine_lab.analyzer.knowledge.store import KnowledgeBase

    kb = KnowledgeBase(args.kb or None)
    batches = sorted(kb.batches.values(), key=lambda b: b.get("diagnosedAt") or "", reverse=True)
    slim = [
        {
            "batchId": b.get("batchId"),
            "diagnosedAt": b.get("diagnosedAt"),
            "source": b.get("source"),
            "new": len(b.get("newIds") or []),
            "known": len(b.get("knownIds") or []),
            "absent": len(b.get("absentIds") or []),
            "anomalies": len(b.get("anomalyIds") or []),
        }
        for b in batches
    ]
    print(json.dumps({"kbPath": str(kb.path), "batches": slim}, ensure_ascii=False, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Engine Lab analyzer")
    sub = p.add_subparsers(dest="command")

    s = sub.add_parser("summary", help="Aggregate metrics from runs.ndjson")
    s.add_argument("ndjson", help="Path to runs.ndjson")
    s.add_argument("--out", default="", help="Optional JSON output path")
    s.set_defaults(func=_cmd_summary)

    d = sub.add_parser("diagnose", help="Diagnose + auto-reproduce + Knowledge Base ingest")
    d.add_argument("batch", help="Batch directory (with runs.ndjson) or path to runs.ndjson")
    d.add_argument(
        "--out",
        default="",
        help="Output directory for report.json / report.md / diff.json / evidence/",
    )
    d.add_argument("--kb", default="", help="Knowledge Base path (default: lab_knowledge/kb.json)")
    d.add_argument("--no-kb", action="store_true", help="Skip Knowledge Base persistence")
    d.add_argument(
        "--no-reproduce",
        action="store_true",
        help="Skip automatic reproduction (still builds evidence packs + scripts)",
    )
    d.add_argument(
        "--mark-absent-resolved",
        action="store_true",
        help="Mark open KB anomalies absent from this batch as resolved",
    )
    d.add_argument(
        "--gate",
        default="high",
        choices=["critical", "high", "medium", "low", "info"],
        help="Minimum severity that sets gateFail (default: high)",
    )
    d.add_argument("--fail-on-gate", action="store_true", help="Exit 2 when gateFail is true")
    d.add_argument("--fail-on-new", action="store_true", help="Exit 3 when knowledge reports new anomalies")
    d.set_defaults(func=_cmd_diagnose)

    kb = sub.add_parser("kb", help="Knowledge Base queries")
    kb_sub = kb.add_subparsers(dest="kb_command")

    kbl = kb_sub.add_parser("list", help="List anomalies")
    kbl.add_argument("--kb", default="", help="KB path")
    kbl.add_argument("--status", default="", help="Filter status (open|resolved|accepted|muted)")
    kbl.add_argument("--detector", default="", help="Filter detectorId")
    kbl.set_defaults(func=_cmd_kb_list)

    kbs = kb_sub.add_parser("show", help="Show one anomaly")
    kbs.add_argument("id", help="KB anomaly id (KB-...)")
    kbs.add_argument("--kb", default="", help="KB path")
    kbs.set_defaults(func=_cmd_kb_show)

    kbst = kb_sub.add_parser("status", help="Set anomaly status")
    kbst.add_argument("id", help="KB anomaly id")
    kbst.add_argument("status", choices=["open", "resolved", "accepted", "muted"])
    kbst.add_argument("--note", default="", help="Optional note")
    kbst.add_argument("--kb", default="", help="KB path")
    kbst.set_defaults(func=_cmd_kb_status)

    kbd = kb_sub.add_parser("diff", help="Diff two batches or two report.json files")
    kbd.add_argument("--kb", default="", help="KB path (for batch ids)")
    kbd.add_argument("--batch-a", default="", help="First batchId")
    kbd.add_argument("--batch-b", default="", help="Second batchId")
    kbd.add_argument("--report-a", default="", help="First report.json")
    kbd.add_argument("--report-b", default="", help="Second report.json")
    kbd.add_argument("--out", default="", help="Optional diff JSON path")
    kbd.set_defaults(func=_cmd_kb_diff)

    kbb = kb_sub.add_parser("batches", help="List ingested batches")
    kbb.add_argument("--kb", default="", help="KB path")
    kbb.set_defaults(func=_cmd_kb_batches)

    return p


def main(argv: list[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and not argv[0].startswith("-") and argv[0] not in ("summary", "diagnose", "kb"):
        argv = ["summary", *argv]

    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "command", None):
        parser.print_help()
        return 1
    if args.command == "kb" and not getattr(args, "kb_command", None):
        parser.parse_args(["kb", "--help"])
        return 1
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
