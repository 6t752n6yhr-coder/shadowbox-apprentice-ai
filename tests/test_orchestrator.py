"""Unit tests for the Long-Horizon Multi-Module Orchestrator (core/orchestrator.py)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from core.orchestrator import (
    LongHorizonOrchestrator,
    ModuleSpec,
    ProjectSpec,
    bundle_web_project,
    extract_module_exports,
    strip_code_fences,
)
from interfaces.inference import InferenceResponse
from memory.db import MemoryDB


class _ScriptedLocalBackend:
    """Deterministic fake local backend that intentionally triggers a contract failure once, then heals."""

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []
        self._math_attempts = 0

    def health(self) -> dict[str, Any]:
        return {"healthy": True, "server_ram_mb": 4200.0}

    def complete_text(self, messages: list[dict[str, Any]], temperature: float = 0.2, max_tokens: int = 3600) -> InferenceResponse:
        prompt = messages[-1]["content"]
        self.calls.append({"prompt": prompt, "max_tokens": max_tokens})

        if "TARGET FILE TO WRITE: `src/math.js`" in prompt:
            self._math_attempts += 1
            if self._math_attempts == 1:
                # Deliberately return a buggy add() so contract test fails and triggers self-healing
                code = (
                    "window.DEMO = window.DEMO || {};\n"
                    "window.DEMO.Math = {\n"
                    "  add(a, b) {\n"
                    "    return a - b;\n"
                    "  },\n"
                    "  clamp(v, lo, hi) {\n"
                    "    return Math.max(lo, Math.min(hi, v));\n"
                    "  },\n"
                    "  lerp(a, b, t) {\n"
                    "    return a + (b - a) * t;\n"
                    "  }\n"
                    "};\n"
                    + ("// padding line for realistic multi-line file size\n" * 8)
                )
            else:
                # Self-healed version fixing add()
                assert "PREVIOUS ATTEMPT FAILED VERIFICATION" in prompt
                code = (
                    "window.DEMO = window.DEMO || {};\n"
                    "window.DEMO.Math = {\n"
                    "  add(a, b) {\n"
                    "    return a + b;\n"
                    "  },\n"
                    "  clamp(v, lo, hi) {\n"
                    "    return Math.max(lo, Math.min(hi, v));\n"
                    "  },\n"
                    "  lerp(a, b, t) {\n"
                    "    return a + (b - a) * t;\n"
                    "  }\n"
                    "};\n"
                    + ("// clean multi-line helper doc comment\n" * 8)
                )
            return InferenceResponse(raw_text=f"```javascript\n{code}```", tokens_in=200, tokens_out=120, model_name="fake-4b", adapter_name="v1")

        if "TARGET FILE TO WRITE: `src/engine.js`" in prompt:
            # Verify O(1) upstream signature injection happened
            assert "src/math.js" in prompt
            assert "add(a, b)" in prompt
            code = (
                "window.DEMO = window.DEMO || {};\n"
                "window.DEMO.Engine = {\n"
                "  computeScore(base, bonus) {\n"
                "    return window.DEMO.Math.clamp(window.DEMO.Math.add(base, bonus), 0, 100);\n"
                "  },\n"
                "  version: '1.0.0'\n"
                "};\n"
                + ("// engine module detail comment\n" * 8)
            )
            return InferenceResponse(raw_text=f"```js\n{code}```", tokens_in=240, tokens_out=110, model_name="fake-4b", adapter_name="v1")

        if "TARGET FILE TO WRITE: `styles.css`" in prompt:
            code = (
                "body {\n  margin: 0;\n  background: #0a1520;\n  color: #fff;\n}\n"
                ".panel {\n  padding: 16px;\n  border: 2px solid #38bdf8;\n}\n"
                ".btn {\n  cursor: pointer;\n  padding: 8px 14px;\n}\n"
                ".hud {\n  position: fixed;\n  top: 0;\n  left: 0;\n}\n"
                ".badge {\n  color: #ffd23f;\n}\n"
            )
            return InferenceResponse(raw_text=f"```css\n{code}```", tokens_in=150, tokens_out=90, model_name="fake-4b", adapter_name="v1")

        # index.html
        code = (
            "<!DOCTYPE html>\n<html lang=\"en\">\n<head>\n"
            "  <meta charset=\"UTF-8\">\n  <title>Demo</title>\n"
            "  <link rel=\"stylesheet\" href=\"styles.css\">\n</head>\n"
            "<body>\n  <div id=\"app\" class=\"panel\"></div>\n"
            "  <script src=\"src/math.js\"></script>\n"
            "  <script src=\"src/engine.js\"></script>\n"
            "</body>\n</html>\n"
        )
        return InferenceResponse(raw_text=f"```html\n{code}```", tokens_in=180, tokens_out=100, model_name="fake-4b", adapter_name="v1")


def _sample_project() -> ProjectSpec:
    return ProjectSpec(
        project_id="unit_test_proj",
        domain="webgl-3d-fps",
        title="Unit Test Modular Demo",
        goal="Verify O(1) multi-module orchestration, contract tests, self-healing, checkpoints, and distillation.",
        architecture_contracts_md="Shared namespace: `window.DEMO = window.DEMO || {}`.",
        modules=[
            ModuleSpec(
                path="styles.css",
                purpose="Core UI styles",
                spec="Define body, .panel, .btn, .hud, .badge rules.",
                required_exports=[".panel", ".btn"],
                min_bytes=120,
            ),
            ModuleSpec(
                path="src/math.js",
                purpose="Math utilities",
                spec="Export window.DEMO.Math with add(a,b), clamp(v,lo,hi), lerp(a,b,t).",
                required_exports=["window.DEMO.Math", "add(", "clamp("],
                min_bytes=200,
                contract_test_js="assert.strictEqual(window.DEMO.Math.add(7, 5), 12); assert.strictEqual(window.DEMO.Math.clamp(150, 0, 100), 100);",
            ),
            ModuleSpec(
                path="src/engine.js",
                purpose="Engine depending on math",
                spec="Export window.DEMO.Engine.computeScore(base, bonus) using window.DEMO.Math.",
                depends_on=["src/math.js"],
                required_exports=["window.DEMO.Engine", "computeScore"],
                min_bytes=200,
                contract_test_js="assert.strictEqual(window.DEMO.Engine.computeScore(80, 45), 100); assert.strictEqual(window.DEMO.Engine.computeScore(10, 15), 25);",
            ),
            ModuleSpec(
                path="index.html",
                purpose="Shell loading styles and modules",
                spec="Load styles.css, src/math.js, src/engine.js.",
                depends_on=["styles.css", "src/math.js", "src/engine.js"],
                required_exports=["src/math.js", "src/engine.js"],
                min_bytes=180,
            ),
        ],
    )


def test_strip_code_fences_and_signature_extraction(tmp_path: Path) -> None:
    raw = "Here is the module:\n<think>internal</think>\n```js\nfunction hello(x) { return x * 2; }\n```"
    assert strip_code_fences(raw, ".js") == "function hello(x) { return x * 2; }\n"

    js_file = tmp_path / "sample.js"
    js_file.write_text("// Top comment\nfunction foo(a, b) {\n  return a + b;\n}\nclass Box {}\n", encoding="utf-8")
    sig = extract_module_exports(js_file)
    assert "function foo(a, b)" in sig
    assert "class Box" in sig


def test_orchestrator_self_heal_resume_bundle_and_distill(tmp_path: Path) -> None:
    db = MemoryDB(tmp_path / "ledger.db", skills_dir=tmp_path / "skills")
    backend = _ScriptedLocalBackend()
    orch = LongHorizonOrchestrator(db=db, workspaces_root=tmp_path / "ws", local_backend=backend)
    proj = _sample_project()

    # Partial run: build only first 2 modules (styles.css + src/math.js which fails once then heals)
    rep1 = orch.run_project(proj, mode="local", max_modules_this_run=2, resume=True)
    assert rep1.completed_modules == 2
    assert not rep1.passed_all_modules
    assert rep1.modules[1].attempts == 2
    assert len(rep1.modules[1].healed_from_errors) == 1

    # Resume run: skips first 2 modules without re-calling LLM, finishes remaining 2 + bundles!
    calls_before_resume = len(backend.calls)
    rep2 = orch.run_project(proj, mode="local", resume=True)
    assert rep2.passed_all_modules
    assert rep2.completed_modules == 4
    assert len(backend.calls) == calls_before_resume + 2
    assert rep2.bundle_path is not None and Path(rep2.bundle_path).exists()
    bundled_text = Path(rep2.bundle_path).read_text(encoding="utf-8")
    assert "window.DEMO.Math" in bundled_text and "window.DEMO.Engine" in bundled_text and ".panel" in bundled_text

    # Distill architectural skill + experiences + SFT JSONL (with ZERO copied template files!)
    distill = orch.distill_from_orchestration(proj, rep2, exports_dir=tmp_path / "exports")
    assert distill["template_files_copied"] == 0
    assert distill["experiences_added"] >= 2
    assert distill["sft_rows"] == 4
    assert Path(distill["sft_dataset_path"]).exists()
    skill_row = db.get_skill(distill["skill_id"])
    assert skill_row is not None
    assert not (Path(skill_row["folder_path"]) / "templates").exists()
    assert (Path(skill_row["folder_path"]) / "SKILL.md").exists()


def test_orchestrator_multimodal_visual_self_inspection(tmp_path: Path) -> None:
    """Verify LongHorizonOrchestrator sends the proof screenshot as image_url and self-heals visual defects."""
    import json

    class _VisionBackend(_ScriptedLocalBackend):
        def __init__(self) -> None:
            super().__init__()
            self.vision_calls = 0

        def complete_structured(
            self,
            messages: list[dict[str, Any]],
            json_schema: dict[str, Any],
            temperature: float = 0.2,
            max_tokens: int = 1600,
        ) -> InferenceResponse:
            user_content = messages[-1]["content"]
            assert isinstance(user_content, list)
            assert any(part.get("type") == "image_url" for part in user_content)
            self.vision_calls += 1
            if self.vision_calls == 1:
                obj = {
                    "visual_ok": False,
                    "sky_and_floor_upright": False,
                    "arena_geometry_visible": True,
                    "weapon_viewmodel_visible": False,
                    "hud_readable": True,
                    "visual_defects": ["Weapon viewmodel missing in bottom-right corner"],
                    "suspect_module": "src/engine.js",
                }
            else:
                obj = {
                    "visual_ok": True,
                    "sky_and_floor_upright": True,
                    "arena_geometry_visible": True,
                    "weapon_viewmodel_visible": True,
                    "hud_readable": True,
                    "visual_defects": [],
                    "suspect_module": "",
                }
            return InferenceResponse(raw_text=json.dumps(obj), parsed_json=obj, tokens_in=300, tokens_out=40)

        def complete_text(self, messages: list[dict[str, Any]], temperature: float = 0.2, max_tokens: int = 3600) -> InferenceResponse:
            prompt = messages[-1]["content"]
            if "FULL-PROJECT PLAYWRIGHT ORACLE FAILED" in prompt:
                patch = {
                    "diagnosis": "Mark engine visual version updated after vision check",
                    "edits": [{"path": "src/engine.js", "search": "version: '1.0.0'", "replace": "version: '1.0.1'"}],
                }
                return InferenceResponse(raw_text=json.dumps(patch), tokens_in=200, tokens_out=60)
            return super().complete_text(messages, temperature=temperature, max_tokens=max_tokens)

    db = MemoryDB(tmp_path / "ledger.db", skills_dir=tmp_path / "skills")
    backend = _VisionBackend()
    orch = LongHorizonOrchestrator(db=db, workspaces_root=tmp_path / "ws", local_backend=backend)
    proj = _sample_project()
    proof = tmp_path / "proof.png"
    # Tiny valid 1x1 PNG
    import base64

    proof.write_bytes(
        base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+X2d8AAAAASUVORK5CYII="
        )
    )

    def _fake_oracle(ws: Path) -> dict[str, Any]:
        return {
            "score": 1.0,
            "passed": True,
            "proof_screenshot": str(proof),
            "checks": {"zero_runtime_errors": {"ok": True}},
        }

    rep = orch.run_project(proj, mode="local", integration_oracle=_fake_oracle, max_integration_heals=2)
    assert rep.passed_all_modules
    assert backend.vision_calls == 2
    assert rep.integration_details["visual_inspection"]["visual_ok"] is True
    assert "version: '1.0.1'" in (tmp_path / "ws" / "unit_test_proj" / "src/engine.js").read_text(encoding="utf-8")

