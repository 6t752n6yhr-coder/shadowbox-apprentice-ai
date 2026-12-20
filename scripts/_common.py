"""Shared helpers for the 4 resumable Shadowbox Act scripts."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import httpx

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from core.config import load_config, resolve_path
from core.llama_backend import LlamaServerBackend
from memory.db import MemoryDB


def init_runtime(config_path: str | None = None) -> tuple[dict[str, Any], MemoryDB, Path]:
    cfg = load_config(config_path)
    db = MemoryDB(
        resolve_path(cfg, cfg["memory"]["db_path"]),
        skills_dir=resolve_path(cfg, cfg["memory"]["skills_dir"]),
    )
    results_dir = resolve_path(cfg, cfg["app"]["artifacts_dir"])
    results_dir.mkdir(parents=True, exist_ok=True)
    return cfg, db, results_dir


def make_backend(cfg: dict[str, Any], lora_override: str | None = None) -> LlamaServerBackend:
    m = cfg["model"]
    lora = lora_override if lora_override is not None else (m.get("lora_path") or None)
    lora_resolved = resolve_path(cfg, lora) if lora else None
    mmproj = resolve_path(cfg, m["mmproj_path"]) if m.get("mmproj_path") else None
    return LlamaServerBackend(
        server_url=m["llama_server_url"],
        llama_server_bin=m["llama_server_bin"],
        gguf_path=resolve_path(cfg, m["gguf_path"]),
        mmproj_path=mmproj if (mmproj and mmproj.exists()) else None,
        lora_path=lora_resolved if (lora_resolved and lora_resolved.exists()) else None,
        ctx_size=int(m.get("ctx_size", 8192)),
        threads=int(m.get("threads", 4)),
        kv_cache_type_k=str(m.get("kv_cache_type_k", "q8_0")),
        kv_cache_type_v=str(m.get("kv_cache_type_v", "q8_0")),
        flash_attn=str(m.get("flash_attn", "on")),
        cache_reuse=int(m.get("cache_reuse", 256)),
        reasoning=str(m.get("reasoning", "off")),
        request_timeout_s=float(m.get("request_timeout_s", 180)),
    )


def push_mission_event(
    cfg: dict[str, Any],
    evt_type: str,
    message: str,
    act: str | None = None,
    channel: str | None = None,
    tool: str | None = None,
    data: dict[str, Any] | None = None,
) -> None:
    url = f"http://{cfg['app'].get('host', '127.0.0.1')}:{cfg['app'].get('port', 8000)}/api/events/push"
    payload = {
        "type": evt_type,
        "act": act,
        "channel": channel,
        "tool": tool,
        "message": message,
        "data": data or {},
    }
    try:
        httpx.post(url, json=payload, timeout=2.0)
    except Exception:
        pass


def save_json(path: Path, data: Any) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path
