"""Anti-Bloat Garbage Collector: Laplace net_value decay, Git rollback, Distill & Shred, 500 MB cap."""

from __future__ import annotations

import math
import subprocess
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from memory.db import MemoryDB


def compute_net_value(
    success_count: int,
    failure_count: int,
    usage_count: int,
    days_since_last_used: float,
    recency_lambda: float = 0.015,
) -> tuple[float, float]:
    """Exact Prompt 2.0 Section 8 Laplace-smoothed net_value_score math."""
    success_rate = (success_count + 1.0) / (success_count + failure_count + 2.0)
    recency_decay = math.exp(-recency_lambda * max(0.0, days_since_last_used))
    usage_factor = min(1.0, max(0, usage_count) / 10.0)
    net_value = 0.55 * success_rate + 0.25 * recency_decay + 0.20 * usage_factor
    return round(net_value, 4), round(success_rate, 4)


def _days_since(ts_str: str | None) -> float:
    if not ts_str:
        return 0.0
    try:
        dt = datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        delta = datetime.now(timezone.utc) - dt
        return max(0.0, delta.total_seconds() / 86400.0)
    except Exception:
        return 0.0


def _dir_size_mb(path: Path) -> float:
    if not path.exists():
        return 0.0
    total = sum(p.stat().st_size for p in path.rglob("*") if p.is_file())
    return round(total / (1024 * 1024), 3)


@dataclass
class GCReport:
    skills_updated: int = 0
    skills_demoted: list[str] = field(default_factory=list)
    skills_archived: list[str] = field(default_factory=list)
    skills_rolled_back: list[str] = field(default_factory=list)
    experiences_updated: int = 0
    experiences_pruned: int = 0
    experiences_deduped: int = 0
    queue_rows_shredded: int = 0
    scratch_files_shredded: int = 0
    memory_disk_mb: float = 0.0
    under_disk_cap: bool = True


class MemoryGarbageCollector:
    """Enforces Law #5 (O(1) RAM, <500 MB disk cap, decay, deduplication, and git rollback)."""

    def __init__(self, db: MemoryDB, disk_cap_mb: float = 500.0, workspaces_root: Path | None = None):
        self.db = db
        self.disk_cap_mb = disk_cap_mb
        self.workspaces_root = workspaces_root

    def _rollback_skill_if_possible(self, skill_id: str) -> bool:
        versions = self.db.get_skill_versions(skill_id)
        if len(versions) < 2:
            return False
        # Roll back to previous healthy version SHA
        prev = versions[1]
        sha = prev.get("git_commit_sha")
        if not sha or sha in {"initial", "uncommitted"}:
            return False
        res = subprocess.run(
            ["git", "-C", str(self.db.skills_dir), "checkout", sha, "--", skill_id],
            capture_output=True,
            text=True,
            check=False,
        )
        return res.returncode == 0

    def run_gc(self) -> GCReport:
        report = GCReport()

        # 1. Recompute net_value_score for all skills & enforce thresholds + rollback
        with self.db._connect() as conn:
            skills = conn.execute("SELECT * FROM skills").fetchall()
            for row in skills:
                s = dict(row)
                days = _days_since(s.get("last_used_at"))
                nv, sr = compute_net_value(
                    int(s["success_count"]),
                    int(s["failure_count"]),
                    int(s["usage_count"]),
                    days,
                )
                new_status = s["status"]
                if nv < 0.25 or (int(s["failure_count"]) >= 3 and sr < 0.40):
                    new_status = "archived"
                    report.skills_archived.append(s["skill_id"])
                    if self._rollback_skill_if_possible(s["skill_id"]):
                        report.skills_rolled_back.append(s["skill_id"])
                elif nv < 0.45:
                    new_status = "demoted"
                    report.skills_demoted.append(s["skill_id"])
                elif s["status"] != "probation":
                    new_status = "active"

                conn.execute(
                    "UPDATE skills SET net_value_score = ?, status = ? WHERE skill_id = ?",
                    (nv, new_status, s["skill_id"]),
                )
                report.skills_updated += 1

            # 2. Recompute net_value_score for all experiences & prune low performers
            exps = conn.execute("SELECT * FROM experiences").fetchall()
            seen_rules: dict[str, int] = {}
            for row in exps:
                e = dict(row)
                norm_key = " ".join(e["action_rule"].lower().split()[:10])
                if norm_key in seen_rules and e["status"] == "active":
                    conn.execute("UPDATE experiences SET status = 'pruned' WHERE id = ?", (e["id"],))
                    report.experiences_deduped += 1
                    continue
                seen_rules[norm_key] = int(e["id"])

                days = _days_since(e.get("last_used_at"))
                nv, sr = compute_net_value(
                    int(e["success_count"]),
                    int(e["failure_count"]),
                    int(e["usage_count"]),
                    days,
                )
                new_status = e["status"]
                if nv < 0.25 or (int(e["failure_count"]) >= 3 and sr < 0.40):
                    new_status = "pruned"
                    report.experiences_pruned += 1
                elif nv < 0.45:
                    new_status = "demoted"
                else:
                    new_status = "active"

                conn.execute(
                    "UPDATE experiences SET net_value_score = ?, status = ? WHERE id = ?",
                    (nv, new_status, e["id"]),
                )
                report.experiences_updated += 1

        # 3. Distill & Shred: wipe processed raw observer_queue payloads & temp scratch frames
        report.queue_rows_shredded = self.db.shred_processed_observations()
        if self.workspaces_root and self.workspaces_root.exists():
            for scratch in self.workspaces_root.rglob(".visual_scratch"):
                if scratch.is_dir():
                    for f in scratch.glob("frame_*.jpg"):
                        try:
                            f.unlink()
                            report.scratch_files_shredded += 1
                        except OSError:
                            pass

        # 4. Verify < 500 MB hard disk ceiling on memory/
        db_size = round(self.db.db_path.stat().st_size / (1024 * 1024), 3) if self.db.db_path.exists() else 0.0
        skills_size = _dir_size_mb(self.db.skills_dir)
        report.memory_disk_mb = round(db_size + skills_size, 3)
        report.under_disk_cap = report.memory_disk_mb < self.disk_cap_mb
        return report
