"""Shadowbox Studio V1.0 FastAPI Router — Cross-Platform Desktop App API.

Mounts cleanly onto core/main.py without breaking any existing Mission Control endpoints:
  - GET  /studio & /studio-static/...   -> V1.0 Shadowbox Studio obsidian desktop UI
  - GET  /api/v1/doctor                 -> Hardware, GPU, RAM, llama-server & model health
  - GET  /api/v1/workspaces             -> Built workspaces list with KB size & preview URLs
  - GET  /api/v1/exports                -> Colab LoRA Forge SFT JSONL exports
  - GET  /api/v1/benchmarks/summary     -> Live Cold vs Learned metrics across all benchmarks
  - POST /api/v1/skills/{id}/status     -> Promote / demote / activate skills
  - POST /api/v1/teacher/test           -> Live Gemini / OpenRouter / Groq connection test
  - POST /api/v1/teacher/config         -> Persist Cloud Teacher settings to config.yaml
  - POST /api/v1/tasks/run              -> Launch single-loop or multi-module build asynchronously
"""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Any

import yaml
from fastapi import APIRouter, FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from core.bootstrap import detect_hardware, resolve_llama_server_bin, run_health_diagnostics
from core.config import REPO_ROOT, resolve_path
from core.executor import ShadowboxExecutor
from core.llama_backend import LlamaServerBackend
from core.orchestrator import LongHorizonOrchestrator
from core.teacher import TeacherRouter


class SkillStatusIn(BaseModel):
    status: str


class TeacherTestIn(BaseModel):
    provider: str = "gemini"
    model: str = "gemini-helium"
    fallback_model: str = "gemini-4-hydrogen"


class TeacherConfigIn(BaseModel):
    provider: str = "gemini"
    model: str = "gemini-helium"
    fallback_model: str = "gemini-4-hydrogen"
    daily_budget_usd: float = 5.0


class StudioTaskRunIn(BaseModel):
    prompt: str
    mode: str = "orchestrate"  # "orchestrate" | "single"
    engine: str = "local"  # "local" | "teacher"
    domain: str = "web-app"


def _workspace_kb(ws_dir: Path) -> float:
    total = 0
    for fp in ws_dir.rglob("*"):
        if fp.is_file() and not any(part.startswith(".") for part in fp.relative_to(ws_dir).parts):
            total += fp.stat().st_size
    return round(total / 1024.0, 1)


def mount_studio_v1(app: FastAPI, state: Any, cfg: dict[str, Any]) -> None:
    """Attach Shadowbox Studio V1.0 UI and API routes onto the FastAPI app."""
    studio_dir = REPO_ROOT / "studio"
    workspaces_dir = resolve_path(cfg, cfg["app"]["workspaces_dir"])
    artifacts_dir = resolve_path(cfg, cfg["app"]["artifacts_dir"])
    exports_dir = resolve_path(cfg, cfg["memory"]["exports_dir"])

    if studio_dir.exists():
        app.mount("/studio-static", StaticFiles(directory=str(studio_dir)), name="studio-static")

    router = APIRouter()

    @router.get("/studio", response_class=HTMLResponse)
    def studio_index() -> HTMLResponse:
        idx = studio_dir / "index.html"
        if not idx.exists():
            raise HTTPException(status_code=404, detail="Studio UI files not found")
        return HTMLResponse(idx.read_text(encoding="utf-8"))

    @router.get("/api/v1/doctor")
    def api_v1_doctor() -> dict[str, Any]:
        return run_health_diagnostics(cfg)

    @router.get("/api/v1/workspaces")
    def api_v1_workspaces() -> dict[str, Any]:
        items: list[dict[str, Any]] = []
        if workspaces_dir.exists():
            for child in sorted(workspaces_dir.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
                if child.is_dir() and (child / "index.html").exists():
                    items.append(
                        {
                            "name": child.name,
                            "url": f"/workspaces/{child.name}/index.html",
                            "kb": _workspace_kb(child),
                            "has_bundle": any((child / "dist").glob("*.html")) if (child / "dist").exists() else False,
                        }
                    )
        return {"workspaces": items[:40]}

    @router.get("/api/v1/exports")
    def api_v1_exports() -> dict[str, Any]:
        items: list[dict[str, Any]] = []
        if exports_dir.exists():
            for fp in sorted(exports_dir.glob("*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True):
                try:
                    rows = sum(1 for ln in fp.read_text(encoding="utf-8", errors="ignore").splitlines() if ln.strip())
                except Exception:
                    rows = 0
                items.append({"name": fp.name, "kb": round(fp.stat().st_size / 1024.0, 1), "rows": rows})
        return {"exports": items[:25]}

    @router.get("/api/v1/benchmarks/summary")
    def api_v1_benchmarks_summary() -> dict[str, Any]:
        out: dict[str, Any] = {}
        for key, fname in (
            ("fps3d_cold", "hard_3d_cold.json"),
            ("fps3d_teacher", "fps3d_teacher_160kb.json"),
            ("fps3d_local", "fps3d_local4b_160kb.json"),
            ("hard_web", "hard_web_transfer.json"),
        ):
            p = artifacts_dir / fname
            if p.exists():
                try:
                    out[key] = json.loads(p.read_text(encoding="utf-8"))
                except Exception:
                    pass
        return out

    @router.post("/api/v1/skills/{skill_id}/status")
    def api_v1_skill_status(skill_id: str, body: SkillStatusIn) -> dict[str, Any]:
        allowed = {"active", "probation", "demoted", "retired"}
        st = body.status.strip().lower()
        if st not in allowed:
            raise HTTPException(status_code=400, detail=f"Status must be one of {sorted(allowed)}")
        if not state.db.get_skill(skill_id):
            raise HTTPException(status_code=404, detail=f"Unknown skill_id: {skill_id}")
        with state.db._connect() as conn:
            conn.execute("UPDATE skills SET status = ? WHERE skill_id = ?", (st, skill_id))
        state.push_event({"type": "skill_status", "message": f"Skill {skill_id} -> {st}"})
        return {"ok": True, "skill_id": skill_id, "status": st}

    @router.post("/api/v1/teacher/test")
    def api_v1_teacher_test(body: TeacherTestIn) -> dict[str, Any]:
        tcfg = cfg.get("teacher", {})
        tr = TeacherRouter(
            provider=body.provider,
            model=body.model,
            fallback_model=body.fallback_model,
            api_key_env=str(tcfg.get("api_key_env", "GEMINI_API_KEY")),
            base_url=str(tcfg.get("base_url", "")),
        )
        return tr.check_connection()

    @router.post("/api/v1/teacher/config")
    def api_v1_teacher_config(body: TeacherConfigIn) -> dict[str, Any]:
        cfg.setdefault("teacher", {})
        cfg["teacher"]["provider"] = body.provider.strip()
        cfg["teacher"]["model"] = body.model.strip()
        cfg["teacher"]["fallback_model"] = body.fallback_model.strip()
        cfg["teacher"]["daily_budget_usd"] = float(body.daily_budget_usd)
        cfg_path = REPO_ROOT / "config.yaml"
        if cfg_path.exists():
            raw = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
            raw.setdefault("teacher", {}).update(
                {
                    "provider": cfg["teacher"]["provider"],
                    "model": cfg["teacher"]["model"],
                    "fallback_model": cfg["teacher"]["fallback_model"],
                    "daily_budget_usd": cfg["teacher"]["daily_budget_usd"],
                }
            )
            cfg_path.write_text(yaml.safe_dump(raw, sort_keys=False), encoding="utf-8")
        return {"ok": True, "teacher": cfg["teacher"]}

    @router.post("/api/v1/tasks/run")
    def api_v1_tasks_run(body: StudioTaskRunIn) -> dict[str, Any]:
        job_id = f"studio_{int(time.time())}"

        def _worker() -> None:
            try:
                hw = detect_hardware()
                m = cfg["model"]
                llama_bin = resolve_llama_server_bin(cfg)
                mmproj = resolve_path(cfg, m["mmproj_path"])
                lora = resolve_path(cfg, m["lora_path"]) if m.get("lora_path") else None
                backend = LlamaServerBackend(
                    server_url=m["llama_server_url"],
                    llama_server_bin=str(llama_bin) if llama_bin else m["llama_server_bin"],
                    gguf_path=resolve_path(cfg, m["gguf_path"]),
                    mmproj_path=mmproj if mmproj.exists() else None,
                    lora_path=lora if (lora and lora.exists()) else None,
                    ctx_size=min(int(m.get("ctx_size", 6144)), hw.recommended_ctx),
                    threads=hw.recommended_threads,
                    request_timeout_s=float(m.get("request_timeout_s", 1200)),
                )
                tcfg = cfg.get("teacher", {})
                teacher = TeacherRouter(
                    provider=str(tcfg.get("provider", "gemini")),
                    model=str(tcfg.get("model", "gemini-helium")),
                    fallback_model=str(tcfg.get("fallback_model", "gemini-4-hydrogen")),
                    api_key_env=str(tcfg.get("api_key_env", "GEMINI_API_KEY")),
                    daily_budget_usd=float(tcfg.get("daily_budget_usd", 5.0)),
                )

                if body.mode == "single":
                    if not backend.is_healthy():
                        backend.start_server()
                    ex = ShadowboxExecutor(
                        backend=backend,
                        db=state.db,
                        workspaces_root=workspaces_dir,
                        browser_executable=cfg["browser"]["executable_path"],
                        event_cb=state.push_event,
                        help_callback=teacher.ask_help if teacher.configured else None,
                    )
                    rep = ex.run_task(prompt=body.prompt, domain=body.domain, task_id=job_id)
                    state.push_event(
                        {
                            "type": "task_done",
                            "message": f"Task {job_id} finished: passed_gate={rep.passed_gate}, steps={rep.steps}",
                            "preview_url": f"/workspaces/{job_id}/index.html",
                        }
                    )
                else:
                    if body.engine == "local" and not backend.is_healthy():
                        backend.start_server()
                    orch = LongHorizonOrchestrator(
                        db=state.db,
                        workspaces_root=workspaces_dir,
                        local_backend=backend,
                        teacher=teacher,
                        event_cb=state.push_event,
                    )
                    spec = orch.plan_architecture(goal=body.prompt, domain=body.domain, mode=body.engine, project_id=job_id)
                    rep = orch.run_project(spec, mode=body.engine, workspace_name=job_id)
                    state.push_event(
                        {
                            "type": "orchestration_done",
                            "message": f"Project {job_id} built {rep.completed_modules}/{rep.total_modules} modules ({rep.total_bytes/1024:.1f} KB)",
                            "preview_url": f"/workspaces/{job_id}/index.html",
                        }
                    )
            except Exception as exc:
                state.push_event({"type": "task_error", "message": f"{job_id} failed: {exc}"})

        threading.Thread(target=_worker, daemon=True).start()
        return {"ok": True, "job_id": job_id, "mode": body.mode, "engine": body.engine}

    app.include_router(router)
