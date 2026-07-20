"""
Virtual-user simulator for Engine Lab.

Evidence-driven: satisfaction / trust / engagement / frustration / churn risk
are derived only from observable simulation events (never arbitrary mood walks).
"""

from __future__ import annotations

__all__ = ["run_usersim"]


def run_usersim(*args, **kwargs):
    from engine_lab.usersim.runner import run_usersim as _run

    return _run(*args, **kwargs)
