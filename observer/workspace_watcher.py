#!/usr/bin/env python3
"""Tool-agnostic workspace watcher capturing verified git commits & passing runs from any IDE."""

from __future__ import annotations

import subprocess
import time
from pathlib import Path

from memory.db import MemoryDB
from observer.ingest import ingest_session


class WorkspaceWatcher:
    """Watches a target git workspace for new commits and enqueues diffs into observer_queue."""

    def __init__(self, target_repo: str | Path, db: MemoryDB, domain: str = "html5-game"):
        self.target_repo = Path(target_repo).resolve()
        self.db = db
        self.domain = domain
        self._last_sha = self._head_sha()

    def _head_sha(self) -> str:
        res = subprocess.run(
            ["git", "-C", str(self.target_repo), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            check=False,
        )
        return res.stdout.strip() if res.returncode == 0 else ""

    def poll_once(self) -> int | None:
        sha = self._head_sha()
        if not sha or sha == self._last_sha:
            return None
        msg = subprocess.run(
            ["git", "-C", str(self.target_repo), "log", "-1", "--pretty=%B"],
            capture_output=True,
            text=True,
            check=False,
        ).stdout.strip()
        diff = subprocess.run(
            ["git", "-C", str(self.target_repo), "show", "--stat", "--patch", sha],
            capture_output=True,
            text=True,
            check=False,
        ).stdout[:12000]
        self._last_sha = sha
        return ingest_session(
            db=self.db,
            source_tool="workspace_watcher",
            task_label=f"commit_{sha[:8]}",
            domain=self.domain,
            prompt_text=msg or f"Git commit {sha[:8]}",
            reasoning_trace={"commit_sha": sha, "commit_message": msg},
            final_diff_payload=diff,
            verification_signal="git_commit",
        )

    def watch_loop(self, interval_s: float = 3.0) -> None:
        print(f"Watching {self.target_repo} for verified commits (Ctrl+C to stop)...")
        try:
            while True:
                obs_id = self.poll_once()
                if obs_id is not None:
                    print(f"[shadowbox watcher] Captured commit -> observer_queue #{obs_id}")
                time.sleep(interval_s)
        except KeyboardInterrupt:
            pass
