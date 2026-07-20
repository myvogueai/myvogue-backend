"""Knowledge Base: persistent anomalies across Engine Lab batches."""

from engine_lab.analyzer.knowledge.diff import diff_batches, diff_reports, write_diff
from engine_lab.analyzer.knowledge.identity import anomaly_id_for_finding, compute_identity_key
from engine_lab.analyzer.knowledge.ingest import ingest_findings, make_batch_id
from engine_lab.analyzer.knowledge.store import DEFAULT_KB_PATH, KnowledgeBase, default_kb_path

__all__ = [
    "DEFAULT_KB_PATH",
    "KnowledgeBase",
    "anomaly_id_for_finding",
    "compute_identity_key",
    "default_kb_path",
    "diff_batches",
    "diff_reports",
    "ingest_findings",
    "make_batch_id",
    "write_diff",
]
