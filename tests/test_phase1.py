"""Phase 1 Gate Tests: DB/FTS5, Rolling Visual Buffer, Sandbox, Playwright, Quality Gate, Executor."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any

import pytest
from PIL import Image

from core.browser_env import PlaywrightBrowserEnv, check_non_blank_png
from core.executor import ShadowboxExecutor
from core.router import DualStreamRouter
from core.sandbox_env import SandboxEnv
from core.tools import ACTION_ENVELOPE_JSON_SCHEMA, ActionEnvelope, TaskExecutionState, ToolDispatcher
from core.visual_buffer import RollingVisualBuffer
from interfaces.inference import InferenceBackend, InferenceResponse
from memory.db import MemoryDB


def _make_png(color: tuple[int, int, int], size: tuple[int, int] = (1600, 900)) -> bytes:
    img = Image.new("RGB", size, color)
    # Draw contrasting stripe so pixel stddev > 3.5
    for x in range(100, 400):
        for y in range(100, 300):
            img.putpixel((x, y), (255 - color[0], 255 - color[1], 255 - color[2]))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_db_fts5_and_word_cap(tmp_path: Path) -> None:
    db = MemoryDB(tmp_path / "ledger.db", skills_dir=tmp_path / "skills")
    skill_dir = tmp_path / "skills" / "arcade-shell"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text("# Arcade Shell\nReusable canvas template.", encoding="utf-8")

    v1 = db.upsert_skill(
        skill_id="arcade-shell",
        name="Arcade Shell",
        domain="html5-game",
        trigger_summary="HTML5 Canvas arcade game shell with HUD, start overlay, and restart",
        tags="canvas,arcade,game,hud",
        folder_path=str(skill_dir),
        visual_check_hint="Confirm dark canvas and visible score HUD",
        status="active",
    )
    assert v1 == 1

    # Word cap enforcement (> 45 words gets strictly clipped)
    long_rule = " ".join(f"word{i}" for i in range(80))
    exp_id = db.add_experience(
        category="contrastive_why",
        domain="html5-game",
        trigger_context="requestAnimationFrame physics loop",
        action_rule=long_rule,
        why_rationale="Prevents physics tunneling on tab switches",
        source="contrastive_kd",
    )
    rows = db.search_experiences("physics requestAnimationFrame", domain="html5-game")
    assert any(r["id"] == exp_id for r in rows)
    assert len(rows[0]["action_rule"].split()) <= 45

    router = DualStreamRouter(db)
    routed = router.route("Build a dark HTML5 Canvas arcade game with HUD", domain="html5-game")
    assert len(routed.skills_index) == 1
    assert routed.skills_index[0]["skill_id"] == "arcade-shell"
    assert "arcade-shell" in routed.format_prompt_block()


def test_rolling_visual_buffer_cap_and_shred(tmp_path: Path) -> None:
    scratch = tmp_path / "frames"
    buf = RollingVisualBuffer(max_active_images=2, max_width=1024, max_height=576, scratch_dir=scratch)
    for i in range(5):
        buf.push_frame(
            _make_png((20 * i, 40, 80)),
            viewport=(1280, 720),
            console_errors=0,
            key_dom_changes=f"step {i + 1}",
        )
    assert len(buf.active_frames) == 2
    assert len(buf.evicted_summaries) == 3
    assert "[Frame #1 summary:" in buf.evicted_summaries[0]

    # Verify downscaling <= 1024x576
    with Image.open(io.BytesIO(buf.active_frames[-1].jpeg_bytes)) as img:
        assert img.width <= 1024 and img.height <= 576

    parts = buf.build_multimodal_content("Inspect game state")
    image_parts = [p for p in parts if p["type"] == "image_url"]
    assert len(image_parts) == 2

    proof = tmp_path / "proof.jpg"
    removed = buf.shred_temp_frames(keep_proof_path=proof)
    assert removed == 5
    assert proof.exists()
    assert list(scratch.glob("frame_*.jpg")) == []


def test_sandbox_confinement_and_diff(tmp_path: Path) -> None:
    sb = SandboxEnv(tmp_path / "ws")
    with pytest.raises(PermissionError):
        sb.read_file("../escape.txt")
    with pytest.raises(ValueError):
        sb.write_file("/tmp/evil.txt", "nope")
    with pytest.raises(PermissionError):
        sb.run_check("node --check app.js; rm -rf /")
    with pytest.raises(PermissionError):
        sb.run_check("curl https://example.com")

    sb.write_file("app.js", "const score = 0;\nconsole.log(score);\n")
    diff_res = sb.apply_diff("app.js", "const score = 0;", "let score = 10;")
    assert diff_res["ok"] is True
    assert "let score = 10;" in sb.read_file("app.js")

    ok_res = sb.run_check("auto-syntax")
    assert ok_res.ok

    sb.write_file("broken.js", "function oops( {")
    bad_res = sb.run_check("auto-syntax")
    assert not bad_res.ok
    assert "broken.js" in bad_res.stderr


def test_playwright_browser_and_quality_gate(tmp_path: Path) -> None:
    ws = tmp_path / "game_ws"
    sb = SandboxEnv(ws)
    sb.write_file(
        "index.html",
        """<!DOCTYPE html><html><body style="background:#0b1020;color:#fff">
        <button id="start-btn">Start</button><span id="score">0</span>
        <canvas id="c" width="320" height="200"></canvas>
        <script>
          const ctx = document.getElementById('c').getContext('2d');
          ctx.fillStyle = '#38bdf8'; ctx.fillRect(20, 20, 120, 80);
          document.getElementById('start-btn').addEventListener('click', () => {
            document.getElementById('score').textContent = '42';
          });
        </script></body></html>""",
    )
    db = MemoryDB(tmp_path / "ledger.db", skills_dir=tmp_path / "skills")
    vbuf = RollingVisualBuffer(scratch_dir=tmp_path / "vscratch")
    browser = PlaywrightBrowserEnv(ws)
    state = TaskExecutionState(domain="html5-game", require_visual_gate=True)
    disp = ToolDispatcher(sb, browser, vbuf, db, state)

    try:
        # Premature finish_task MUST be rejected
        rej = disp.execute(ActionEnvelope(thought="Done", channel="control", tool="finish_task", args={"summary": "early"}))
        assert rej["ok"] is False and rej["gate_rejected"] is True

        # Run syntax check, open browser, inspect DOM, interact, screenshot
        assert disp.execute(ActionEnvelope(thought="Check syntax", channel="code", tool="run_check", args={"command": "auto-syntax"}))["ok"]
        opened = disp.execute(ActionEnvelope(thought="Open app", channel="browser_dom", tool="browser_open", args={"url_or_file": "index.html"}))
        assert opened["ok"] and opened["console_errors"] == []

        snap = disp.execute(ActionEnvelope(thought="Inspect DOM", channel="browser_dom", tool="browser_inspect_dom", args={}))
        assert len(snap["canvases"]) == 1

        disp.execute(ActionEnvelope(thought="Click start", channel="browser_dom", tool="browser_interact", args={"action": "click", "target": "#start-btn"}))
        snap2 = disp.execute(ActionEnvelope(thought="Check score", channel="browser_dom", tool="browser_inspect_dom", args={}))
        assert "42" in snap2["visible_text_excerpt"]

        shot = disp.execute(ActionEnvelope(thought="Visual check", channel="browser_vision", tool="browser_screenshot", args={}))
        assert shot["ok"] and shot["non_blank"] is True

        # Now finish_task passes the mandatory Quality Gate
        fin = disp.execute(ActionEnvelope(thought="Verified", channel="control", tool="finish_task", args={"summary": "Verified game"}))
        assert fin["ok"] and state.finished is True
    finally:
        browser.close()


class _ScriptedBackend(InferenceBackend):
    def __init__(self, actions: list[dict[str, Any]]):
        self.actions = list(actions)
        self.calls = 0

    def health(self) -> dict[str, Any]:
        return {"healthy": True, "server_ram_mb": 0.0}

    def swap_adapter(self, lora_path: str | None) -> bool:
        return True

    def complete_structured(
        self,
        messages: list[dict[str, Any]],
        json_schema: dict[str, Any],
        temperature: float = 0.2,
        max_tokens: int = 1600,
    ) -> InferenceResponse:
        assert json_schema == ACTION_ENVELOPE_JSON_SCHEMA
        act = self.actions[min(self.calls, len(self.actions) - 1)]
        self.calls += 1
        return InferenceResponse(raw_text="", parsed_json=act, tokens_in=50, tokens_out=30, duration_ms=10, tokens_per_sec=30.0)


def test_executor_end_to_end_with_staged_experience_promotion(tmp_path: Path) -> None:
    db = MemoryDB(tmp_path / "ledger.db", skills_dir=tmp_path / "skills")
    actions = [
        {
            "thought": "Write a minimal Python CLI script",
            "channel": "code",
            "tool": "write_file",
            "args": {"path": "tool.py", "content": "print('ok')\n"},
        },
        {
            "thought": "Stage a concise experience",
            "channel": "memory",
            "tool": "stage_experience",
            "args": {"category": "bug_fix", "trigger": "python cli check", "rule": "Run py_compile before finishing."},
        },
        {
            "thought": "Run static syntax check",
            "channel": "code",
            "tool": "run_check",
            "args": {"command": "auto-syntax"},
        },
        {
            "thought": "Finish task after verification",
            "channel": "control",
            "tool": "finish_task",
            "args": {"summary": "Built and verified tool.py"},
        },
    ]
    ex = ShadowboxExecutor(backend=_ScriptedBackend(actions), db=db, workspaces_root=tmp_path / "ws")
    rep = ex.run_task(prompt="Write a python CLI", domain="cli", task_id="cli_01")
    assert rep.passed_gate is True
    assert len(db.list_experiences()) == 1
    assert db.get_latest_checkpoint("cli_01") is not None
