"""Typed SQLite WAL + FTS5 repository for Shadowbox Dual-Stream XSkill memory."""

from __future__ import annotations

import json
import re
import sqlite3
import subprocess
from pathlib import Path
from typing import Any

SCHEMA_PATH = Path(__file__).parent / "schema.sql"


def sanitize_fts_query(raw: str) -> str:
    """Convert arbitrary text or error logs into a safe FTS5 OR-token query."""
    tokens = re.findall(r"[A-Za-z0-9_]{2,}", raw or "")
    seen: list[str] = []
    for tok in tokens:
        low = tok.lower()
        if low not in seen:
            seen.append(low)
        if len(seen) >= 12:
            break
    if not seen:
        return ""
    return " OR ".join(f'"{t}"' for t in seen)


def enforce_word_cap(text: str, max_words: int = 45, max_chars: int = 320) -> str:
    """Trim tactical experience rule strictly to <= max_words and <= max_chars."""
    words = (text or "").strip().split()
    if len(words) > max_words:
        words = words[:max_words]
    clipped = " ".join(words)
    if len(clipped) > max_chars:
        clipped = clipped[: max_chars - 1].rstrip() + "…"
    return clipped


class MemoryDB:
    """Thread-safe WAL SQLite repository managing all 9 XSkill tables + FTS5."""

    def __init__(self, db_path: str | Path, skills_dir: str | Path | None = None):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.skills_dir = Path(skills_dir) if skills_dir else self.db_path.parent / "skills"
        self.skills_dir.mkdir(parents=True, exist_ok=True)
        self._init_db()
        self._ensure_skills_git()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    def _init_db(self) -> None:
        ddl = SCHEMA_PATH.read_text(encoding="utf-8")
        with self._connect() as conn:
            conn.executescript(ddl)

    def _ensure_skills_git(self) -> None:
        if not (self.skills_dir / ".git").exists():
            subprocess.run(["git", "-C", str(self.skills_dir), "init", "-q"], check=False)
            subprocess.run(
                ["git", "-C", str(self.skills_dir), "config", "user.name", "Shadowbox Skills"],
                check=False,
            )
            subprocess.run(
                ["git", "-C", str(self.skills_dir), "config", "user.email", "skills@shadowbox.local"],
                check=False,
            )

    def commit_skill_snapshot(self, skill_id: str, message: str) -> str:
        """Commit skill directory changes into local skills git repo and return SHA."""
        subprocess.run(["git", "-C", str(self.skills_dir), "add", "-A"], check=False)
        res = subprocess.run(
            ["git", "-C", str(self.skills_dir), "commit", "-m", f"[{skill_id}] {message}"],
            capture_output=True,
            text=True,
            check=False,
        )
        sha = subprocess.run(
            ["git", "-C", str(self.skills_dir), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            check=False,
        )
        if sha.returncode == 0 and sha.stdout.strip():
            return sha.stdout.strip()
        return "uncommitted" if res.returncode != 0 else "initial"

    # ---- Tasks & Checkpoints ----

    def create_task(
        self,
        task_id: str,
        prompt: str,
        workspace_path: str,
        domain: str = "general",
        status: str = "pending",
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO tasks (id, prompt, domain, status, workspace_path)
                VALUES (?, ?, ?, ?, ?)
                """,
                (task_id, prompt, domain, status, workspace_path),
            )

    def update_task(self, task_id: str, **fields: Any) -> None:
        allowed = {
            "status",
            "retry_count",
            "escalated",
            "tokens_in",
            "tokens_out",
            "visual_frames_used",
            "duration_ms",
            "peak_ram_mb",
            "oracle_score",
            "user_rating",
        }
        updates = {k: v for k, v in fields.items() if k in allowed}
        if not updates:
            return
        set_clause = ", ".join(f"{k} = ?" for k in updates) + ", updated_at = CURRENT_TIMESTAMP"
        values = list(updates.values()) + [task_id]
        with self._connect() as conn:
            conn.execute(f"UPDATE tasks SET {set_clause} WHERE id = ?", values)

    def get_task(self, task_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
            return dict(row) if row else None

    def list_tasks(self, limit: int = 30) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM tasks ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
            return [dict(r) for r in rows]

    def save_checkpoint(
        self,
        task_id: str,
        step_index: int,
        plan: dict[str, Any] | list[Any],
        compacted_history: list[dict[str, Any]],
        workspace_git_sha: str | None = None,
    ) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO checkpoints (task_id, step_index, plan_json, compacted_history_json, workspace_git_sha)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    task_id,
                    step_index,
                    json.dumps(plan, ensure_ascii=False),
                    json.dumps(compacted_history, ensure_ascii=False),
                    workspace_git_sha,
                ),
            )
            return int(cur.lastrowid)

    def get_latest_checkpoint(self, task_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM checkpoints WHERE task_id = ? ORDER BY step_index DESC, id DESC LIMIT 1",
                (task_id,),
            ).fetchone()
            if not row:
                return None
            out = dict(row)
            out["plan"] = json.loads(out["plan_json"])
            out["compacted_history"] = json.loads(out["compacted_history_json"])
            return out

    # ---- Stream A: Procedural Skills ----

    def upsert_skill(
        self,
        skill_id: str,
        name: str,
        domain: str,
        trigger_summary: str,
        tags: str,
        folder_path: str,
        visual_check_hint: str | None = None,
        security_scan_passed: int = 1,
        validation_delta: float = 0.0,
        status: str = "probation",
        changelog: str = "Initial skill version",
        regression_pass_rate: float | None = None,
    ) -> int:
        trigger_clipped = trigger_summary.strip()[:180]
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT active_version FROM skills WHERE skill_id = ?", (skill_id,)
            ).fetchone()
            if existing:
                next_ver = int(existing["active_version"]) + 1
                conn.execute(
                    """
                    UPDATE skills SET
                        name = ?, domain = ?, trigger_summary = ?, visual_check_hint = ?,
                        tags = ?, active_version = ?, folder_path = ?,
                        security_scan_passed = ?, validation_delta = ?, status = ?,
                        usage_count = 0, success_count = 0, failure_count = 0, net_value_score = 0.70,
                        last_used_at = CURRENT_TIMESTAMP
                    WHERE skill_id = ?
                    """,
                    (
                        name,
                        domain,
                        trigger_clipped,
                        visual_check_hint,
                        tags,
                        next_ver,
                        folder_path,
                        security_scan_passed,
                        validation_delta,
                        status,
                        skill_id,
                    ),
                )
            else:
                next_ver = 1
                conn.execute(
                    """
                    INSERT INTO skills (
                        skill_id, name, domain, trigger_summary, visual_check_hint,
                        tags, active_version, folder_path, security_scan_passed,
                        validation_delta, status
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        skill_id,
                        name,
                        domain,
                        trigger_clipped,
                        visual_check_hint,
                        tags,
                        next_ver,
                        folder_path,
                        security_scan_passed,
                        validation_delta,
                        status,
                    ),
                )
            sha = self.commit_skill_snapshot(skill_id, f"v{next_ver}: {changelog}")
            conn.execute(
                """
                INSERT INTO skill_versions (skill_id, version, git_commit_sha, changelog, regression_pass_rate)
                VALUES (?, ?, ?, ?, ?)
                """,
                (skill_id, next_ver, sha, changelog, regression_pass_rate),
            )
            return next_ver

    def get_skill(self, skill_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM skills WHERE skill_id = ?", (skill_id,)).fetchone()
            return dict(row) if row else None

    def list_skills(self, statuses: tuple[str, ...] | None = None) -> list[dict[str, Any]]:
        with self._connect() as conn:
            if statuses:
                placeholders = ",".join("?" for _ in statuses)
                rows = conn.execute(
                    f"SELECT * FROM skills WHERE status IN ({placeholders}) ORDER BY net_value_score DESC, usage_count DESC",
                    statuses,
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM skills ORDER BY net_value_score DESC, usage_count DESC"
                ).fetchall()
            return [dict(r) for r in rows]

    def search_skills(
        self, query: str, domain: str | None = None, limit: int = 5
    ) -> list[dict[str, Any]]:
        fts = sanitize_fts_query(query)
        with self._connect() as conn:
            rows: list[sqlite3.Row] = []
            if fts:
                sql = """
                    SELECT s.*, bm25(skills_fts) AS rank_score
                    FROM skills_fts f
                    JOIN skills s ON s.rowid = f.rowid
                    WHERE skills_fts MATCH ?
                      AND s.status IN ('active', 'probation')
                      AND s.security_scan_passed = 1
                """
                params: list[Any] = [fts]
                if domain and domain != "general":
                    sql += " AND (s.domain = ? OR s.domain = 'general')"
                    params.append(domain)
                sql += " ORDER BY s.net_value_score DESC, rank_score ASC LIMIT ?"
                params.append(limit)
                rows = conn.execute(sql, params).fetchall()
            if not rows:
                sql = """
                    SELECT * FROM skills
                    WHERE status IN ('active', 'probation') AND security_scan_passed = 1
                """
                params = []
                if domain and domain != "general":
                    sql += " AND (domain = ? OR domain = 'general')"
                    params.append(domain)
                sql += " ORDER BY net_value_score DESC, usage_count DESC LIMIT ?"
                params.append(limit)
                rows = conn.execute(sql, params).fetchall()
            return [dict(r) for r in rows]

    def record_skill_outcome(self, skill_id: str, success: bool) -> None:
        with self._connect() as conn:
            if success:
                conn.execute(
                    """
                    UPDATE skills
                    SET usage_count = usage_count + 1,
                        success_count = success_count + 1,
                        status = CASE WHEN status = 'probation' THEN 'active' ELSE status END,
                        last_used_at = CURRENT_TIMESTAMP
                    WHERE skill_id = ?
                    """,
                    (skill_id,),
                )
            else:
                conn.execute(
                    """
                    UPDATE skills
                    SET usage_count = usage_count + 1,
                        failure_count = failure_count + 1,
                        last_used_at = CURRENT_TIMESTAMP
                    WHERE skill_id = ?
                    """,
                    (skill_id,),
                )

    def get_skill_versions(self, skill_id: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM skill_versions WHERE skill_id = ? ORDER BY version DESC",
                (skill_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    # ---- Stream B: Word-Capped Action-Level Experiences ----

    def add_experience(
        self,
        category: str,
        trigger_context: str,
        action_rule: str,
        source: str,
        domain: str = "general",
        why_rationale: str | None = None,
        status: str = "active",
    ) -> int:
        trig = trigger_context.strip()[:160]
        rule = enforce_word_cap(action_rule, max_words=45, max_chars=320)
        why = (why_rationale.strip()[:240]) if why_rationale else None
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO experiences (category, domain, trigger_context, action_rule, why_rationale, source, status)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (category, domain, trig, rule, why, source, status),
            )
            return int(cur.lastrowid)

    def search_experiences(
        self, query: str, domain: str | None = None, limit: int = 8
    ) -> list[dict[str, Any]]:
        fts = sanitize_fts_query(query)
        with self._connect() as conn:
            rows: list[sqlite3.Row] = []
            if fts:
                sql = """
                    SELECT e.*, bm25(experiences_fts) AS rank_score
                    FROM experiences_fts f
                    JOIN experiences e ON e.rowid = f.rowid
                    WHERE experiences_fts MATCH ?
                      AND e.status = 'active'
                """
                params: list[Any] = [fts]
                if domain and domain != "general":
                    sql += " AND (e.domain = ? OR e.domain = 'general')"
                    params.append(domain)
                sql += " ORDER BY e.net_value_score DESC, rank_score ASC LIMIT ?"
                params.append(limit)
                rows = conn.execute(sql, params).fetchall()
            if not rows:
                sql = "SELECT * FROM experiences WHERE status = 'active'"
                params = []
                if domain and domain != "general":
                    sql += " AND (domain = ? OR domain = 'general')"
                    params.append(domain)
                sql += " ORDER BY net_value_score DESC, usage_count DESC LIMIT ?"
                params.append(limit)
                rows = conn.execute(sql, params).fetchall()
            return [dict(r) for r in rows]

    def list_experiences(self, status: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        with self._connect() as conn:
            if status:
                rows = conn.execute(
                    "SELECT * FROM experiences WHERE status = ? ORDER BY net_value_score DESC LIMIT ?",
                    (status, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM experiences ORDER BY net_value_score DESC LIMIT ?",
                    (limit,),
                ).fetchall()
            return [dict(r) for r in rows]

    def record_experience_outcome(self, exp_id: int, success: bool) -> None:
        with self._connect() as conn:
            if success:
                conn.execute(
                    """
                    UPDATE experiences
                    SET usage_count = usage_count + 1,
                        success_count = success_count + 1,
                        last_used_at = CURRENT_TIMESTAMP
                    WHERE id = ?
                    """,
                    (exp_id,),
                )
            else:
                conn.execute(
                    """
                    UPDATE experiences
                    SET usage_count = usage_count + 1,
                        failure_count = failure_count + 1,
                        last_used_at = CURRENT_TIMESTAMP
                    WHERE id = ?
                    """,
                    (exp_id,),
                )

    # ---- Observer Queue ----

    def enqueue_observation(
        self,
        source_tool: str,
        task_label: str,
        domain: str,
        prompt_text: str,
        reasoning_trace: Any,
        final_diff_payload: str,
        verification_signal: str,
        failed_attempts: Any = None,
    ) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO observer_queue (
                    source_tool, task_label, domain, prompt_text,
                    reasoning_trace_json, final_diff_payload,
                    failed_attempts_json, verification_signal
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    source_tool,
                    task_label,
                    domain,
                    prompt_text,
                    json.dumps(reasoning_trace, ensure_ascii=False),
                    final_diff_payload,
                    json.dumps(failed_attempts, ensure_ascii=False) if failed_attempts is not None else None,
                    verification_signal,
                ),
            )
            return int(cur.lastrowid)

    def fetch_unprocessed_observations(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM observer_queue WHERE processed = 0 ORDER BY created_at ASC LIMIT ?",
                (limit,),
            ).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["reasoning_trace"] = json.loads(d["reasoning_trace_json"])
                d["failed_attempts"] = (
                    json.loads(d["failed_attempts_json"]) if d["failed_attempts_json"] else []
                )
                out.append(d)
            return out

    def mark_observation_processed(self, obs_id: int, status_code: int = 1) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE observer_queue SET processed = ? WHERE id = ?",
                (status_code, obs_id),
            )

    def shred_processed_observations(self) -> int:
        """Distill & Shred: remove processed raw queue rows and compact DB."""
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM observer_queue WHERE processed IN (1, -1)")
            deleted = cur.rowcount
        with self._connect() as conn:
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")
        return deleted

    # ---- Training Traces & Benchmark Runs ----

    def add_training_trace(
        self,
        domain: str,
        trace_kind: str,
        payload: dict[str, Any],
        reward_score: float = 1.0,
        exported_batch: str | None = None,
    ) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO training_traces (domain, trace_kind, payload_jsonl, reward_score, exported_batch)
                VALUES (?, ?, ?, ?, ?)
                """,
                (domain, trace_kind, json.dumps(payload, ensure_ascii=False), reward_score, exported_batch),
            )
            return int(cur.lastrowid)

    def list_training_traces(self, unexported_only: bool = False) -> list[dict[str, Any]]:
        with self._connect() as conn:
            if unexported_only:
                rows = conn.execute(
                    "SELECT * FROM training_traces WHERE exported_batch IS NULL ORDER BY id ASC"
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM training_traces ORDER BY id ASC").fetchall()
            return [dict(r) for r in rows]

    def mark_traces_exported(self, trace_ids: list[int], batch_name: str) -> None:
        if not trace_ids:
            return
        placeholders = ",".join("?" for _ in trace_ids)
        with self._connect() as conn:
            conn.execute(
                f"UPDATE training_traces SET exported_batch = ? WHERE id IN ({placeholders})",
                [batch_name, *trace_ids],
            )

    def record_benchmark_run(
        self,
        run_label: str,
        model_name: str,
        trials_total: int,
        trials_passed: int,
        avg_oracle_score: float,
        avg_tokens_out: float,
        avg_duration_ms: float,
        peak_ram_mb: float,
        adapter_name: str | None = None,
        retention_pass_rate: float | None = None,
    ) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO benchmark_runs (
                    run_label, model_name, adapter_name, trials_total, trials_passed,
                    avg_oracle_score, avg_tokens_out, avg_duration_ms, peak_ram_mb,
                    retention_pass_rate
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_label,
                    model_name,
                    adapter_name,
                    trials_total,
                    trials_passed,
                    avg_oracle_score,
                    avg_tokens_out,
                    avg_duration_ms,
                    peak_ram_mb,
                    retention_pass_rate,
                ),
            )
            return int(cur.lastrowid)

    def list_benchmark_runs(self, limit: int = 30) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM benchmark_runs ORDER BY created_at ASC LIMIT ?", (limit,)
            ).fetchall()
            return [dict(r) for r in rows]

    def summary_counts(self) -> dict[str, int]:
        with self._connect() as conn:
            return {
                "tasks": conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0],
                "skills_active": conn.execute(
                    "SELECT COUNT(*) FROM skills WHERE status IN ('active', 'probation')"
                ).fetchone()[0],
                "experiences_active": conn.execute(
                    "SELECT COUNT(*) FROM experiences WHERE status = 'active'"
                ).fetchone()[0],
                "queue_pending": conn.execute(
                    "SELECT COUNT(*) FROM observer_queue WHERE processed = 0"
                ).fetchone()[0],
                "training_traces": conn.execute("SELECT COUNT(*) FROM training_traces").fetchone()[0],
                "benchmark_runs": conn.execute("SELECT COUNT(*) FROM benchmark_runs").fetchone()[0],
            }
