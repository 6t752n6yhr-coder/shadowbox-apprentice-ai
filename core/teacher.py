"""Pluggable Cloud Teacher Router (Google AI Studio / Gemini, OpenRouter, Groq, OpenAI-compatible)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any

import httpx

from core.scrubber import scrub_text


@dataclass
class TeacherResponse:
    ok: bool
    provider: str
    model: str
    content: str
    redacted: bool = True
    estimated_cost_usd: float = 0.0
    error: str | None = None


class TeacherRouter:
    """Routes redacted escalations and Shadow Tasks to a configured frontier API with budget cap."""

    def __init__(
        self,
        provider: str = "gemini",
        model: str = "gemini-2.5-pro",
        api_key_env: str = "GEMINI_API_KEY",
        base_url: str = "",
        daily_budget_usd: float = 5.0,
        max_tokens: int = 4096,
    ):
        self.provider = provider.lower().strip()
        self.model = model
        self.api_key_env = api_key_env
        self.base_url = base_url.rstrip("/")
        self.daily_budget_usd = daily_budget_usd
        self.max_tokens = max_tokens
        self.spent_usd = 0.0

    def _api_key(self) -> str:
        return os.environ.get(self.api_key_env, "").strip()

    @property
    def configured(self) -> bool:
        return bool(self._api_key())

    def ask_help(self, problem_summary: str, error_log: str = "", attempted_fixes: list[Any] | None = None) -> dict[str, Any]:
        clean_prompt = scrub_text(
            f"Problem: {problem_summary}\n"
            f"Error log: {error_log[:1200]}\n"
            f"Attempted fixes: {attempted_fixes or []}\n"
            "Give a concise, concrete fix (<= 120 words)."
        )
        res = self.generate(clean_prompt, system="You are a concise senior debugging mentor.")
        return {
            "ok": res.ok,
            "redacted": True,
            "provider": res.provider,
            "model": res.model,
            "answer": res.content,
            "error": res.error,
        }

    def generate(self, prompt: str, system: str = "You are a senior software engineer.") -> TeacherResponse:
        if self.spent_usd >= self.daily_budget_usd:
            return TeacherResponse(
                ok=False,
                provider=self.provider,
                model=self.model,
                content="",
                error=f"Daily teacher budget cap (${self.daily_budget_usd:.2f}) reached.",
            )

        clean_prompt = scrub_text(prompt)
        key = self._api_key()
        if not key:
            return TeacherResponse(
                ok=False,
                provider=self.provider,
                model=self.model,
                content="",
                error=f"Environment variable {self.api_key_env} is not set.",
            )

        try:
            if self.provider == "gemini":
                url = (
                    f"https://generativelanguage.googleapis.com/v1beta/models/"
                    f"{self.model}:generateContent?key={key}"
                )
                body = {
                    "system_instruction": {"parts": [{"text": system}]},
                    "contents": [{"role": "user", "parts": [{"text": clean_prompt}]}],
                    "generationConfig": {"maxOutputTokens": self.max_tokens, "temperature": 0.2},
                }
                r = httpx.post(url, json=body, timeout=90.0)
                r.raise_for_status()
                data = r.json()
                text = data["candidates"][0]["content"]["parts"][0]["text"]
            else:
                endpoint = self.base_url or (
                    "https://openrouter.ai/api/v1/chat/completions"
                    if self.provider == "openrouter"
                    else "https://api.groq.com/openai/v1/chat/completions"
                    if self.provider == "groq"
                    else "https://api.openai.com/v1/chat/completions"
                )
                headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
                body = {
                    "model": self.model,
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": clean_prompt},
                    ],
                    "max_tokens": self.max_tokens,
                    "temperature": 0.2,
                }
                r = httpx.post(endpoint, headers=headers, json=body, timeout=90.0)
                r.raise_for_status()
                data = r.json()
                text = data["choices"][0]["message"]["content"]

            est = 0.01
            self.spent_usd += est
            return TeacherResponse(
                ok=True,
                provider=self.provider,
                model=self.model,
                content=text,
                estimated_cost_usd=est,
            )
        except Exception as exc:
            return TeacherResponse(
                ok=False,
                provider=self.provider,
                model=self.model,
                content="",
                error=str(exc),
            )
