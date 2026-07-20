"""
Engine Lab A/B experiment bench — one factor at a time, no permanent engine fixes.

Patches are applied only inside a context manager for the duration of a usersim run.
"""

from __future__ import annotations

from engine_lab.experiments.battery import EXPERIMENT_IDS, run_experiment_battery

__all__ = ["EXPERIMENT_IDS", "run_experiment_battery"]
