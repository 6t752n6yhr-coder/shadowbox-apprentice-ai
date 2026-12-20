"""Normalizes captured cloud-agent sessions (reasoning + tool sequence + diffs + error recoveries) into observer_queue."""

from __future__ import annotations

from typing import Any

from core.scrubber import scrub_payload, scrub_text
from memory.db import MemoryDB


def ingest_session(
    db: MemoryDB,
    source_tool: str,
    task_label: str,
    domain: str,
    prompt_text: str,
    reasoning_trace: dict[str, Any] | list[Any],
    final_diff_payload: str,
    verification_signal: str = "oracle_passed",
    failed_attempts: list[dict[str, Any]] | None = None,
    workspace_files: dict[str, str] | None = None,
) -> int:
    """Scrub secrets/paths and persist a verified frontier session into observer_queue."""
    clean_prompt = scrub_text(prompt_text)
    clean_trace = scrub_payload(reasoning_trace)
    if workspace_files and isinstance(clean_trace, dict):
        clean_trace = dict(clean_trace)
        clean_trace["workspace_files"] = {
            str(rel): scrub_text(content) for rel, content in workspace_files.items()
        }
    clean_diff = scrub_text(final_diff_payload)
    clean_failed = scrub_payload(failed_attempts) if failed_attempts else None
    return db.enqueue_observation(
        source_tool=source_tool,
        task_label=task_label,
        domain=domain,
        prompt_text=clean_prompt,
        reasoning_trace=clean_trace,
        final_diff_payload=clean_diff,
        verification_signal=verification_signal,
        failed_attempts=clean_failed,
    )
