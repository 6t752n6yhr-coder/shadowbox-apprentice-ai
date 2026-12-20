#!/usr/bin/env python3
"""Validates 100% ActionEnvelope JSON schema compliance on training JSONL and generates Golden Anchors."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from core.envelope import ActionEnvelope

SYSTEM_ANCHOR = (
    "You are Shadowbox (codename Apprentice), a compact multimodal local coding agent. "
    "Reply ONLY with ONE valid ActionEnvelope JSON object: "
    '{"thought":"...","channel":"code|browser_dom|browser_vision|memory|control","tool":"...","args":{...}}.'
)


def _env(thought: str, channel: str, tool: str, args: dict[str, Any]) -> str:
    obj = ActionEnvelope(thought=thought, channel=channel, tool=tool, args=args)  # type: ignore[arg-type]
    return json.dumps(obj.model_dump(), ensure_ascii=False)


def build_golden_anchors() -> list[dict[str, Any]]:
    """25%-mix anti-forgetting anchors covering grammar discipline, surgical diffs, CLI & web-form tasks."""
    anchors: list[dict[str, Any]] = [
        {
            "domain": "cli",
            "trace_kind": "golden_anchor",
            "reward_score": 1.0,
            "messages": [
                {"role": "system", "content": SYSTEM_ANCHOR},
                {"role": "user", "content": "Create a clean Python script sum_cli.py that prints the sum of numbers in a CSV column."},
                {"role": "assistant", "content": _env("Write sum_cli.py using Python stdlib csv and argparse.", "code", "write_file", {"path": "sum_cli.py", "content": "import argparse, csv\n\ndef main():\n    p = argparse.ArgumentParser()\n    p.add_argument('--input', required=True)\n    args = p.parse_args()\n    with open(args.input) as f:\n        total = sum(float(r['amount']) for r in csv.DictReader(f) if r.get('amount'))\n    print(round(total, 2))\n\nif __name__ == '__main__':\n    main()\n"})},
                {"role": "user", "content": '{"ok": true, "path": "sum_cli.py"}'},
                {"role": "assistant", "content": _env("Run static Python syntax check before finishing.", "code", "run_check", {"command": "auto-syntax", "check_type": "syntax"})},
                {"role": "user", "content": '{"ok": true, "exit_code": 0}'},
                {"role": "assistant", "content": _env("Syntax passed; finish cleanly.", "control", "finish_task", {"summary": "Created and verified sum_cli.py", "files_changed": ["sum_cli.py"]})},
            ],
        },
        {
            "domain": "web-app",
            "trace_kind": "golden_anchor",
            "reward_score": 1.0,
            "messages": [
                {"role": "system", "content": SYSTEM_ANCHOR},
                {"role": "user", "content": "Fix the email validation regex in form.js using a surgical diff and visually verify in the browser."},
                {"role": "assistant", "content": _env("Inspect form.js before editing.", "code", "read_file", {"path": "form.js", "start_line": 1, "end_line": 40})},
                {"role": "user", "content": '{"ok": true, "content": "1: function validEmail(e){ return e.includes(\\"@\\"); }"}'},
                {"role": "assistant", "content": _env("Apply a surgical diff requiring both @ and a domain dot.", "code", "apply_diff", {"path": "form.js", "search": 'return e.includes("@");', "replace": 'return /^[^\\s@]+@[^\\s@]+\\.[^\\s@]+$/.test(e);'})},
                {"role": "user", "content": '{"ok": true, "path": "form.js"}'},
                {"role": "assistant", "content": _env("Check JS syntax via run_check.", "code", "run_check", {"command": "auto-syntax", "check_type": "syntax"})},
                {"role": "user", "content": '{"ok": true, "exit_code": 0}'},
                {"role": "assistant", "content": _env("Open index.html in isolated browser to confirm 0 runtime errors.", "browser_dom", "browser_open", {"url_or_file": "index.html"})},
                {"role": "user", "content": '{"ok": true, "console_errors": [], "page_errors": []}'},
                {"role": "assistant", "content": _env("Capture screenshot to confirm rendered form looks clean.", "browser_vision", "browser_screenshot", {"wait_ms": 150})},
                {"role": "user", "content": '{"ok": true, "non_blank": true}'},
                {"role": "assistant", "content": _env("Validation fixed and visually verified.", "control", "finish_task", {"summary": "Fixed email validation with apply_diff and verified in browser.", "files_changed": ["form.js"]})},
            ],
        },
        {
            "domain": "html5-game",
            "trace_kind": "golden_anchor",
            "reward_score": 1.0,
            "messages": [
                {"role": "system", "content": SYSTEM_ANCHOR},
                {"role": "user", "content": "Build a dark-mode HTML5 Canvas arcade game with start screen, HUD, and clean restart."},
                {"role": "assistant", "content": _env("Load the compiled canvas-arcade-engine skill first to scaffold verified HUD, audio, and rAF loop.", "memory", "load_skill", {"skill_id": "canvas-arcade-engine", "variables": {"title": "Arcade Demo"}})},
                {"role": "user", "content": '{"ok": true, "skill_id": "canvas-arcade-engine", "workspace_files": ["index.html", "style.css", "engine.js"]}'},
                {"role": "assistant", "content": _env("Read word-capped experiences for canvas physics and restart hygiene.", "memory", "read_experiences", {"query": "canvas restart delta-time", "domain": "html5-game"})},
                {"role": "user", "content": '{"ok": true, "experiences": [{"rule": "Clamp dt <= 0.05 and cancelAnimationFrame before restarting."}]}'},
                {"role": "assistant", "content": _env("Verify syntax across workspace scripts.", "code", "run_check", {"command": "auto-syntax", "check_type": "syntax"})},
                {"role": "user", "content": '{"ok": true, "exit_code": 0}'},
                {"role": "assistant", "content": _env("Open game in isolated browser to check console errors.", "browser_dom", "browser_open", {"url_or_file": "index.html"})},
                {"role": "user", "content": '{"ok": true, "console_errors": [], "page_errors": []}'},
                {"role": "assistant", "content": _env("Click Start button to test interactive loop.", "browser_dom", "browser_interact", {"action": "click", "target": "#start-btn"})},
                {"role": "user", "content": '{"ok": true}'},
                {"role": "assistant", "content": _env("Inspect rendered canvas pixels via screenshot.", "browser_vision", "browser_screenshot", {"wait_ms": 200})},
                {"role": "user", "content": '{"ok": true, "non_blank": true, "console_errors": []}'},
                {"role": "assistant", "content": _env("All syntax and visual checks passed cleanly.", "control", "finish_task", {"summary": "Built and visually verified canvas arcade game.", "files_changed": ["game.js"]})},
            ],
        },
        {
            "domain": "general",
            "trace_kind": "golden_anchor",
            "reward_score": 1.0,
            "messages": [
                {"role": "system", "content": SYSTEM_ANCHOR},
                {"role": "user", "content": "Two local retries failed with TypeError: ctx.roundRect is not a function in legacy canvas helper. Escalate cleanly."},
                {"role": "assistant", "content": _env("Two local retries failed; call ask_for_help with a concise redacted question.", "control", "ask_for_help", {"problem_summary": "Canvas 2D ctx.roundRect fallback needed", "error_log": "TypeError: ctx.roundRect is not a function", "attempted_fixes": ["checked ctx init", "checked args"]})},
                {"role": "user", "content": '{"ok": true, "redacted": true, "answer": "Use standard ctx.fillRect or a manual arcTo helper for universal compatibility."}'},
                {"role": "assistant", "content": _env("Stage concise lesson for future canvas rendering.", "memory", "stage_experience", {"category": "bug_fix", "trigger": "Canvas roundRect compatibility", "rule": "Prefer ctx.fillRect or explicit arcTo path helper over ctx.roundRect."})},
                {"role": "user", "content": '{"ok": true}'},
                {"role": "assistant", "content": _env("Run syntax check.", "code", "run_check", {"command": "auto-syntax"})},
                {"role": "user", "content": '{"ok": true, "exit_code": 0}'},
                {"role": "assistant", "content": _env("Done.", "control", "finish_task", {"summary": "Replaced roundRect with portable fillRect helper."})},
            ],
        },
    ]
    return anchors


def validate_jsonl(path: Path) -> dict[str, Any]:
    total_rows = 0
    valid_turns = 0
    errors: list[str] = []
    if not path.exists():
        return {"ok": False, "error": f"File not found: {path}"}

    for idx, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        line = line.strip()
        if not line:
            continue
        total_rows += 1
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            errors.append(f"Line {idx}: invalid JSON ({exc})")
            continue
        msgs = row.get("messages")
        if not msgs and isinstance(row.get("positive"), dict):
            msgs = row["positive"].get("messages")
        if not msgs:
            continue
        for m_idx, m in enumerate(msgs):
            if m.get("role") == "assistant":
                try:
                    parsed = json.loads(m["content"])
                    ActionEnvelope.model_validate(parsed)
                    valid_turns += 1
                except Exception as exc:
                    errors.append(f"Line {idx} msg {m_idx}: invalid ActionEnvelope ({exc})")

    return {
        "ok": len(errors) == 0 and total_rows > 0,
        "rows": total_rows,
        "valid_assistant_turns": valid_turns,
        "errors": errors[:20],
    }


def write_golden_anchors(out_path: Path) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    anchors = build_golden_anchors()
    with out_path.open("w", encoding="utf-8") as f:
        for row in anchors:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return out_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate Shadowbox training JSONL and write golden anchors")
    parser.add_argument("--jsonl", help="Path to JSONL dataset to validate")
    parser.add_argument("--write-anchors", default="", help="Optional output path for golden_anchors.jsonl")
    args = parser.parse_args()

    if args.write_anchors:
        p = write_golden_anchors(Path(args.write_anchors))
        print(f"Wrote golden anchors -> {p}")
    if args.jsonl:
        res = validate_jsonl(Path(args.jsonl))
        print(json.dumps(res, indent=2))
        if not res["ok"]:
            sys.exit(1)


if __name__ == "__main__":
    main()
