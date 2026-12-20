#!/usr/bin/env python3
"""Act 1: Cold Baseline Benchmark on SHA-256-locked Held-Out Task X (Brick Breaker)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bench.oracle_grader import grade_workspace, load_locked_task, verify_lock_manifest
from core.config import resolve_path
from core.executor import ShadowboxExecutor
from scripts._common import init_runtime, make_backend, push_mission_event, save_json


def _find_v1_harness_lora(cfg: dict[str, Any]) -> str:
    d = resolve_path(cfg, "models/adapters/v1_harness/lora_gguf")
    if d.exists():
        ggufs = sorted(d.glob("*.gguf"), key=lambda p: p.stat().st_mtime, reverse=True)
        if ggufs:
            return str(ggufs[0])
    return ""


def run_act1(trials: int = 3, max_steps: int = 8, config_path: str | None = None) -> dict[str, Any]:
    cfg, db, results_dir = init_runtime(config_path)
    lock = verify_lock_manifest()
    if not lock["intact"]:
        raise RuntimeError(f"SHA-256 test lock tampered before Act 1: {lock['mismatches']}")

    task = load_locked_task("task_x_brick_breaker")
    v1_lora = _find_v1_harness_lora(cfg)
    backend = make_backend(cfg, lora_override=v1_lora)
    started_here = not backend.is_healthy()
    if started_here:
        backend.start_server(wait_timeout_s=90)

    clips_dir = resolve_path(cfg, cfg["recorder"]["clips_dir"])
    workspaces_root = resolve_path(cfg, cfg["app"]["workspaces_dir"])

    push_mission_event(
        cfg,
        "act",
        f"ACT 1 STARTED: Running {trials} clean COLD trial(s) on held-out Task X ({task['title']}) with 0 skills & 0 experiences.",
        act="ACT 1: COLD BASELINE",
    )

    trial_reports: list[dict[str, Any]] = []
    try:
        for t in range(1, trials + 1):
            tid = f"act1_cold_trial_{t}"
            proof_shot = results_dir / f"{tid}_proof.png"

            def _cb(ev: dict[str, Any]) -> None:
                push_mission_event(
                    cfg,
                    ev.get("type", "log"),
                    ev.get("thought") or ev.get("summary") or ev.get("prompt") or str(ev),
                    act="ACT 1: COLD BASELINE",
                    channel=ev.get("channel"),
                    tool=ev.get("tool"),
                    data={"ok": ev.get("ok"), "latest_frame": ev.get("latest_frame")},
                )

            executor = ShadowboxExecutor(
                backend=backend,
                db=db,
                workspaces_root=workspaces_root,
                max_steps=max_steps,
                event_cb=_cb,
            )
            rep = executor.run_task(
                prompt=task["prompt"],
                domain=task["domain"],
                task_id=tid,
                use_memory=False,
                temperature=0.25,
                max_tokens=1400,
                proof_screenshot_path=proof_shot,
            )
            ws_dir = workspaces_root / tid
            oracle = grade_workspace(
                ws_dir,
                task_id=task["id"],
                domain=task["domain"],
                clip_dir=clips_dir,
                clip_name=tid,
                proof_screenshot_path=proof_shot,
            )
            db.update_task(tid, oracle_score=oracle.score, status="passed" if oracle.passed else "failed")

            preview_url = f"/workspaces/{tid}/index.html" if (ws_dir / "index.html").exists() else ""
            push_mission_event(
                cfg,
                "pass" if oracle.passed else "fail",
                f"Cold Trial {t}/{trials}: {'PASS' if oracle.passed else 'FAIL'} | oracle={oracle.score:.2f} | "
                f"steps={rep.steps} | tok_out={rep.tokens_out} | peak_ram={rep.peak_ram_mb:.0f} MB",
                act="ACT 1: COLD BASELINE",
                data={
                    "ok": oracle.passed,
                    "preview_url": preview_url,
                    "screenshot_path": str(proof_shot) if proof_shot.exists() else "",
                },
            )

            trial_reports.append(
                {
                    "trial": t,
                    "task_id": tid,
                    "passed": oracle.passed,
                    "oracle_score": oracle.score,
                    "passed_gate": rep.passed_gate,
                    "steps": rep.steps,
                    "tokens_in": rep.tokens_in,
                    "tokens_out": rep.tokens_out,
                    "avg_tps": rep.avg_tps,
                    "duration_ms": rep.duration_ms,
                    "peak_ram_mb": rep.peak_ram_mb,
                    "checks": oracle.checks,
                    "clip_path": oracle.clip_path,
                    "proof_screenshot": oracle.proof_screenshot,
                }
            )
    finally:
        if started_here:
            backend.stop_server()

    passed_count = sum(1 for r in trial_reports if r["passed"])
    avg_score = round(sum(r["oracle_score"] for r in trial_reports) / max(1, len(trial_reports)), 3)
    avg_tok = round(sum(r["tokens_out"] for r in trial_reports) / max(1, len(trial_reports)), 1)
    avg_dur = round(sum(r["duration_ms"] for r in trial_reports) / max(1, len(trial_reports)), 1)
    peak_ram = max((r["peak_ram_mb"] for r in trial_reports), default=0.0)

    db.record_benchmark_run(
        run_label="act1_cold",
        model_name=Path(cfg["model"]["gguf_path"]).name,
        adapter_name=Path(v1_lora).name if v1_lora else "none",
        trials_total=len(trial_reports),
        trials_passed=passed_count,
        avg_oracle_score=avg_score,
        avg_tokens_out=avg_tok,
        avg_duration_ms=avg_dur,
        peak_ram_mb=peak_ram,
    )
    push_mission_event(
        cfg,
        "benchmark",
        f"ACT 1 COMPLETE: Cold Pass@{trials} = {passed_count}/{trials}, avg oracle = {avg_score:.2f}, peak RAM = {peak_ram/1024:.2f} GB.",
        act="ACT 1: COLD COMPLETE",
    )

    out = {
        "act": "act1_cold",
        "lock_intact": verify_lock_manifest()["intact"],
        "trials_total": len(trial_reports),
        "trials_passed": passed_count,
        "avg_oracle_score": avg_score,
        "avg_tokens_out": avg_tok,
        "avg_duration_ms": avg_dur,
        "peak_ram_mb": peak_ram,
        "trials": trial_reports,
    }
    save_json(results_dir / "act1_cold_results.json", out)
    return out


def main() -> None:
    p = argparse.ArgumentParser(description="Run Act 1 Cold Baseline on held-out Task X")
    p.add_argument("--trials", type=int, default=3)
    p.add_argument("--max-steps", type=int, default=8)
    p.add_argument("--config", default=None)
    args = p.parse_args()
    res = run_act1(trials=args.trials, max_steps=args.max_steps, config_path=args.config)
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
