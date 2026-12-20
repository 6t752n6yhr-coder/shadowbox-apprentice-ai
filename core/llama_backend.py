"""Multimodal llama-server InferenceBackend (llama.cpp + mmproj + strict JSON Schema)."""

from __future__ import annotations

import json
import os
import subprocess
import time
from pathlib import Path
from typing import Any

import httpx
import psutil

from interfaces.inference import InferenceBackend, InferenceResponse


class LlamaServerBackend(InferenceBackend):
    """OpenAI-compatible client & process manager for multimodal llama-server."""

    def __init__(
        self,
        server_url: str = "http://127.0.0.1:8081",
        llama_server_bin: str = "/home/antigravity/tools/llama.cpp/llama-server",
        gguf_path: str | Path = "models/Qwen3.5-4B-Q4_K_M.gguf",
        mmproj_path: str | Path | None = "models/mmproj-F16.gguf",
        lora_path: str | Path | None = None,
        ctx_size: int = 8192,
        threads: int = 4,
        kv_cache_type_k: str = "q8_0",
        kv_cache_type_v: str = "q8_0",
        flash_attn: str = "on",
        cache_reuse: int = 256,
        reasoning: str = "off",
        request_timeout_s: float = 180.0,
    ):
        self.server_url = server_url.rstrip("/")
        self.llama_server_bin = llama_server_bin
        self.gguf_path = Path(gguf_path)
        self.mmproj_path = Path(mmproj_path) if mmproj_path else None
        self.lora_path = Path(lora_path) if lora_path else None
        self.ctx_size = ctx_size
        self.threads = threads
        self.kv_cache_type_k = kv_cache_type_k
        self.kv_cache_type_v = kv_cache_type_v
        self.flash_attn = flash_attn
        self.cache_reuse = cache_reuse
        self.reasoning = reasoning
        self.request_timeout_s = request_timeout_s
        self._proc: subprocess.Popen[bytes] | None = None
        self._client = httpx.Client(timeout=request_timeout_s)

    def _port_from_url(self) -> int:
        try:
            return int(self.server_url.rsplit(":", 1)[1].split("/")[0])
        except Exception:
            return 8081

    def start_server(self, wait_timeout_s: float = 90.0) -> bool:
        """Start llama-server subprocess if not already healthy."""
        if self.is_healthy():
            return True
        bin_path = Path(self.llama_server_bin)
        if not bin_path.exists():
            raise FileNotFoundError(f"llama-server binary not found at {bin_path}")
        if not self.gguf_path.exists():
            raise FileNotFoundError(f"GGUF model not found at {self.gguf_path}")

        port = self._port_from_url()
        cmd = [
            str(bin_path),
            "-m",
            str(self.gguf_path),
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "-c",
            str(self.ctx_size),
            "-t",
            str(self.threads),
            "--cache-type-k",
            self.kv_cache_type_k,
            "--cache-type-v",
            self.kv_cache_type_v,
            "--flash-attn",
            self.flash_attn,
            "--cache-reuse",
            str(self.cache_reuse),
            "--reasoning",
            self.reasoning,
            "--jinja",
        ]
        if self.mmproj_path and self.mmproj_path.exists():
            cmd.extend(["--mmproj", str(self.mmproj_path)])
        if self.lora_path and self.lora_path.exists():
            cmd.extend(["--lora", str(self.lora_path)])

        env = os.environ.copy()
        lib_dir = str(bin_path.parent)
        env["LD_LIBRARY_PATH"] = f"{lib_dir}:{env.get('LD_LIBRARY_PATH', '')}".rstrip(":")

        log_path = self.gguf_path.parent / "llama_server.log"
        self._log_file = log_path.open("wb")
        self._proc = subprocess.Popen(
            cmd,
            stdout=self._log_file,
            stderr=subprocess.STDOUT,
            env=env,
        )

        deadline = time.monotonic() + wait_timeout_s
        while time.monotonic() < deadline:
            if self._proc.poll() is not None:
                tail = log_path.read_text(encoding="utf-8", errors="replace")[-1500:]
                raise RuntimeError(f"llama-server exited early ({self._proc.returncode}):\n{tail}")
            if self.is_healthy():
                return True
            time.sleep(0.6)
        raise TimeoutError(f"llama-server did not become healthy within {wait_timeout_s}s")

    def stop_server(self) -> None:
        if self._proc is not None:
            self._proc.terminate()
            try:
                self._proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self._proc.kill()
            self._proc = None
        if hasattr(self, "_log_file") and self._log_file:
            try:
                self._log_file.close()
            except Exception:
                pass

    def is_healthy(self) -> bool:
        try:
            r = self._client.get(f"{self.server_url}/health", timeout=3.0)
            return r.status_code == 200 and r.json().get("status") == "ok"
        except Exception:
            return False

    def server_ram_mb(self) -> float:
        if self._proc is not None and self._proc.poll() is None:
            try:
                return round(psutil.Process(self._proc.pid).memory_info().rss / (1024 * 1024), 1)
            except Exception:
                pass
        for proc in psutil.process_iter(["name", "memory_info"]):
            if proc.info.get("name") == "llama-server" and proc.info.get("memory_info"):
                return round(proc.info["memory_info"].rss / (1024 * 1024), 1)
        return 0.0

    def health(self) -> dict[str, Any]:
        return {
            "healthy": self.is_healthy(),
            "server_url": self.server_url,
            "model_name": self.gguf_path.name,
            "vision_enabled": bool(self.mmproj_path and self.mmproj_path.exists()),
            "adapter_name": self.lora_path.name if (self.lora_path and self.lora_path.exists()) else "none",
            "server_ram_mb": self.server_ram_mb(),
        }

    def swap_adapter(self, lora_path: str | None) -> bool:
        self.lora_path = Path(lora_path) if lora_path else None
        if self._proc is not None:
            self.stop_server()
            return self.start_server()
        return True

    def complete_structured(
        self,
        messages: list[dict[str, Any]],
        json_schema: dict[str, Any],
        temperature: float = 0.2,
        max_tokens: int = 1600,
    ) -> InferenceResponse:
        payload: dict[str, Any] = {
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "chat_template_kwargs": {"enable_thinking": False},
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": "shadowbox_action",
                    "strict": True,
                    "schema": json_schema,
                },
            },
        }
        t0 = time.monotonic()
        resp = self._client.post(f"{self.server_url}/v1/chat/completions", json=payload)
        resp.raise_for_status()
        dt_ms = int((time.monotonic() - t0) * 1000)
        data = resp.json()
        raw_text = data["choices"][0]["message"].get("content") or ""
        usage = data.get("usage") or {}
        tok_in = int(usage.get("prompt_tokens") or 0)
        tok_out = int(usage.get("completion_tokens") or 0)
        timings = data.get("timings") or {}
        tps = float(timings.get("predicted_per_second") or 0.0)
        if tps == 0.0 and dt_ms > 0 and tok_out > 0:
            tps = round(tok_out / (dt_ms / 1000.0), 2)

        parsed = None
        try:
            parsed = json.loads(raw_text)
        except json.JSONDecodeError:
            # Fallback extraction if stray whitespace/markdown wrapped the JSON
            start = raw_text.find("{")
            end = raw_text.rfind("}")
            if start != -1 and end > start:
                try:
                    parsed = json.loads(raw_text[start : end + 1])
                except json.JSONDecodeError:
                    parsed = None

        return InferenceResponse(
            raw_text=raw_text,
            parsed_json=parsed,
            tokens_in=tok_in,
            tokens_out=tok_out,
            duration_ms=dt_ms,
            tokens_per_sec=round(tps, 2),
            model_name=self.gguf_path.name,
            adapter_name=self.lora_path.name if self.lora_path else "none",
        )

    def complete_text(
        self,
        messages: list[dict[str, Any]],
        temperature: float = 0.2,
        max_tokens: int = 3600,
    ) -> InferenceResponse:
        """Run free-form code/text completion without JSON string escaping overhead."""
        payload: dict[str, Any] = {
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "chat_template_kwargs": {"enable_thinking": False},
        }
        t0 = time.monotonic()
        resp = self._client.post(f"{self.server_url}/v1/chat/completions", json=payload)
        resp.raise_for_status()
        dt_ms = int((time.monotonic() - t0) * 1000)
        data = resp.json()
        raw_text = data["choices"][0]["message"].get("content") or ""
        usage = data.get("usage") or {}
        tok_in = int(usage.get("prompt_tokens") or 0)
        tok_out = int(usage.get("completion_tokens") or 0)
        timings = data.get("timings") or {}
        tps = float(timings.get("predicted_per_second") or 0.0)
        if tps == 0.0 and dt_ms > 0 and tok_out > 0:
            tps = round(tok_out / (dt_ms / 1000.0), 2)

        return InferenceResponse(
            raw_text=raw_text,
            parsed_json=None,
            tokens_in=tok_in,
            tokens_out=tok_out,
            duration_ms=dt_ms,
            tokens_per_sec=round(tps, 2),
            model_name=self.gguf_path.name,
            adapter_name=self.lora_path.name if self.lora_path else "none",
        )
