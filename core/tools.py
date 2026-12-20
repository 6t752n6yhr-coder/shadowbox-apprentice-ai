"""Strict Action Envelope JSON Schema, Pydantic models, and 13-tool dispatcher + Quality Gate."""

from __future__ import annotations

import json
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from core.browser_env import PlaywrightBrowserEnv, check_non_blank_png
from core.envelope import (
    ACTION_ENVELOPE_JSON_SCHEMA,
    CHANNEL_NAMES,
    TOOL_NAMES,
    ActionEnvelope,
)
from core.sandbox_env import SandboxEnv
from core.visual_buffer import RollingVisualBuffer
from memory.db import MemoryDB, enforce_word_cap


@dataclass
class TaskExecutionState:
    domain: str = "general"
    require_visual_gate: bool = True
    require_interactive_gate: bool = False
    static_check_passed: bool = False
    browser_opened: bool = False
    browser_interactions: int = 0
    visual_verified: bool = False
    visual_non_blank: bool = False
    last_console_errors: int = 0
    last_page_errors: int = 0
    consecutive_failures: int = 0
    local_retries: int = 0
    escalated: bool = False
    finished: bool = False
    finish_summary: str = ""
    loaded_skills: list[str] = field(default_factory=list)
    used_experience_ids: list[int] = field(default_factory=list)
    staged_experiences: list[dict[str, str]] = field(default_factory=list)
    files_changed: list[str] = field(default_factory=list)


class ToolDispatcher:
    """Executes all 13 Shadowbox tools safely and enforces Laws #1, #3, #4, #5."""

    def __init__(
        self,
        sandbox: SandboxEnv,
        browser: PlaywrightBrowserEnv,
        visual_buffer: RollingVisualBuffer,
        db: MemoryDB,
        state: TaskExecutionState,
        min_retries_before_help: int = 2,
        help_callback: Any = None,
    ):
        self.sandbox = sandbox
        self.browser = browser
        self.visual_buffer = visual_buffer
        self.db = db
        self.state = state
        self.min_retries_before_help = min_retries_before_help
        self.help_callback = help_callback

    def execute(self, action: ActionEnvelope) -> dict[str, Any]:
        tool = action.tool
        args = action.args or {}
        try:
            handler = getattr(self, f"_tool_{tool}")
            return handler(args)
        except Exception as exc:
            return {"ok": False, "tool": tool, "error": f"{type(exc).__name__}: {exc}"}

    # ---- Memory Tools ----

    def _tool_load_skill(self, args: dict[str, Any]) -> dict[str, Any]:
        skill_id = str(args.get("skill_id") or args.get("name") or "").strip()
        if not skill_id:
            return {"ok": False, "error": "load_skill requires skill_id"}
        skill = self.db.get_skill(skill_id)
        if not skill:
            avail = [s["skill_id"] for s in self.db.list_skills(("active", "probation"))]
            return {"ok": False, "error": f"Unknown skill_id {skill_id!r}. Available: {avail}"}
        if not skill["security_scan_passed"]:
            return {"ok": False, "error": f"Skill {skill_id!r} failed security gate and is blocked."}

        folder = Path(skill["folder_path"])
        skill_md_path = folder / "SKILL.md"
        skill_md = skill_md_path.read_text(encoding="utf-8") if skill_md_path.exists() else ""

        scaffold_output = ""
        scaffold_script = folder / "scaffold.py"
        variables = args.get("variables") or args.get("parameters") or {}
        if scaffold_script.exists():
            cmd = [
                sys.executable,
                str(scaffold_script),
                "--dest",
                str(self.sandbox.workspace_dir),
                "--vars",
                json.dumps(variables),
            ]
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=20, check=False)
            scaffold_output = (res.stdout + "\n" + res.stderr).strip()[:800]
            if res.returncode != 0:
                return {"ok": False, "error": f"scaffold.py failed: {scaffold_output}"}

        if skill_id not in self.state.loaded_skills:
            self.state.loaded_skills.append(skill_id)

        return {
            "ok": True,
            "skill_id": skill_id,
            "name": skill["name"],
            "visual_check_hint": skill.get("visual_check_hint") or "",
            "workspace_files": self.sandbox.list_files(),
            "scaffold_output": scaffold_output,
            "skill_md": skill_md[:7600],
        }

    def _tool_read_experiences(self, args: dict[str, Any]) -> dict[str, Any]:
        query = str(args.get("query") or "")
        domain = args.get("domain") or self.state.domain
        limit = min(int(args.get("limit") or 6), 10)
        rows = self.db.search_experiences(query=query, domain=domain, limit=limit)
        for r in rows:
            if r["id"] not in self.state.used_experience_ids:
                self.state.used_experience_ids.append(int(r["id"]))
        return {
            "ok": True,
            "count": len(rows),
            "experiences": [
                {
                    "id": r["id"],
                    "category": r["category"],
                    "trigger": r["trigger_context"],
                    "rule": r["action_rule"],
                    "why": r.get("why_rationale") or "",
                    "net_value": round(float(r["net_value_score"]), 2),
                }
                for r in rows
            ],
        }

    def _tool_stage_experience(self, args: dict[str, Any]) -> dict[str, Any]:
        category = str(args.get("category") or "bug_fix").strip()
        if category not in {"contrastive_why", "bug_fix", "visual_check", "preference"}:
            category = "bug_fix"
        trigger = str(args.get("trigger") or args.get("trigger_context") or "").strip()[:160]
        raw_rule = str(args.get("rule") or args.get("action_rule") or "").strip()
        if not trigger or not raw_rule:
            return {"ok": False, "error": "stage_experience requires trigger and rule"}
        rule = enforce_word_cap(raw_rule, max_words=45, max_chars=320)
        entry = {
            "category": category,
            "domain": self.state.domain,
            "trigger_context": trigger,
            "action_rule": rule,
            "why_rationale": str(args.get("why") or "")[:240],
        }
        self.state.staged_experiences.append(entry)
        return {
            "ok": True,
            "staged_count": len(self.state.staged_experiences),
            "rule_capped": rule,
            "note": "Staged in probation; promoted to permanent memory only if task passes final verification.",
        }

    # ---- Code & Sandbox Tools ----

    def _tool_read_file(self, args: dict[str, Any]) -> dict[str, Any]:
        path = str(args.get("path") or "").strip()
        start_line = int(args.get("start_line") or 1)
        end_line = args.get("end_line")
        end_line_int = int(end_line) if end_line is not None else None
        content = self.sandbox.read_file(path, start_line=start_line, end_line=end_line_int)
        return {"ok": True, "path": path, "content": content[:5000]}

    def _tool_write_file(self, args: dict[str, Any]) -> dict[str, Any]:
        path = str(args.get("path") or "").strip()
        raw = args.get("content")
        if raw is None or raw == "":
            raw = args.get("code") or args.get("text") or ""
        content = str(raw)
        if not path:
            return {"ok": False, "error": "write_file requires non-empty 'path'."}
        if not content.strip():
            return {
                "ok": False,
                "error": (
                    f"write_file refused to write 0 bytes to {path!r}. "
                    "Pass full source code in args.content, OR use read_file + apply_diff(path, search, replace) for targeted fixes."
                ),
            }
        info = self.sandbox.write_file(path, content)
        if path not in self.state.files_changed:
            self.state.files_changed.append(path)
        # Writing new code invalidates previous check until re-verified
        self.state.static_check_passed = False
        self.state.visual_verified = False

        extra: dict[str, Any] = {}
        target = self.sandbox._resolve_safe_path(path)
        if path.endswith(".js"):
            chk = subprocess.run(["node", "--check", str(target)], capture_output=True, text=True, timeout=10, check=False)
            extra["syntax_ok"] = chk.returncode == 0
            if chk.returncode != 0:
                extra["syntax_error"] = SandboxEnv._format_node_error(chk.stderr or chk.stdout)
        elif path.endswith(".py"):
            chk = subprocess.run([sys.executable, "-m", "py_compile", str(target)], capture_output=True, text=True, timeout=10, check=False)
            extra["syntax_ok"] = chk.returncode == 0
            if chk.returncode != 0:
                extra["syntax_error"] = (chk.stderr or chk.stdout).strip()[:300]
        return {"ok": True, **info, **extra}

    def _tool_apply_diff(self, args: dict[str, Any]) -> dict[str, Any]:
        path = str(args.get("path") or "").strip()
        search = str(args.get("search") or "")
        replace = str(args.get("replace") or "")
        target = self.sandbox._resolve_safe_path(path) if path else None
        prev_content = target.read_text(encoding="utf-8") if (target and target.exists()) else None
        res = self.sandbox.apply_diff(path, search, replace)
        if res.get("ok"):
            if path.endswith(".js") and target is not None and prev_content is not None:
                chk = subprocess.run(["node", "--check", str(target)], capture_output=True, text=True, timeout=10, check=False)
                if chk.returncode != 0:
                    target.write_text(prev_content, encoding="utf-8")
                    return {
                        "ok": False,
                        "rolled_back": True,
                        "error": f"apply_diff introduced JS SyntaxError and was rolled back: {chk.stderr.strip()[:260]}. Use read_file({path!r}) to inspect exact lines first.",
                    }
            if path not in self.state.files_changed:
                self.state.files_changed.append(path)
            self.state.static_check_passed = False
            self.state.visual_verified = False
        return res

    def _tool_run_check(self, args: dict[str, Any]) -> dict[str, Any]:
        command = str(args.get("command") or "auto-syntax")
        check_type = str(args.get("check_type") or args.get("kind") or "syntax")
        res = self.sandbox.run_check(command, check_type=check_type)
        if res.ok:
            self.state.static_check_passed = True
            self.state.consecutive_failures = 0
        else:
            self.state.consecutive_failures += 1
            self.state.local_retries += 1
        return {
            "ok": res.ok,
            "command": res.command,
            "check_type": res.check_type,
            "exit_code": res.exit_code,
            "timed_out": res.timed_out,
            "duration_ms": res.duration_ms,
            "stdout": res.stdout,
            "stderr": res.stderr,
            "consecutive_failures": self.state.consecutive_failures,
        }

    # ---- Browser DOM + Vision Tools ----

    def _tool_browser_open(self, args: dict[str, Any]) -> dict[str, Any]:
        target = str(args.get("url_or_file") or args.get("url") or "index.html")
        vp_raw = args.get("viewport") or [1280, 720]
        if isinstance(vp_raw, dict):
            vp = (int(vp_raw.get("width", 1280)), int(vp_raw.get("height", 720)))
        elif isinstance(vp_raw, (list, tuple)) and len(vp_raw) == 2:
            vp = (int(vp_raw[0]), int(vp_raw[1]))
        else:
            vp = (1280, 720)
        st = self.browser.open(target, viewport=vp)
        self.state.browser_opened = True
        self.state.last_console_errors = len(st.console_errors)
        self.state.last_page_errors = len(st.page_errors)
        if not st.ok:
            self.state.consecutive_failures += 1
            self.state.local_retries += 1
        return {
            "ok": st.ok,
            "url": st.url,
            "title": st.title,
            "viewport": list(st.viewport),
            "console_errors": st.console_errors[:10],
            "page_errors": st.page_errors[:10],
        }

    def _tool_browser_inspect_dom(self, args: dict[str, Any]) -> dict[str, Any]:
        selector = str(args.get("selector") or "body")
        max_nodes = min(int(args.get("max_nodes") or 30), 60)
        snap = self.browser.inspect_dom(selector=selector, max_nodes=max_nodes)
        self.state.last_console_errors = len(snap.console_errors)
        self.state.last_page_errors = len(snap.page_errors)
        return {
            "ok": True,
            "title": snap.title,
            "canvases": snap.canvases,
            "interactive_nodes": snap.interactive_nodes,
            "visible_text_excerpt": snap.visible_text_excerpt,
            "console_errors": snap.console_errors[:10],
            "page_errors": snap.page_errors[:10],
        }

    def _tool_browser_interact(self, args: dict[str, Any]) -> dict[str, Any]:
        res = self.browser.interact(
            action=str(args.get("action") or "click"),
            target=args.get("target"),
            keys_or_xy=args.get("keys_or_xy"),
            hold_ms=int(args.get("hold_ms") or 0),
        )
        if res.get("ok", True):
            self.state.browser_interactions += 1
        self.state.last_console_errors = len(res.get("console_errors") or [])
        self.state.last_page_errors = len(res.get("page_errors") or [])
        return res

    def _tool_browser_screenshot(self, args: dict[str, Any]) -> dict[str, Any]:
        region = args.get("region")
        wait_ms = int(args.get("wait_ms") or 150)
        png_bytes = self.browser.screenshot(region=region, wait_ms=wait_ms)
        non_blank, stddev = check_non_blank_png(png_bytes)
        err_count = len(self.browser.console_errors) + len(self.browser.page_errors)
        dom_note = str(args.get("note") or f"pixel_std={stddev}, non_blank={non_blank}")
        frame = self.visual_buffer.push_frame(
            png_bytes,
            viewport=self.browser.current_viewport,
            console_errors=err_count,
            key_dom_changes=dom_note,
        )
        self.state.visual_verified = True
        self.state.visual_non_blank = non_blank
        self.state.last_console_errors = len(self.browser.console_errors)
        self.state.last_page_errors = len(self.browser.page_errors)
        return {
            "ok": non_blank and err_count == 0,
            "frame_id": frame.frame_id,
            "active_visual_frames": len(self.visual_buffer.active_frames),
            "evicted_summaries": len(self.visual_buffer.evicted_summaries),
            "non_blank": non_blank,
            "pixel_stddev": stddev,
            "console_errors": self.browser.console_errors[:5],
            "page_errors": self.browser.page_errors[:5],
        }

    # ---- Control Tools & Mandatory Quality Gate ----

    def _tool_ask_for_help(self, args: dict[str, Any]) -> dict[str, Any]:
        if self.state.local_retries < self.min_retries_before_help:
            return {
                "ok": False,
                "blocked": True,
                "error": (
                    f"ask_for_help is blocked until >= {self.min_retries_before_help} local retries fail "
                    f"(currently {self.state.local_retries}). Debug locally first."
                ),
            }
        problem = str(args.get("problem_summary") or args.get("question") or "")
        error_log = str(args.get("error_log") or "")
        attempted = args.get("attempted_fixes") or []
        self.state.escalated = True
        if self.help_callback is not None:
            return self.help_callback(problem, error_log, attempted)
        return {
            "ok": True,
            "redacted": True,
            "provider": "offline_fallback",
            "answer": (
                "Verify DOM IDs match your JS selectors, wrap startup in DOMContentLoaded, "
                "clamp delta-time dt <= 0.05, and check console errors via browser_open."
            ),
        }

    def _tool_finish_task(self, args: dict[str, Any]) -> dict[str, Any]:
        """Mandatory Quality Gate (Prompt 2.0 Section 5.3 + V1.0 Interactive Gate)."""
        reasons: list[str] = []
        if not self.state.static_check_passed:
            reasons.append("Static syntax/lint check (run_check) has not passed since the last edit.")
        if self.state.require_visual_gate:
            if not self.state.browser_opened:
                reasons.append("UI/game task requires browser_open before finish_task (Law #1: Never Code Blind).")
            if self.state.require_interactive_gate and self.state.browser_interactions < 1:
                reasons.append(
                    "UI/game task requires at least one live browser_interact check (click/type/keypress) "
                    "verifying interactive controls work before finish_task."
                )
            if not self.state.visual_verified:
                reasons.append("UI/game task requires browser_screenshot visual confirmation before finish_task.")
            if self.state.visual_verified and not self.state.visual_non_blank:
                reasons.append("Latest screenshot appears blank (low pixel variance); fix rendering before finishing.")
            if self.state.last_console_errors > 0 or self.state.last_page_errors > 0:
                reasons.append(
                    f"Browser reported {self.state.last_console_errors} console error(s) and "
                    f"{self.state.last_page_errors} page error(s); fix all runtime errors before finishing."
                )

        if reasons:
            return {
                "ok": False,
                "gate_rejected": True,
                "reasons": reasons,
            }

        self.state.finished = True
        self.state.finish_summary = str(args.get("summary") or "Task completed and verified.")
        return {
            "ok": True,
            "finished": True,
            "summary": self.state.finish_summary,
            "files_changed": args.get("files_changed") or self.state.files_changed,
        }
