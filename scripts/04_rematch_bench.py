#!/usr/bin/env python3
"""Act 4: Learned Rematch on SHA-256-locked Held-Out Task X + Unrelated Retention Checks (Retain 1 & 2)."""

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


def _find_latest_lora(cfg: dict[str, Any]) -> str | None:
    explicit = cfg["model"].get("lora_path")
    if explicit and resolve_path(cfg, explicit).exists():
        return str(resolve_path(cfg, explicit))
    for stage in ("v2_learned", "v1_harness", "v1"):
        stage_dir = resolve_path(cfg, f"models/adapters/{stage}/lora_gguf")
        if stage_dir.exists():
            ggufs = sorted(stage_dir.glob("*.gguf"), key=lambda p: p.stat().st_mtime, reverse=True)
            if ggufs:
                return str(ggufs[0])
    adapters_root = resolve_path(cfg, "models/adapters")
    if adapters_root.exists():
        ggufs = sorted(adapters_root.rglob("*.gguf"), key=lambda p: p.stat().st_mtime, reverse=True)
        if ggufs:
            return str(ggufs[0])
    return None


def run_act4(
    trials: int = 3,
    max_steps: int = 12,
    run_retention: bool = True,
    config_path: str | None = None,
    trial_num: int | None = None,
) -> dict[str, Any]:
    cfg, db, results_dir = init_runtime(config_path)
    lock_pre = verify_lock_manifest()
    if not lock_pre["intact"]:
        raise RuntimeError(f"SHA-256 test lock tampered before Act 4: {lock_pre['mismatches']}")

    task_x = load_locked_task("task_x_brick_breaker")
    lora_path = _find_latest_lora(cfg)
    backend = make_backend(cfg, lora_override=lora_path or "")
    started_here = not backend.is_healthy()
    if started_here:
        backend.start_server(wait_timeout_s=90)

    clips_dir = resolve_path(cfg, cfg["recorder"]["clips_dir"])
    workspaces_root = resolve_path(cfg, cfg["app"]["workspaces_dir"])
    adapter_label = Path(lora_path).name if lora_path else "base + Dual-Stream XSkill"

    act4_path = results_dir / "act4_learned_results.json"
    existing_trials: list[dict[str, Any]] = []
    if trial_num is not None and act4_path.exists():
        prev = json.loads(act4_path.read_text(encoding="utf-8"))
        existing_trials = [r for r in prev.get("trials", []) if r.get("trial") != trial_num]

    trial_indices = [trial_num] if trial_num is not None else list(range(1, trials + 1))

    push_mission_event(
        cfg,
        "act",
        f"ACT 4 STARTED: Learned Rematch trial(s) {trial_indices} on held-out Task X ({task_x['title']}) using {adapter_label}.",
        act="ACT 4: LEARNED REMATCH",
        data={"active_lora": adapter_label},
    )

    trial_reports: list[dict[str, Any]] = list(existing_trials)
    retention_reports: list[dict[str, Any]] = []

    try:
        for t in trial_indices:
            tid = f"act4_learned_trial_{t}"
            proof_shot = results_dir / f"{tid}_proof.png"

            def _cb(ev: dict[str, Any]) -> None:
                push_mission_event(
                    cfg,
                    ev.get("type", "log"),
                    ev.get("thought") or ev.get("summary") or ev.get("prompt") or str(ev),
                    act="ACT 4: LEARNED REMATCH",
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
                prompt=task_x["prompt"],
                domain=task_x["domain"],
                task_id=tid,
                use_memory=True,
                temperature=0.2,
                max_tokens=1600,
                proof_screenshot_path=proof_shot,
            )
            ws_dir = workspaces_root / tid
            oracle = grade_workspace(
                ws_dir,
                task_id=task_x["id"],
                domain=task_x["domain"],
                clip_dir=clips_dir,
                clip_name=tid,
                proof_screenshot_path=proof_shot,
            )
            db.update_task(tid, oracle_score=oracle.score, status="passed" if oracle.passed else "failed")

            preview_url = f"/workspaces/{tid}/index.html" if (ws_dir / "index.html").exists() else ""
            push_mission_event(
                cfg,
                "pass" if oracle.passed else "fail",
                f"Learned Trial {t}: {'PASS' if oracle.passed else 'FAIL'} | oracle={oracle.score:.2f} | "
                f"skills={rep.loaded_skills} | steps={rep.steps} | tok_out={rep.tokens_out} | peak_ram={rep.peak_ram_mb:.0f} MB",
                act="ACT 4: LEARNED REMATCH",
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
                    "loaded_skills": rep.loaded_skills,
                    "steps": rep.steps,
                    "tokens_in": rep.tokens_in,
                    "tokens_out": rep.tokens_out,
                    "avg_tps": rep.avg_tps,
                    "visual_frames_used": rep.visual_frames_used,
                    "duration_ms": rep.duration_ms,
                    "peak_ram_mb": rep.peak_ram_mb,
                    "checks": oracle.checks,
                    "clip_path": oracle.clip_path,
                    "proof_screenshot": oracle.proof_screenshot,
                }
            )

        # Unrelated Baseline Retention Checks (Retain 1: Python CLI, Retain 2: Web Form)
        if run_retention:
            for r_id in ("retain_1_python_cli", "retain_2_web_form"):
                rtask = load_locked_task(r_id)
                tid = f"act4_{r_id}"
                executor = ShadowboxExecutor(
                    backend=backend,
                    db=db,
                    workspaces_root=workspaces_root,
                    max_steps=8,
                )
                rep = executor.run_task(
                    prompt=rtask["prompt"],
                    domain=rtask["domain"],
                    task_id=tid,
                    use_memory=True,
                    temperature=0.15,
                    max_tokens=2000,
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
                    f"Retention Check ({r_id}): {'PASS' if oracle.passed else 'FAIL'} | oracle={oracle.score:.2f}",
                    act="ACT 4: RETENTION CHECK",
                    data={"ok": oracle.passed},
                )
    finally:
        if started_here:
            backend.stop_server()

    trial_reports.sort(key=lambda r: r["trial"])
    passed_count = sum(1 for r in trial_reports if r["passed"])
    avg_score = round(sum(r["oracle_score"] for r in trial_reports) / max(1, len(trial_reports)), 3)
    avg_tok = round(sum(r["tokens_out"] for r in trial_reports) / max(1, len(trial_reports)), 1)
    avg_dur = round(sum(r["duration_ms"] for r in trial_reports) / max(1, len(trial_reports)), 1)
    peak_ram = max((r["peak_ram_mb"] for r in trial_reports), default=0.0)
    retention_rate = (
        round(sum(1 for r in retention_reports if r["passed"]) / len(retention_reports), 3)
        if retention_reports
        else None
    )

    lock_post = verify_lock_manifest()

    db.record_benchmark_run(
        run_label="act4_learned",
        model_name=Path(cfg["model"]["gguf_path"]).name,
        adapter_name=adapter_label,
        trials_total=len(trial_reports),
        trials_passed=passed_count,
        avg_oracle_score=avg_score,
        avg_tokens_out=avg_tok,
        avg_duration_ms=avg_dur,
        peak_ram_mb=peak_ram,
        retention_pass_rate=retention_rate,
    )
    push_mission_event(
        cfg,
        "benchmark",
        f"ACT 4 UPDATE: Learned Pass = {passed_count}/{len(trial_reports)}, avg oracle = {avg_score:.2f}, "
        f"SHA-256 Lock = {'INTACT' if lock_post['intact'] else 'BROKEN'}.",
        act="ACT 4: LEARNED REMATCH",
    )

    out = {
        "act": "act4_learned",
        "adapter": adapter_label,
        "lock_intact_post": lock_post["intact"],
        "trials_total": len(trial_reports),
        "trials_passed": passed_count,
        "avg_oracle_score": avg_score,
        "avg_tokens_out": avg_tok,
        "avg_duration_ms": avg_dur,
        "peak_ram_mb": peak_ram,
        "retention_pass_rate": retention_rate,
        "trials": trial_reports,
        "retention": retention_reports,
    }
    save_json(act4_path, out)
    return out


def main() -> None:
    p = argparse.ArgumentParser(description="Run Act 4 Learned Rematch + Retention Checks")
    p.add_argument("--trials", type=int, default=3)
    p.add_argument("--trial-num", type=int, default=None)
    p.add_argument("--max-steps", type=int, default=12)
    p.add_argument("--skip-retention", action="store_true")
    p.add_argument("--config", default=None)
    args = p.parse_args()
    res = run_act4(
        trials=args.trials,
        max_steps=args.max_steps,
        run_retention=not args.skip_retention,
        config_path=args.config,
        trial_num=args.trial_num,
    )
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
