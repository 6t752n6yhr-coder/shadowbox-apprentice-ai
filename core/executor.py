"""Core Shadowbox Agent Executor (multimodal loop, checkpoints, telemetry, Best-of-N)."""

from __future__ import annotations

import json
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

import psutil

from core.browser_env import PlaywrightBrowserEnv
from core.router import DualStreamRouter
from core.sandbox_env import SandboxEnv
from core.tools import ACTION_ENVELOPE_JSON_SCHEMA, ActionEnvelope, TaskExecutionState, ToolDispatcher
from core.visual_buffer import RollingVisualBuffer
from interfaces.inference import InferenceBackend
from memory.db import MemoryDB

SYSTEM_PROMPT_TEMPLATE = """You are Shadowbox (codename Apprentice), a compact multimodal local coding agent.
You MUST reply with ONE strictly valid JSON object matching the Action Envelope schema:
{{"thought": "<concise 1-2 sentences, no code>", "channel": "code|browser_dom|browser_vision|memory|control", "tool": "<tool_name>", "args": {{...}}}}

Available tools and exact arg keys:
- load_skill      (channel="memory"):         {{"skill_id": "<id>", "variables": {{"title": "...", "subtitle": "..."}}}}
- read_experiences(channel="memory"):         {{"query": "<keywords>", "domain": "<domain>"}}
- stage_experience(channel="memory"):         {{"category": "bug_fix|preference", "trigger": "...", "rule": "<=45 words"}}
- read_file       (channel="code"):           {{"path": "<rel_path>"}}
- write_file      (channel="code"):           {{"path": "<rel_path>", "content": "<full file text>"}}
- apply_diff      (channel="code"):           {{"path": "<rel_path>", "search": "<exact old>", "replace": "<new>"}}
- run_check       (channel="code"):           {{"command": "auto-syntax|pytest -q|ruff check", "check_type": "syntax|test"}}
- browser_open    (channel="browser_dom"):    {{"url_or_file": "index.html"}}
- browser_inspect_dom(channel="browser_dom"): {{"selector": "body"}}
- browser_interact(channel="browser_dom"):    {{"action": "click|type|key_hold|press", "target": "#id", "keys_or_xy": "ArrowLeft", "hold_ms": 400}}
- browser_screenshot(channel="browser_vision"): {{"wait_ms": 150}}
- ask_for_help    (channel="control"):        {{"problem_summary": "...", "error_log": "..."}}
- finish_task     (channel="control"):        {{"summary": "...", "files_changed": ["..."]}}

Engineering Rules:
1. Never code blind: for UI/web-apps/games, write the code first with write_file (or load_skill if available), run run_check("auto-syntax"), then browser_open("index.html"), test primary UI controls with browser_interact (clicks, typing, navigation), and capture browser_screenshot() to visually confirm zero console/page errors and non-blank rendering before finish_task.
2. Prefer learned skills: if a skill in ACTIVE SKILLS INDEX matches the task, call load_skill(skill_id=...) FIRST so you scaffold verified boilerplate immediately.
3. Prefer surgical apply_diff over rewriting large files.
4. Always write clean, readable, multi-line indented code (NEVER minify JS/HTML/CSS into a single line) so line numbers and apply_diff work cleanly.

{routed_memory}
"""


@dataclass
class ExecutionReport:
    task_id: str
    passed_gate: bool
    steps: int
    tokens_in: int
    tokens_out: int
    avg_tps: float
    visual_frames_used: int
    duration_ms: int
    peak_ram_mb: float
    escalated: bool
    finish_summary: str
    files_changed: list[str]
    loaded_skills: list[str]
    trajectory: list[dict[str, Any]] = field(default_factory=list)
    proof_screenshot: Path | None = None


class ShadowboxExecutor:
    """Runs a task inside an isolated sandbox + browser with strict JSON grammar & visual buffer."""

    def __init__(
        self,
        backend: InferenceBackend,
        db: MemoryDB,
        workspaces_root: str | Path,
        browser_executable: str = "/usr/bin/google-chrome",
        max_steps: int = 16,
        min_retries_before_help: int = 2,
        visual_max_images: int = 2,
        event_cb: Callable[[dict[str, Any]], None] | None = None,
        help_callback: Callable[[str, str, list[Any]], dict[str, Any]] | None = None,
    ):
        self.backend = backend
        self.db = db
        self.router = DualStreamRouter(db)
        self.workspaces_root = Path(workspaces_root).resolve()
        self.workspaces_root.mkdir(parents=True, exist_ok=True)
        self.browser_executable = browser_executable
        self.max_steps = max_steps
        self.min_retries_before_help = min_retries_before_help
        self.visual_max_images = visual_max_images
        self.event_cb = event_cb
        self.help_callback = help_callback

    def _emit(self, event_type: str, payload: dict[str, Any]) -> None:
        if self.event_cb:
            try:
                self.event_cb({"type": event_type, "ts": time.time(), **payload})
            except Exception:
                pass

    def _measure_ram_mb(self) -> float:
        rss = psutil.Process().memory_info().rss / (1024 * 1024)
        health = self.backend.health()
        server_rss = float(health.get("server_ram_mb") or 0.0)
        return round(rss + server_rss, 1)

    def run_task(
        self,
        prompt: str,
        domain: str = "html5-game",
        task_id: str | None = None,
        use_memory: bool = True,
        temperature: float = 0.2,
        max_tokens: int = 1600,
        proof_screenshot_path: Path | None = None,
    ) -> ExecutionReport:
        tid = task_id or f"task_{uuid.uuid4().hex[:8]}"
        workspace_dir = self.workspaces_root / tid
        workspace_dir.mkdir(parents=True, exist_ok=True)
        visual_scratch = workspace_dir / ".visual_scratch"

        self.db.create_task(tid, prompt, str(workspace_dir), domain=domain, status="running")
        routed = self.router.route(prompt, domain=domain) if use_memory else None
        routed_block = (
            routed.format_prompt_block()
            if routed is not None
            else "ACTIVE SKILLS INDEX:\n- (memory disabled for cold baseline)"
        )
        system_prompt = SYSTEM_PROMPT_TEMPLATE.format(routed_memory=routed_block)

        sandbox = SandboxEnv(workspace_dir)
        browser = PlaywrightBrowserEnv(workspace_dir, executable_path=self.browser_executable)
        visual_buffer = RollingVisualBuffer(
            max_active_images=self.visual_max_images,
            scratch_dir=visual_scratch,
        )
        state = TaskExecutionState(
            domain=domain,
            require_visual_gate=(domain in {"html5-game", "web-app", "webgl-3d-fps"}),
        )
        dispatcher = ToolDispatcher(
            sandbox=sandbox,
            browser=browser,
            visual_buffer=visual_buffer,
            db=self.db,
            state=state,
            min_retries_before_help=self.min_retries_before_help,
            help_callback=self.help_callback,
        )

        router_hint = ""
        if routed and routed.skills_index:
            top = routed.skills_index[0]
            router_hint = (
                f"\n[MEMORY ROUTER MATCH]: Verified skill '{top['skill_id']}' matches domain '{domain}'. "
                f"Call load_skill(skill_id=\"{top['skill_id']}\", variables={{\"title\": \"...\", \"subtitle\": \"...\"}}) "
                "FIRST so verified scaffolding is deployed before you write the task-specific files.\n"
            )

        # Compact text history kept separately from the Rolling Visual Buffer
        text_history: list[dict[str, str]] = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"TASK ({domain}):\n{prompt}{router_hint}"},
        ]
        trajectory: list[dict[str, Any]] = []
        total_in = 0
        total_out = 0
        tps_samples: list[float] = []
        peak_ram = self._measure_ram_mb()
        t0 = time.monotonic()

        self._emit("task_start", {"task_id": tid, "domain": domain, "use_memory": use_memory, "prompt": prompt[:240]})

        try:
            for step in range(1, self.max_steps + 1):
                # Assemble messages: inject active visual frames ONLY in the final user turn (O(1) visual RAM)
                messages: list[dict[str, Any]] = list(text_history[:-1])
                last_msg = text_history[-1]
                if visual_buffer.active_frames and last_msg["role"] == "user":
                    messages.append(
                        {
                            "role": "user",
                            "content": visual_buffer.build_multimodal_content(last_msg["content"]),
                        }
                    )
                else:
                    messages.append(last_msg)

                resp = self.backend.complete_structured(
                    messages=messages,
                    json_schema=ACTION_ENVELOPE_JSON_SCHEMA,
                    temperature=temperature,
                    max_tokens=max_tokens,
                )
                total_in += resp.tokens_in
                total_out += resp.tokens_out
                if resp.tokens_per_sec > 0:
                    tps_samples.append(resp.tokens_per_sec)
                peak_ram = max(peak_ram, self._measure_ram_mb())

                if not resp.parsed_json:
                    err_obs = {"ok": False, "error": "Invalid JSON output; emit one valid ActionEnvelope JSON object."}
                    text_history.append({"role": "assistant", "content": resp.raw_text[:400]})
                    text_history.append({"role": "user", "content": json.dumps(err_obs)})
                    trajectory.append({"step": step, "error": "json_parse_error", "raw": resp.raw_text[:300]})
                    continue

                try:
                    action = ActionEnvelope.model_validate(resp.parsed_json)
                except Exception as exc:
                    err_obs = {"ok": False, "error": f"Schema validation error: {exc}"}
                    text_history.append({"role": "assistant", "content": resp.raw_text[:400]})
                    text_history.append({"role": "user", "content": json.dumps(err_obs)})
                    trajectory.append({"step": step, "error": "schema_validation_error"})
                    continue

                self._emit(
                    "step_action",
                    {
                        "task_id": tid,
                        "step": step,
                        "channel": action.channel,
                        "tool": action.tool,
                        "thought": action.thought,
                        "tps": resp.tokens_per_sec,
                        "ram_mb": peak_ram,
                    },
                )

                result = dispatcher.execute(action)
                result_str = json.dumps(result, ensure_ascii=False)
                if len(result_str) > 8400:
                    result_str = result_str[:8350] + "... [truncated]"

                # Compact assistant action when writing large files while keeping the exact 'content' arg key
                compact_assistant = {
                    "thought": action.thought,
                    "channel": action.channel,
                    "tool": action.tool,
                    "args": (
                        {
                            "path": action.args.get("path"),
                            "content": f"[wrote {len(str(action.args.get('content', '')))} bytes — use read_file or apply_diff to inspect/edit]",
                        }
                        if action.tool == "write_file"
                        else action.args
                    ),
                }
                text_history.append({"role": "assistant", "content": json.dumps(compact_assistant)})
                text_history.append({"role": "user", "content": f"TOOL_RESULT ({action.tool}):\n{result_str}"})

                # Keep rolling text history bounded to prevent context overflow on 4B models
                if len(text_history) > 22:
                    text_history = text_history[:2] + text_history[-16:]

                trajectory.append(
                    {
                        "step": step,
                        "action": action.model_dump(),
                        "result": result,
                        "tokens_out": resp.tokens_out,
                        "tps": resp.tokens_per_sec,
                    }
                )

                self._emit(
                    "step_result",
                    {
                        "task_id": tid,
                        "step": step,
                        "tool": action.tool,
                        "ok": bool(result.get("ok")),
                        "summary": result_str[:220],
                        "latest_frame": str(visual_buffer.get_latest_frame_path() or ""),
                    },
                )

                if step % 3 == 0 or state.finished:
                    self.db.save_checkpoint(
                        task_id=tid,
                        step_index=step,
                        plan={"loaded_skills": state.loaded_skills, "files": state.files_changed},
                        compacted_history=text_history[-8:],
                    )

                if state.finished:
                    break
        finally:
            browser.close()
            # Distill & Shred temporary frames (optionally keep 1 benchmark proof screenshot)
            visual_buffer.shred_temp_frames(keep_proof_path=proof_screenshot_path)
            if visual_scratch.exists():
                try:
                    visual_scratch.rmdir()
                except OSError:
                    pass

        duration_ms = int((time.monotonic() - t0) * 1000)
        avg_tps = round(sum(tps_samples) / len(tps_samples), 2) if tps_samples else 0.0

        # Promote staged experiences ONLY if task passed the quality gate (Law #4)
        if state.finished:
            for exp in state.staged_experiences:
                self.db.add_experience(
                    category=exp["category"],
                    domain=exp["domain"],
                    trigger_context=exp["trigger_context"],
                    action_rule=exp["action_rule"],
                    why_rationale=exp.get("why_rationale"),
                    source="local_verified",
                    status="active",
                )
            for sid in state.loaded_skills:
                self.db.record_skill_outcome(sid, success=True)
            for eid in state.used_experience_ids:
                self.db.record_experience_outcome(eid, success=True)
        else:
            for sid in state.loaded_skills:
                self.db.record_skill_outcome(sid, success=False)
            for eid in state.used_experience_ids:
                self.db.record_experience_outcome(eid, success=False)

        self.db.update_task(
            tid,
            status="passed" if state.finished else "failed",
            retry_count=state.local_retries,
            escalated=1 if state.escalated else 0,
            tokens_in=total_in,
            tokens_out=total_out,
            visual_frames_used=visual_buffer.total_frames_seen,
            duration_ms=duration_ms,
            peak_ram_mb=peak_ram,
        )

        self._emit(
            "task_end",
            {
                "task_id": tid,
                "passed_gate": state.finished,
                "steps": len(trajectory),
                "tokens_out": total_out,
                "duration_ms": duration_ms,
                "peak_ram_mb": peak_ram,
            },
        )

        return ExecutionReport(
            task_id=tid,
            passed_gate=state.finished,
            steps=len(trajectory),
            tokens_in=total_in,
            tokens_out=total_out,
            avg_tps=avg_tps,
            visual_frames_used=visual_buffer.total_frames_seen,
            duration_ms=duration_ms,
            peak_ram_mb=peak_ram,
            escalated=state.escalated,
            finish_summary=state.finish_summary,
            files_changed=state.files_changed,
            loaded_skills=state.loaded_skills,
            trajectory=trajectory,
            proof_screenshot=proof_screenshot_path if (proof_screenshot_path and proof_screenshot_path.exists()) else None,
        )
