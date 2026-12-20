#!/usr/bin/env python3
"""Shadowbox (Apprentice AI V1.0) Unified Cross-Platform CLI.

Commands:
  shadowbox doctor                  Check hardware, models, llama.cpp, Node.js, and browser readiness
  shadowbox setup                   Auto-provision llama.cpp + Qwen3.5-4B + mmproj + forged LoRA
  shadowbox up [--no-browser]       Start local llama-server + Shadowbox Studio V1.0 desktop app
  shadowbox run "<prompt>"          Run a single task with multimodal visual verification
  shadowbox orchestrate "<goal>"    Auto-plan and build a multi-module long-horizon project
  shadowbox dream                   Run Dream Mode (Contrastive Compile + Security Gate + GC)
  shadowbox hooks install           Install IDE Shadow Observer hooks (Claude Code / Git watcher)
"""

from __future__ import annotations

import argparse
import json
import sys
import threading
import time
from pathlib import Path

import uvicorn

REPO_ROOT = Path(__file__).resolve().parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from core.bootstrap import (
    detect_hardware,
    launch_native_app_window,
    provision_llama_cpp,
    provision_models,
    resolve_llama_server_bin,
    run_health_diagnostics,
)
from core.config import load_config, resolve_path
from core.executor import ShadowboxExecutor
from core.idle_worker import DreamModeWorker
from core.llama_backend import LlamaServerBackend
from core.orchestrator import LongHorizonOrchestrator
from core.teacher import TeacherRouter
from memory.db import MemoryDB


def _progress_bar(label: str, done: int, total: int) -> None:
    if total > 0:
        pct = min(100.0, done * 100.0 / total)
        print(f"\r  Downloading {label}: {done/(1024*1024):.1f} / {total/(1024*1024):.1f} MB ({pct:.1f}%)", end="", flush=True)
    else:
        print(f"\r  Downloading {label}: {done/(1024*1024):.1f} MB", end="", flush=True)


def _make_runtime(cfg: dict):
    db = MemoryDB(
        resolve_path(cfg, cfg["memory"]["db_path"]),
        skills_dir=resolve_path(cfg, cfg["memory"]["skills_dir"]),
    )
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
        kv_cache_type_k=str(m.get("kv_cache_type_k", "q8_0")),
        kv_cache_type_v=str(m.get("kv_cache_type_v", "q8_0")),
        flash_attn=str(m.get("flash_attn", "on")),
        cache_reuse=int(m.get("cache_reuse", 256)),
        reasoning=str(m.get("reasoning", "off")),
        request_timeout_s=float(m.get("request_timeout_s", 480)),
    )
    tcfg = cfg.get("teacher", {})
    teacher = TeacherRouter(
        provider=str(tcfg.get("provider", "gemini")),
        model=str(tcfg.get("model", "gemini-helium")),
        fallback_model=str(tcfg.get("fallback_model", "gemini-4-hydrogen")),
        api_key_env=str(tcfg.get("api_key_env", "GEMINI_API_KEY")),
        base_url=str(tcfg.get("base_url", "")),
        daily_budget_usd=float(tcfg.get("daily_budget_usd", 5.0)),
        max_tokens=int(tcfg.get("max_tokens", 16384)),
    )
    return db, backend, teacher


def cmd_doctor(args: argparse.Namespace) -> int:
    diag = run_health_diagnostics()
    print(json.dumps(diag, indent=2))
    return 0 if diag["ready"] else 1


def cmd_setup(args: argparse.Namespace) -> int:
    cfg = load_config()
    hw = detect_hardware()
    print(f"Shadowbox V1.0 Auto-Setup — {hw.os_name}/{hw.arch} | {hw.gpu_name} | {hw.ram_total_gb} GB RAM")
    if not resolve_llama_server_bin(cfg) or args.force_bin:
        print("\n[1/2] Provisioning prebuilt llama.cpp server...")
        bin_path = provision_llama_cpp(hw=hw, progress_cb=_progress_bar)
        print(f"\n  Installed llama-server at: {bin_path}")
    else:
        print(f"\n[1/2] llama-server already installed: {resolve_llama_server_bin(cfg)}")

    print("\n[2/2] Checking local Qwen3.5-4B + mmproj-F16 + LoRA assets...")
    res = provision_models(include_lora=not args.no_lora, progress_cb=_progress_bar)
    print("\n  Models status:", json.dumps(res, indent=2))
    print("\nSetup complete! Launch Shadowbox Studio with: python shadowbox_cli.py up")
    return 0


def cmd_up(args: argparse.Namespace) -> int:
    cfg = load_config()
    _, backend, _ = _make_runtime(cfg)
    host = cfg["app"].get("host", "127.0.0.1")
    port = int(args.port or cfg["app"].get("port", 8000))
    url = f"http://{host}:{port}"

    if not args.no_model and not backend.is_healthy():
        if backend.gguf_path.exists() and Path(backend.llama_server_bin).exists():
            print(f"Starting local multimodal inference engine ({backend.gguf_path.name})...", flush=True)
            backend.start_server()
        else:
            print("Note: Local model or llama-server missing; launching Studio UI so you can run One-Click Setup.", flush=True)

    if not args.no_browser:
        def _open_when_ready() -> None:
            time.sleep(1.4)
            launch_native_app_window(url)

        threading.Thread(target=_open_when_ready, daemon=True).start()

    print(f"Shadowbox Studio V1.0 live at {url}", flush=True)
    try:
        uvicorn.run("core.main:app", host=host, port=port, log_level="warning")
    finally:
        backend.stop_server()
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    cfg = load_config()
    db, backend, teacher = _make_runtime(cfg)
    if not backend.is_healthy():
        backend.start_server()
    ex = ShadowboxExecutor(
        backend=backend,
        db=db,
        workspaces_root=resolve_path(cfg, cfg["app"]["workspaces_dir"]),
        browser_executable=cfg["browser"]["executable_path"],
        max_steps=int(cfg["executor"].get("max_steps", 18)),
        help_callback=teacher.ask_help if teacher.configured else None,
    )
    rep = ex.run_task(prompt=args.prompt, domain=args.domain, use_memory=not args.cold)
    print(json.dumps({"task_id": rep.task_id, "passed_gate": rep.passed_gate, "steps": rep.steps, "files": rep.files_changed}, indent=2))
    return 0 if rep.passed_gate else 1


def cmd_orchestrate(args: argparse.Namespace) -> int:
    cfg = load_config()
    db, backend, teacher = _make_runtime(cfg)
    if args.mode == "local" and not backend.is_healthy():
        backend.start_server()
    orch = LongHorizonOrchestrator(
        db=db,
        workspaces_root=resolve_path(cfg, cfg["app"]["workspaces_dir"]),
        local_backend=backend,
        teacher=teacher,
    )
    spec = orch.plan_architecture(goal=args.goal, domain=args.domain, mode=args.mode)
    rep = orch.run_project(spec, mode=args.mode, use_memory=not args.cold)
    print(json.dumps({"project_id": rep.project_id, "modules": f"{rep.completed_modules}/{rep.total_modules}", "bytes": rep.total_bytes, "bundle": rep.bundle_path}, indent=2))
    return 0 if rep.passed_all_modules else 1


def cmd_dream(args: argparse.Namespace) -> int:
    cfg = load_config()
    db, _, _ = _make_runtime(cfg)
    worker = DreamModeWorker(cfg, db)
    summary = worker.run_pass()
    print(json.dumps(summary, indent=2))
    return 0


def main() -> int:
    p = argparse.ArgumentParser(prog="shadowbox", description="Shadowbox (Apprentice AI V1.0) CLI")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("doctor", help="Inspect hardware, models, and environment health").set_defaults(func=cmd_doctor)

    sp_setup = sub.add_parser("setup", help="Auto-download llama.cpp + Qwen3.5-4B + mmproj + LoRA")
    sp_setup.add_argument("--force-bin", action="store_true")
    sp_setup.add_argument("--no-lora", action="store_true")
    sp_setup.set_defaults(func=cmd_setup)

    sp_up = sub.add_parser("up", help="Launch local engine + Shadowbox Studio desktop window")
    sp_up.add_argument("--port", type=int, default=8000)
    sp_up.add_argument("--no-browser", action="store_true")
    sp_up.add_argument("--no-model", action="store_true")
    sp_up.set_defaults(func=cmd_up)

    sp_run = sub.add_parser("run", help="Run a single multimodal coding task")
    sp_run.add_argument("prompt")
    sp_run.add_argument("--domain", default="web-app")
    sp_run.add_argument("--cold", action="store_true")
    sp_run.set_defaults(func=cmd_run)

    sp_orch = sub.add_parser("orchestrate", help="Plan and build a multi-module long-horizon project")
    sp_orch.add_argument("goal")
    sp_orch.add_argument("--domain", default="web-app")
    sp_orch.add_argument("--mode", choices=["local", "teacher"], default="local")
    sp_orch.add_argument("--cold", action="store_true")
    sp_orch.set_defaults(func=cmd_orchestrate)

    sub.add_parser("dream", help="Run Dream Mode compilation + security gate + GC").set_defaults(func=cmd_dream)

    args = p.parse_args()
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
