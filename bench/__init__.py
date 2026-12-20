"""Locked 4-Act Cross-Task Transfer Benchmark & Playwright Visual Oracle."""

from .oracle_grader import OracleResult, compute_lock_hashes, grade_workspace, verify_lock_manifest

__all__ = [
    "OracleResult",
    "compute_lock_hashes",
    "verify_lock_manifest",
    "grade_workspace",
]
