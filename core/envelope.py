"""Zero-dependency ActionEnvelope schema & Pydantic model (safe for Colab GPU & local runtime)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

TOOL_NAMES = (
    "load_skill",
    "read_file",
    "write_file",
    "apply_diff",
    "run_check",
    "browser_open",
    "browser_inspect_dom",
    "browser_interact",
    "browser_screenshot",
    "read_experiences",
    "stage_experience",
    "ask_for_help",
    "finish_task",
)

CHANNEL_NAMES = ("code", "browser_dom", "browser_vision", "memory", "control")

ACTION_ENVELOPE_JSON_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["thought", "channel", "tool", "args"],
    "additionalProperties": False,
    "properties": {
        "thought": {
            "type": "string",
            "maxLength": 500,
            "description": "Concise reasoning for the next action. Never paste code blocks here.",
        },
        "channel": {
            "type": "string",
            "enum": list(CHANNEL_NAMES),
        },
        "tool": {
            "type": "string",
            "enum": list(TOOL_NAMES),
        },
        "args": {"type": "object"},
    },
}


class ActionEnvelope(BaseModel):
    thought: str = Field(..., max_length=500)
    channel: Literal["code", "browser_dom", "browser_vision", "memory", "control"]
    tool: Literal[
        "load_skill",
        "read_file",
        "write_file",
        "apply_diff",
        "run_check",
        "browser_open",
        "browser_inspect_dom",
        "browser_interact",
        "browser_screenshot",
        "read_experiences",
        "stage_experience",
        "ask_for_help",
        "finish_task",
    ]
    args: dict[str, Any] = Field(default_factory=dict)
