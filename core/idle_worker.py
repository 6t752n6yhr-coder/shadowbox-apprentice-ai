"""Dream Mode Idle Worker: audit -> contrastive compile -> security scan -> GC/shred -> JSONL export."""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from core.config import resolve_path
from core.contrastive_compiler import ContrastiveSkillCompiler
from core.garbage_collector import MemoryGarbageCollector
from core.scrubber import scrub_payload
from memory.db import MemoryDB


class DreamModeWorker:
    """Runs offline consolidation & exports Colab-ready sanitized JSONL training batches."""

    def __init__(
        self,
        cfg: dict[str, Any],
        db: MemoryDB,
        event_cb: Callable[[dict[str, Any]], None] | None = None,
    ):
        self.cfg = cfg
        self.db = db
        self.event_cb = event_cb
        self.exports_dir = resolve_path(cfg, cfg["memory"]["exports_dir"])
        self.exports_dir.mkdir(parents=True, exist_ok=True)
        self.workspaces_root = resolve_path(cfg, cfg["app"]["workspaces_dir"])

    def _emit(self, evt_type: str, msg: str, extra: dict[str, Any] | None = None) -> None:
        if self.event_cb:
            self.event_cb({"type": evt_type, "message": msg, **(extra or {})})

    def export_training_batch(self) -> dict[str, Any]:
        traces = self.db.list_training_traces(unexported_only=True)
        if not traces:
            return {"exported": 0, "file": None}

        stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        batch_name = f"colab_batch_{stamp}.jsonl"
        out_path = self.exports_dir / batch_name
        latest_path = self.exports_dir / "latest_train.jsonl"

        trace_ids: list[int] = []
        lines: list[str] = []
        for row in traces:
            payload = scrub_payload(json.loads(row["payload_jsonl"]))
            record = {
                "trace_id": row["id"],
                "domain": row["domain"],
                "trace_kind": row["trace_kind"],
                "reward_score": row["reward_score"],
                **payload,
            }
            lines.append(json.dumps(record, ensure_ascii=False))
            trace_ids.append(int(row["id"]))

        text = "\n".join(lines) + "\n"
        out_path.write_text(text, encoding="utf-8")
        latest_path.write_text(text, encoding="utf-8")
        self.db.mark_traces_exported(trace_ids, batch_name)
        return {"exported": len(trace_ids), "file": str(out_path), "latest": str(latest_path)}

    def run_pass(self, min_domain_examples: int = 2) -> dict[str, Any]:
        t0 = time.monotonic()
        self._emit("dream", "Dream Mode started: scanning observer_queue for contrastive skill patterns...")

        compiler = ContrastiveSkillCompiler(self.db, skills_root=self.db.skills_dir)
        comp = compiler.compile_from_queue(min_domain_examples=min_domain_examples)
        if comp.skills_compiled:
            self._emit(
                "compiler",
                f"Compiled & security-verified skill(s): {', '.join(comp.skills_compiled)}; +{comp.experiences_added} word-capped experiences.",
            )
        if comp.skills_rejected:
            self._emit("security", f"Security Gate blocked poisoned skill(s): {comp.skills_rejected}")

        gc = MemoryGarbageCollector(
            self.db,
            disk_cap_mb=float(self.cfg["memory"].get("disk_cap_mb", 500.0)),
            workspaces_root=self.workspaces_root,
        )
        gc_rep = gc.run_gc()
        self._emit(
            "dream",
            f"GC & Distill-and-Shred complete: shredded {gc_rep.queue_rows_shredded} queue rows, "
            f"memory footprint {gc_rep.memory_disk_mb:.2f} MB (< {gc.disk_cap_mb} MB cap).",
        )

        exp_info = self.export_training_batch()
        if exp_info["exported"] > 0:
            self._emit(
                "dream",
                f"Exported {exp_info['exported']} sanitized SFT/REDI/Self-Distill traces -> {Path(exp_info['file']).name}",
            )

        return {
            "duration_ms": int((time.monotonic() - t0) * 1000),
            "observations_processed": comp.observations_processed,
            "skills_compiled": comp.skills_compiled,
            "skills_rejected": comp.skills_rejected,
            "experiences_added": comp.experiences_added,
            "training_traces_added": comp.training_traces_added,
            "gc": {
                "skills_updated": gc_rep.skills_updated,
                "skills_demoted": gc_rep.skills_demoted,
                "skills_archived": gc_rep.skills_archived,
                "skills_rolled_back": gc_rep.skills_rolled_back,
                "experiences_pruned": gc_rep.experiences_pruned,
                "experiences_deduped": gc_rep.experiences_deduped,
                "queue_rows_shredded": gc_rep.queue_rows_shredded,
                "memory_disk_mb": gc_rep.memory_disk_mb,
                "under_disk_cap": gc_rep.under_disk_cap,
            },
            "export": exp_info,
        }
