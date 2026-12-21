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
import subprocess
import sys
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


class SkillRollbackIn(BaseModel):
    version: int | None = None
    git_commit_sha: str | None = None


class ObserverHookInstallIn(BaseModel):
    target: str = "claude_code"  # "claude_code" | "workspace_config"
    apply: bool = False


class AdapterSelectIn(BaseModel):
    lora_path: str = ""  # Empty string disables LoRA (base model only)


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

    @router.get("/api/v1/skills/{skill_id}/versions")
    def api_v1_skill_versions(skill_id: str) -> dict[str, Any]:
        sk = state.db.get_skill(skill_id)
        if not sk:
            raise HTTPException(status_code=404, detail=f"Unknown skill_id: {skill_id}")
        versions = state.db.get_skill_versions(skill_id)
        return {
            "skill_id": skill_id,
            "active_version": sk.get("active_version", 1),
            "versions": versions,
        }

    @router.post("/api/v1/skills/{skill_id}/rollback")
    def api_v1_skill_rollback(skill_id: str, body: SkillRollbackIn) -> dict[str, Any]:
        sk = state.db.get_skill(skill_id)
        if not sk:
            raise HTTPException(status_code=404, detail=f"Unknown skill_id: {skill_id}")
        versions = state.db.get_skill_versions(skill_id)
        target_row = None
        if body.version is not None:
            target_row = next((v for v in versions if int(v["version"]) == int(body.version)), None)
        elif body.git_commit_sha:
            target_row = next((v for v in versions if str(v["git_commit_sha"]).startswith(body.git_commit_sha)), None)
        elif len(versions) >= 2:
            target_row = versions[1]
        if not target_row:
            raise HTTPException(status_code=404, detail="No matching prior skill version found for rollback")

        sha = str(target_row.get("git_commit_sha") or "").strip()
        skills_dir = state.db.skills_dir
        restored_git = False
        if sha and sha not in {"uncommitted", "initial"} and (skills_dir / ".git").exists():
            rel = skill_id
            res = subprocess.run(
                ["git", "-C", str(skills_dir), "checkout", sha, "--", rel],
                capture_output=True,
                text=True,
                check=False,
            )
            restored_git = res.returncode == 0
            if restored_git:
                state.db.commit_skill_snapshot(skill_id, f"rollback to v{target_row['version']} ({sha[:8]})")

        with state.db._connect() as conn:
            conn.execute(
                "UPDATE skills SET active_version = ? WHERE skill_id = ?",
                (int(target_row["version"]), skill_id),
            )
        state.push_event(
            {
                "type": "skill_rollback",
                "message": f"Skill {skill_id} rolled back to v{target_row['version']} (git_restored={restored_git})",
            }
        )
        return {
            "ok": True,
            "skill_id": skill_id,
            "rolled_back_to_version": int(target_row["version"]),
            "git_commit_sha": sha,
            "git_restored": restored_git,
        }

    @router.get("/api/v1/observer/hooks/status")
    def api_v1_observer_hooks_status() -> dict[str, Any]:
        hook_script = (REPO_ROOT / "observer" / "hooks" / "claude_post_tool.py").resolve()
        claude_settings = Path.home() / ".claude" / "settings.json"
        installed = False
        if claude_settings.exists():
            try:
                raw_txt = claude_settings.read_text(encoding="utf-8", errors="ignore")
                installed = "claude_post_tool.py" in raw_txt
            except Exception:
                installed = False
        snippet = {
            "hooks": {
                "PostToolUse": [
                    {
                        "matcher": "Edit|Write|Bash",
                        "hooks": [
                            {
                                "type": "command",
                                "command": f'"{sys.executable}" "{hook_script}"',
                            }
                        ],
                    }
                ]
            }
        }
        return {
            "claude_settings_path": str(claude_settings),
            "claude_hook_installed": installed,
            "hook_script": str(hook_script),
            "hook_script_exists": hook_script.exists(),
            "snippet": snippet,
        }

    @router.post("/api/v1/observer/hooks/install")
    def api_v1_observer_hooks_install(body: ObserverHookInstallIn) -> dict[str, Any]:
        st = api_v1_observer_hooks_status()
        if not body.apply:
            return {"ok": True, "applied": False, **st}

        claude_settings = Path.home() / ".claude" / "settings.json"
        claude_settings.parent.mkdir(parents=True, exist_ok=True)
        existing: dict[str, Any] = {}
        if claude_settings.exists():
            backup = claude_settings.with_suffix(".json.shadowbox.bak")
            backup.write_text(claude_settings.read_text(encoding="utf-8", errors="ignore"), encoding="utf-8")
            try:
                existing = json.loads(claude_settings.read_text(encoding="utf-8"))
            except Exception:
                existing = {}

        hooks = existing.setdefault("hooks", {})
        post_list = hooks.setdefault("PostToolUse", [])
        hook_cmd = f'"{sys.executable}" "{st["hook_script"]}"'
        already = any("claude_post_tool.py" in json.dumps(item) for item in post_list)
        if not already:
            post_list.append(
                {
                    "matcher": "Edit|Write|Bash",
                    "hooks": [{"type": "command", "command": hook_cmd}],
                }
            )
            claude_settings.write_text(json.dumps(existing, indent=2), encoding="utf-8")
        state.push_event({"type": "observer_hook", "message": f"Claude Code PostToolUse hook installed at {claude_settings}"})
        return {"ok": True, "applied": True, "already_installed": already, "path": str(claude_settings)}

    @router.get("/api/v1/models/adapters")
    def api_v1_models_adapters() -> dict[str, Any]:
        models_root = REPO_ROOT / "models"
        adapters_dir = models_root / "adapters"
        active_rel = str(cfg.get("model", {}).get("lora_path") or "")
        active_abs = str(resolve_path(cfg, active_rel)) if active_rel else ""
        found: list[dict[str, Any]] = []
        if adapters_dir.exists():
            for fp in sorted(adapters_dir.rglob("*.gguf")):
                rel = str(fp.relative_to(REPO_ROOT)).replace("\\", "/")
                found.append(
                    {
                        "name": fp.stem,
                        "path": rel,
                        "size_mb": round(fp.stat().st_size / (1024 * 1024), 1),
                        "active": (str(fp.resolve()) == str(Path(active_abs).resolve())) if active_abs else False,
                    }
                )
        return {"active_lora_path": active_rel, "adapters": found}

    @router.post("/api/v1/models/adapter")
    def api_v1_models_select_adapter(body: AdapterSelectIn) -> dict[str, Any]:
        rel = body.lora_path.strip()
        if rel:
            candidate = resolve_path(cfg, rel)
            if not candidate.exists():
                raise HTTPException(status_code=404, detail=f"LoRA adapter file not found: {rel}")
        cfg.setdefault("model", {})["lora_path"] = rel
        cfg_path = REPO_ROOT / "config.yaml"
        if cfg_path.exists():
            raw = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
            raw.setdefault("model", {})["lora_path"] = rel
            cfg_path.write_text(yaml.safe_dump(raw, sort_keys=False), encoding="utf-8")
        state.push_event({"type": "lora_adapter", "message": f"Active LoRA set to: {rel or 'Base Model (no LoRA)'}"})
        return {"ok": True, "lora_path": rel}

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
