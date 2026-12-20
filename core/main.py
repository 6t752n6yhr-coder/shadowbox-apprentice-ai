"""FastAPI Mission Control server + real-time SSE telemetry hub + CLI entrypoint."""

from __future__ import annotations

import asyncio
import json
import subprocess
import time
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, AsyncGenerator

import psutil
import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from bench.oracle_grader import verify_lock_manifest
from core.config import REPO_ROOT, load_config, resolve_path
from memory.db import MemoryDB


class EventIn(BaseModel):
    type: str = "log"
    act: str | None = None
    channel: str | None = None
    tool: str | None = None
    title: str | None = None
    message: str = ""
    data: dict[str, Any] = {}


class MissionState:
    def __init__(self, cfg: dict[str, Any]):
        self.cfg = cfg
        self.db = MemoryDB(
            resolve_path(cfg, cfg["memory"]["db_path"]),
            skills_dir=resolve_path(cfg, cfg["memory"]["skills_dir"]),
        )
        self.current_act: str = "READY"
        self.active_model: str = Path(cfg["model"]["gguf_path"]).name
        self.active_lora: str = Path(cfg["model"]["lora_path"]).name if cfg["model"].get("lora_path") else "base (no LoRA)"
        self.vision_enabled: bool = resolve_path(cfg, cfg["model"]["mmproj_path"]).exists()
        self.active_preview_url: str = ""
        self.latest_screenshot_path: str = ""
        self.events: deque[dict[str, Any]] = deque(maxlen=250)
        self.subscribers: set[asyncio.Queue[dict[str, Any]]] = set()
        self.lock_status: dict[str, Any] = verify_lock_manifest()

    def push_event(self, evt: dict[str, Any]) -> dict[str, Any]:
        enriched = {
            "ts": datetime.now(timezone.utc).strftime("%H:%M:%S"),
            **evt,
        }
        if enriched.get("act"):
            self.current_act = str(enriched["act"])
        if enriched.get("active_lora"):
            self.active_lora = str(enriched["active_lora"])
        if enriched.get("preview_url") is not None:
            self.active_preview_url = str(enriched["preview_url"])
        if enriched.get("screenshot_path"):
            self.latest_screenshot_path = str(enriched["screenshot_path"])
        self.events.append(enriched)
        for q in list(self.subscribers):
            try:
                q.put_nowait(enriched)
            except asyncio.QueueFull:
                pass
        return enriched


def _read_gpu_vram_mb() -> float | None:
    try:
        res = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
        )
        if res.returncode == 0 and res.stdout.strip():
            return float(res.stdout.strip().splitlines()[0])
    except Exception:
        pass
    return None


def _read_memory_telemetry() -> dict[str, Any]:
    vm = psutil.virtual_memory()
    proc_rss_mb = round(psutil.Process().memory_info().rss / (1024 * 1024), 1)
    llama_rss_mb = 0.0
    for p in psutil.process_iter(["name", "memory_info"]):
        if p.info.get("name") == "llama-server" and p.info.get("memory_info"):
            llama_rss_mb += p.info["memory_info"].rss / (1024 * 1024)
    vram_mb = _read_gpu_vram_mb()
    app_total_mb = round(proc_rss_mb + llama_rss_mb, 1)
    return {
        "utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        "app_ram_mb": app_total_mb,
        "llama_ram_mb": round(llama_rss_mb, 1),
        "system_used_gb": round(vm.used / (1024**3), 2),
        "system_total_gb": round(vm.total / (1024**3), 2),
        "vram_mb": round(vram_mb, 1) if vram_mb is not None else None,
        "envelope_ok": (vram_mb is None or vram_mb < 12288) and app_total_mb < 12288,
    }


def create_app(config_path: str | Path | None = None) -> FastAPI:
    cfg = load_config(config_path)
    state = MissionState(cfg)
    app = FastAPI(title="Shadowbox Mission Control", version="2.0.0")
    app.state.mission = state

    dashboard_dir = REPO_ROOT / "dashboard"
    workspaces_dir = resolve_path(cfg, cfg["app"]["workspaces_dir"])
    workspaces_dir.mkdir(parents=True, exist_ok=True)
    artifacts_dir = resolve_path(cfg, cfg["app"]["artifacts_dir"])
    artifacts_dir.mkdir(parents=True, exist_ok=True)

    app.mount("/static", StaticFiles(directory=str(dashboard_dir)), name="static")
    app.mount("/workspaces", StaticFiles(directory=str(workspaces_dir), html=True), name="workspaces")

    from core.studio_api import mount_studio_v1

    mount_studio_v1(app, state, cfg)

    @app.get("/", response_class=HTMLResponse)
    def index() -> HTMLResponse:
        studio_idx = REPO_ROOT / "studio" / "index.html"
        if studio_idx.exists():
            return HTMLResponse(studio_idx.read_text(encoding="utf-8"))
        return HTMLResponse((dashboard_dir / "index.html").read_text(encoding="utf-8"))

    @app.get("/mission-control", response_class=HTMLResponse)
    def mission_control_index() -> HTMLResponse:
        return HTMLResponse((dashboard_dir / "index.html").read_text(encoding="utf-8"))

    @app.get("/api/status")
    def api_status() -> dict[str, Any]:
        state.lock_status = verify_lock_manifest()
        return {
            "app": cfg["app"]["name"],
            "codename": cfg["app"]["codename"],
            "act": state.current_act,
            "model": state.active_model,
            "lora": state.active_lora,
            "vision_enabled": state.vision_enabled,
            "preview_url": state.active_preview_url,
            "has_screenshot": bool(state.latest_screenshot_path and Path(state.latest_screenshot_path).exists()),
            "memory": _read_memory_telemetry(),
            "counts": state.db.summary_counts(),
            "lock": {
                "intact": state.lock_status["intact"],
                "files_verified": state.lock_status["files_verified"],
            },
        }

    @app.get("/api/skills")
    def api_skills() -> dict[str, Any]:
        return {"skills": state.db.list_skills()}

    @app.get("/api/experiences")
    def api_experiences() -> dict[str, Any]:
        return {"experiences": state.db.list_experiences(limit=50)}

    @app.get("/api/benchmarks")
    def api_benchmarks() -> dict[str, Any]:
        return {
            "runs": state.db.list_benchmark_runs(limit=30),
            "tasks": state.db.list_tasks(limit=25),
        }

    @app.get("/api/lock")
    def api_lock() -> dict[str, Any]:
        state.lock_status = verify_lock_manifest()
        return state.lock_status

    @app.get("/api/preview/screenshot")
    def api_preview_screenshot() -> FileResponse:
        p = Path(state.latest_screenshot_path) if state.latest_screenshot_path else None
        if not p or not p.exists():
            raise HTTPException(status_code=404, detail="No active screenshot yet")
        return FileResponse(str(p))

    @app.post("/api/events/push")
    def api_push_event(evt: EventIn) -> dict[str, Any]:
        payload = evt.model_dump()
        if evt.data:
            payload.update(evt.data)
        saved = state.push_event(payload)
        return {"ok": True, "event": saved}

    @app.post("/api/idle/run")
    def api_run_idle() -> dict[str, Any]:
        try:
            from core.idle_worker import DreamModeWorker

            worker = DreamModeWorker(cfg, state.db, event_cb=state.push_event)
            summary = worker.run_pass()
            return {"ok": True, "summary": summary}
        except ImportError:
            return {"ok": False, "error": "DreamModeWorker not installed yet"}

    @app.get("/api/events")
    async def api_events(request: Request) -> StreamingResponse:
        q: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=200)
        state.subscribers.add(q)

        async def gen() -> AsyncGenerator[str, None]:
            try:
                # Replay recent events on connect so dashboard never looks empty
                for past in list(state.events)[-40:]:
                    yield f"data: {json.dumps(past, ensure_ascii=False)}\n\n"
                while True:
                    if await request.is_disconnected():
                        break
                    try:
                        item = await asyncio.wait_for(q.get(), timeout=5.0)
                        yield f"data: {json.dumps(item, ensure_ascii=False)}\n\n"
                    except asyncio.TimeoutError:
                        hb = {"type": "heartbeat", "ts": time.time(), "memory": _read_memory_telemetry()}
                        yield f"data: {json.dumps(hb)}\n\n"
            finally:
                state.subscribers.discard(q)

        return StreamingResponse(gen(), media_type="text/event-stream")

    return app


app = create_app()


def cli() -> None:
    cfg = load_config()
    uvicorn.run(
        "core.main:app",
        host=cfg["app"].get("host", "127.0.0.1"),
        port=int(cfg["app"].get("port", 8000)),
        log_level="warning",
    )


if __name__ == "__main__":
    cli()
