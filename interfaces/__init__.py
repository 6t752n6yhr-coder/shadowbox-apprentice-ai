"""Abstract engine interfaces enabling a clean swap to v1.0 native Rust/MLX/Wasmtime."""

from .browser import BrowserController, BrowserState, DomSnapshot
from .inference import InferenceBackend, InferenceResponse
from .sandbox import CheckResult, SandboxBackend

__all__ = [
    "InferenceBackend",
    "InferenceResponse",
    "BrowserController",
    "BrowserState",
    "DomSnapshot",
    "SandboxBackend",
    "CheckResult",
]
