"""InferenceBackend ABC — llama.cpp today, native Rust/MLX/Burn in v1.0."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class InferenceResponse:
    raw_text: str
    parsed_json: dict[str, Any] | None = None
    tokens_in: int = 0
    tokens_out: int = 0
    duration_ms: int = 0
    tokens_per_sec: float = 0.0
    model_name: str = ""
    adapter_name: str = ""
    extra: dict[str, Any] = field(default_factory=dict)


class InferenceBackend(ABC):
    """Abstract interface for local multimodal LLM inference."""

    @abstractmethod
    def health(self) -> dict[str, Any]:
        """Return backend readiness, loaded model, adapter, and memory stats."""

    @abstractmethod
    def complete_structured(
        self,
        messages: list[dict[str, Any]],
        json_schema: dict[str, Any],
        temperature: float = 0.2,
        max_tokens: int = 1600,
    ) -> InferenceResponse:
        """Run multimodal chat completion constrained strictly by json_schema."""

    @abstractmethod
    def swap_adapter(self, lora_path: str | None) -> bool:
        """Hot-swap or reload the active LoRA adapter (None = base model)."""
