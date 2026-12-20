"""Local privacy scrubber stripping secrets, API keys, emails, IPs, and user paths."""

from __future__ import annotations

import re
from typing import Any

_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    # API keys & bearer tokens
    (re.compile(r"\bAIza[0-9A-Za-z\-_]{20,}\b"), "[REDACTED_GOOGLE_KEY]"),
    (re.compile(r"\bsk-(?:proj-|ant-|or-v1-)?[0-9A-Za-z\-_]{16,}\b"), "[REDACTED_API_KEY]"),
    (re.compile(r"\bgsk_[0-9A-Za-z]{20,}\b"), "[REDACTED_GROQ_KEY]"),
    (re.compile(r"\b(?:ghp|gho|github_pat)_[0-9A-Za-z_]{16,}\b"), "[REDACTED_GITHUB_TOKEN]"),
    (re.compile(r"\bBearer\s+[0-9A-Za-z\-._~+/]+=*\b", re.I), "Bearer [REDACTED_TOKEN]"),
    (
        re.compile(r"(?i)(api[_-]?key|secret|token|password)\s*[:=]\s*['\"]?[A-Za-z0-9\-._/+]{8,}['\"]?"),
        r"\1=[REDACTED]",
    ),
    # Emails & IPv4
    (re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), "[REDACTED_EMAIL]"),
    (re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b"), "[REDACTED_IP]"),
    # Home / user absolute filesystem paths (Linux, macOS, Windows)
    (re.compile(r"/(?:home|Users)/[A-Za-z0-9._-]+(?:/[^\s'\"`,;)}\]]*)?"), "<WORKSPACE_PATH>"),
    (re.compile(r"[A-Za-z]:\\Users\\[A-Za-z0-9._-]+(?:\\[^\s'\"`,;)}\]]*)?"), "<WORKSPACE_PATH>"),
]


def scrub_text(text: str) -> str:
    if not text:
        return ""
    out = text
    for pat, repl in _PATTERNS:
        out = pat.sub(repl, out)
    return out


def scrub_payload(obj: Any) -> Any:
    if isinstance(obj, str):
        return scrub_text(obj)
    if isinstance(obj, list):
        return [scrub_payload(x) for x in obj]
    if isinstance(obj, dict):
        return {k: scrub_payload(v) for k, v in obj.items()}
    return obj
