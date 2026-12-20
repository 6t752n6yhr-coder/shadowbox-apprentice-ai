#!/usr/bin/env python3
"""Act 4b: Run unrelated Retention Checks (Retain 1 Python CLI + Retain 2 Web Form) and merge into act4_learned_results.json."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from bench.oracle_grader import grade_workspace, load_locked_task, verify_lock_manifest
from core.config import resolve_path
from core.executor import ShadowboxExecutor
from scripts._common import init_runtime, make_backend, push_mission_event, save_json


def main() -> None:
    cfg, db, results_dir = init_runtime()
    backend = make_backend(cfg)
    started_here = not backend.is_healthy()
    if started_here:
        backend.start_server(wait_timeout_s=90)

    workspaces_root = resolve_path(cfg, cfg["app"]["workspaces_dir"])
    retention_reports: list[dict[str, Any]] = []
    push_mission_event(
        cfg,
        "act",
        "ACT 4b: Running unrelated Retention Checks (Python CLI + Web Form) to verify zero catastrophic forgetting.",
        act="ACT 4: RETENTION CHECK",
    )

    try:
        for r_id in ("retain_1_python_cli", "retain_2_web_form"):
            rtask = load_locked_task(r_id)
            tid = f"act4_{r_id}"
            ex = ShadowboxExecutor(
                backend=backend,
                db=db,
                workspaces_root=workspaces_root,
                max_steps=6,
            )
            rep = ex.run_task(
                prompt=rtask["prompt"],
                domain=rtask["domain"],
                task_id=tid,
                use_memory=True,
                temperature=0.15,
                max_tokens=1800,
            )
            ws_dir = workspaces_root / tid
            oracle = grade_workspace(ws_dir, task_id=r_id, domain=rtask["domain"])
            db.update_task(tid, oracle_score=oracle.score, status="passed" if oracle.passed else "failed")
            retention_reports.append(
                {
                    "task_id": r_id,
                    "domain": rtask["domain"],
                    "passed": oracle.passed,
                    "oracle_score": oracle.score,
                    "steps": rep.steps,
                    "checks": oracle.checks,
                }
            )
            push_mission_event(
                cfg,
                "pass" if oracle.passed else "fail",
                f"Retention ({r_id}): {'PASS' if oracle.passed else 'FAIL'} | oracle={oracle.score:.2f}",
                act="ACT 4: RETENTION CHECK",
                data={"ok": oracle.passed},
            )
    finally:
        if started_here:
            backend.stop_server()

    rate = round(sum(1 for r in retention_reports if r["passed"]) / max(1, len(retention_reports)), 3)
    act4_path = results_dir / "act4_learned_results.json"
    act4 = json.loads(act4_path.read_text(encoding="utf-8"))
    act4["retention"] = retention_reports
    act4["retention_pass_rate"] = rate
    act4["lock_intact_post"] = verify_lock_manifest()["intact"]
    save_json(act4_path, act4)

    # Update latest benchmark_runs row with retention_pass_rate for dashboard KPI
    with db._connect() as conn:
        conn.execute(
            "UPDATE benchmark_runs SET retention_pass_rate = ? WHERE id = (SELECT MAX(id) FROM benchmark_runs WHERE run_label = 'act4_learned')",
            (rate,),
        )

    push_mission_event(
        cfg,
        "benchmark",
        f"ACT 4 COMPLETE: Learned Pass={act4['trials_passed']}/{act4['trials_total']} ({act4['avg_oracle_score']:.2f}), "
        f"Retention={int(rate * 100)}%, SHA-256 Lock={'INTACT' if act4['lock_intact_post'] else 'BROKEN'}.",
        act="SHOWCASE COMPLETE",
    )
    print(json.dumps({"retention_pass_rate": rate, "retention": retention_reports}, indent=2))


if __name__ == "__main__":
    main()
