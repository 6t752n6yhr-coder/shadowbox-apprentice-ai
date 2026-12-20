"""Pluggable Cloud Teacher Router (Google AI Studio / Gemini Helium & Hydrogen, OpenRouter, Groq, OpenAI-compatible)."""

from __future__ import annotations

import os
import time
from dataclasses import dataclass
from typing import Any

import httpx

from core.scrubber import scrub_text

GEMINI_OPENAI_BASE = "https://generativelanguage.googleapis.com/v1beta/openai"


@dataclass
class TeacherResponse:
    ok: bool
    provider: str
    model: str
    content: str
    redacted: bool = True
    tokens_in: int = 0
    tokens_out: int = 0
    duration_ms: int = 0
    estimated_cost_usd: float = 0.0
    error: str | None = None


class TeacherRouter:
    """Routes redacted escalations and Shadow Tasks to a configured frontier API with budget cap."""

    def __init__(
        self,
        provider: str = "gemini",
        model: str = "gemini-helium",
        api_key_env: str = "GEMINI_API_KEY",
        base_url: str = "",
        daily_budget_usd: float = 5.0,
        max_tokens: int = 16384,
        fallback_model: str = "gemini-4-hydrogen",
        reasoning_effort: str = "low",
    ):
        self.provider = provider.lower().strip()
        self.model = model
        self.fallback_model = fallback_model
        self.api_key_env = api_key_env
        self.base_url = base_url.rstrip("/")
        self.daily_budget_usd = daily_budget_usd
        self.max_tokens = max_tokens
        self.reasoning_effort = reasoning_effort
        self.spent_usd = 0.0

    def _api_key(self) -> str:
        if self.provider == "gemini" and self.api_key_env == "GEMINI_API_KEY":
            # Support updated GEMINI_API_KEY2 when rotated in remote sandboxes, else standard GEMINI_API_KEY
            k2 = os.environ.get("GEMINI_API_KEY2", "").strip()
            if k2:
                return k2
        return os.environ.get(self.api_key_env, "").strip()

    @property
    def configured(self) -> bool:
        return bool(self._api_key())

    def check_connection(self) -> dict[str, Any]:
        """Verify live API connectivity via Bearer OpenAI-compatible endpoint and list matching models."""
        key = self._api_key()
        if not key:
            return {"ok": False, "provider": self.provider, "error": f"{self.api_key_env} is not set"}
        if self.provider != "gemini":
            return {"ok": True, "provider": self.provider, "model": self.model}
        try:
            r = httpx.get(
                f"{GEMINI_OPENAI_BASE}/models",
                headers={"Authorization": f"Bearer {key}"},
                timeout=20.0,
            )
            if r.status_code != 200:
                detail = r.text[:300]
                try:
                    detail = r.json().get("error", {}).get("message", detail)
                except Exception:
                    pass
                return {"ok": False, "provider": "gemini", "status_code": r.status_code, "error": detail}
            models = [m.get("id", "").replace("models/", "") for m in r.json().get("data", [])]
            gemini4 = [m for m in models if any(x in m for x in ("helium", "hydrogen", "neon", "carbon", "argon"))]
            return {
                "ok": True,
                "provider": "gemini",
                "model": self.model,
                "fallback_model": self.fallback_model,
                "total_models": len(models),
                "gemini4_models": gemini4,
            }
        except Exception as exc:
            return {"ok": False, "provider": "gemini", "error": str(exc)}

    def ask_help(
        self,
        problem_summary: str,
        error_log: str = "",
        attempted_fixes: list[Any] | None = None,
    ) -> dict[str, Any]:
        clean_prompt = scrub_text(
            f"Problem: {problem_summary}\n"
            f"Error log: {error_log[:1200]}\n"
            f"Attempted fixes: {attempted_fixes or []}\n"
            "Give a concise, concrete fix (<= 120 words)."
        )
        res = self.generate(clean_prompt, system="You are a concise senior debugging mentor.", max_tokens=1024)
        return {
            "ok": res.ok,
            "redacted": True,
            "provider": res.provider,
            "model": res.model,
            "answer": res.content,
            "error": res.error,
        }

    def _call_chat_completions(
        self,
        endpoint: str,
        model_id: str,
        key: str,
        system: str,
        clean_prompt: str,
        out_tokens: int,
        temperature: float,
    ) -> tuple[int, dict[str, Any] | None, str]:
        headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
        body: dict[str, Any] = {
            "model": model_id,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": clean_prompt},
            ],
            "max_tokens": out_tokens,
            "temperature": temperature,
        }
        if self.provider == "gemini" and self.reasoning_effort:
            body["reasoning_effort"] = self.reasoning_effort
        r = httpx.post(endpoint, headers=headers, json=body, timeout=240.0)
        if r.status_code == 200:
            return 200, r.json(), ""
        err = r.text[:400]
        try:
            j = r.json()
            if isinstance(j, list) and j:
                j = j[0]
            if isinstance(j, dict):
                err = j.get("error", {}).get("message", err)
        except Exception:
            pass
        return r.status_code, None, f"HTTP {r.status_code} ({model_id}): {err}"

    def generate(
        self,
        prompt: str,
        system: str = "You are a senior software engineer.",
        max_tokens: int | None = None,
        temperature: float = 0.2,
        scrub: bool = True,
    ) -> TeacherResponse:
        if self.spent_usd >= self.daily_budget_usd:
            return TeacherResponse(
                ok=False,
                provider=self.provider,
                model=self.model,
                content="",
                error=f"Daily teacher budget cap (${self.daily_budget_usd:.2f}) reached.",
            )

        clean_prompt = scrub_text(prompt) if scrub else prompt
        key = self._api_key()
        if not key:
            return TeacherResponse(
                ok=False,
                provider=self.provider,
                model=self.model,
                content="",
                error=f"Environment variable {self.api_key_env} is not set.",
            )

        # Ensure generous headroom for Gemini thinking + large module output (Helium/Hydrogen support 65K out)
        out_tokens = int(max_tokens or self.max_tokens)
        if self.provider == "gemini" and out_tokens < 24576:
            out_tokens = 24576

        t0 = time.monotonic()
        active_model = self.model
        tok_in = 0
        tok_out = 0

        try:
            endpoint = self.base_url or (
                f"{GEMINI_OPENAI_BASE}/chat/completions"
                if self.provider == "gemini"
                else "https://openrouter.ai/api/v1/chat/completions"
                if self.provider == "openrouter"
                else "https://api.groq.com/openai/v1/chat/completions"
                if self.provider == "groq"
                else "https://api.openai.com/openai/v1/chat/completions"
            )

            candidates = [self.model]
            if self.provider == "gemini" and self.fallback_model and self.fallback_model != self.model:
                candidates.append(self.fallback_model)

            last_err = ""
            data: dict[str, Any] | None = None
            for model_id in candidates:
                for attempt in range(4):
                    status, payload, err = self._call_chat_completions(
                        endpoint, model_id, key, system, clean_prompt, out_tokens, temperature
                    )
                    if status == 200 and payload is not None:
                        active_model = model_id
                        data = payload
                        break
                    last_err = err
                    if status == 429:
                        # If daily quota exceeded, switch immediately to fallback_model; if per-minute RPM, back off
                        if "PerDay" in err or "day" in err.lower() or attempt >= 2:
                            break
                        time.sleep(15.0 * (attempt + 1))
                        continue
                    if status in (500, 502, 503, 504) and attempt < 3:
                        time.sleep(3.0 * (attempt + 1))
                        continue
                    if status == 404:
                        break
                    return TeacherResponse(
                        ok=False,
                        provider=self.provider,
                        model=model_id,
                        content="",
                        redacted=scrub,
                        duration_ms=int((time.monotonic() - t0) * 1000),
                        error=last_err,
                    )
                if data is not None:
                    break

            if data is None:
                return TeacherResponse(
                    ok=False,
                    provider=self.provider,
                    model=active_model,
                    content="",
                    redacted=scrub,
                    duration_ms=int((time.monotonic() - t0) * 1000),
                    error=last_err or "Teacher API request failed",
                )

            text = str((data.get("choices") or [{}])[0].get("message", {}).get("content") or "")
            usage = data.get("usage") or {}
            tok_in = int(usage.get("prompt_tokens") or 0)
            tok_out = int(usage.get("completion_tokens") or 0)

            est = round((tok_in * 1.50 + tok_out * 7.50) / 1_000_000.0, 5) if (tok_in or tok_out) else 0.02
            self.spent_usd += est
            return TeacherResponse(
                ok=True,
                provider=self.provider,
                model=active_model,
                content=text,
                redacted=scrub,
                tokens_in=tok_in,
                tokens_out=tok_out,
                duration_ms=int((time.monotonic() - t0) * 1000),
                estimated_cost_usd=est,
            )
        except Exception as exc:
            return TeacherResponse(
                ok=False,
                provider=self.provider,
                model=active_model,
                content="",
                redacted=scrub,
                duration_ms=int((time.monotonic() - t0) * 1000),
                error=str(exc),
            )
