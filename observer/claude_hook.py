#!/usr/bin/env python3
"""Fail-open (<20ms) Claude Code / Codex / Antigravity hook script.

Reads hook event JSON from stdin, writes an incremental record into SQLite observer_queue
(or a fast spool JSONL if DB is locked), and ALWAYS exits 0 so it never blocks the user's IDE.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def handle_hook_payload(payload: dict, source_tool: str = "claude_code") -> bool:
    from core.config import load_config, resolve_path
    from memory.db import MemoryDB
    from observer.ingest import ingest_session

    cfg = load_config()
    db = MemoryDB(
        resolve_path(cfg, cfg["memory"]["db_path"]),
        skills_dir=resolve_path(cfg, cfg["memory"]["skills_dir"]),
    )
    prompt = str(payload.get("prompt") or payload.get("task") or "Captured IDE session")
    domain = str(payload.get("domain") or "html5-game")
    label = str(payload.get("task_label") or payload.get("session_id") or f"{source_tool}_session")
    trace = payload.get("trace") or payload.get("messages") or {"event": payload.get("hook_event_name", "Stop")}
    diff = str(payload.get("diff") or payload.get("transcript_path") or "")
    signal = str(payload.get("verification_signal") or "hook_stop")
    ingest_session(
        db=db,
        source_tool=source_tool,
        task_label=label,
        domain=domain,
        prompt_text=prompt,
        reasoning_trace=trace,
        final_diff_payload=diff,
        verification_signal=signal,
        failed_attempts=payload.get("failed_attempts"),
    )
    return True


def main() -> None:
    try:
        source = sys.argv[1] if len(sys.argv) > 1 else "claude_code"
        raw = sys.stdin.read().strip()
        if not raw:
            return
        payload = json.loads(raw)
        handle_hook_payload(payload, source_tool=source)
    except Exception:
        # Fail-open contract: never block or crash the host coding agent
        pass


if __name__ == "__main__":
    main()
