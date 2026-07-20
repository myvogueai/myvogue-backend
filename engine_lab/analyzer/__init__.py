"""Analyzer package — consume lab exports; no generation, no UI."""

from engine_lab.analyzer.diagnose import diagnose_batch
from engine_lab.analyzer.finding import ANALYZE_SCHEMA_VERSION, Finding
from engine_lab.analyzer.knowledge import KnowledgeBase, default_kb_path

__all__ = [
    "ANALYZE_SCHEMA_VERSION",
    "Finding",
    "KnowledgeBase",
    "default_kb_path",
    "diagnose_batch",
]
