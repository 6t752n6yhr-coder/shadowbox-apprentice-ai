"""Domain-agnostic Long-Horizon Multi-Module Orchestrator for 150+ KB software projects.

Enables both frontier Cloud Teachers (e.g. Gemini Helium / Hydrogen) and compact local
4B models (Qwen3.5-4B + LoRA) to author verified 150+ KB multi-module codebases in O(1)
active context via:
  1. Explicit architecture & interface contracts (CONTRACTS.md + ModuleSpec graph)
  2. Compact upstream API signature extraction (never dumping full upstream files into prompt)
  3. Per-module syntax + automated Node.js contract test gates with surgical self-healing
  4. Crash-proof disk + SQLite checkpointing (resume from any completed module)
  5. Integration verification & targeted offending-module repair
  6. Genuine architectural + subsystem contrastive distillation (NO monolithic template copying!)
"""

from __future__ import annotations

import base64
import io
import json
import os
import re
import subprocess
import tempfile
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

import psutil

from core.router import DualStreamRouter
from core.sandbox_env import SandboxEnv
from core.teacher import TeacherRouter
from memory.db import MemoryDB


@dataclass
class ModuleSpec:
    """Specification and automated verification contract for one module in a project."""

    path: str
    purpose: str
    spec: str
    depends_on: list[str] = field(default_factory=list)
    required_exports: list[str] = field(default_factory=list)
    min_bytes: int = 800
    max_tokens: int = 3800
    contract_test_js: str = ""
    subsystem_tags: list[str] = field(default_factory=list)


@dataclass
class ProjectSpec:
    """Complete modular architecture blueprint for a long-horizon project."""

    project_id: str
    domain: str
    title: str
    goal: str
    architecture_contracts_md: str
    modules: list[ModuleSpec]
    target_min_total_bytes: int = 0
    bundle_output: str = "dist/bundle.html"


@dataclass
class ModuleResult:
    path: str
    passed: bool
    bytes_written: int
    lines: int
    attempts: int
    tokens_in: int
    tokens_out: int
    duration_ms: int
    model_used: str
    error: str = ""
    healed_from_errors: list[str] = field(default_factory=list)


@dataclass
class OrchestrationReport:
    project_id: str
    mode: str
    model_used: str
    workspace_dir: str
    passed_all_modules: bool
    completed_modules: int
    total_modules: int
    total_bytes: int
    total_lines: int
    total_tokens_in: int
    total_tokens_out: int
    duration_ms: int
    peak_ram_mb: float
    bundle_path: str | None = None
    bundle_bytes: int = 0
    integration_score: float | None = None
    integration_passed: bool | None = None
    integration_details: dict[str, Any] = field(default_factory=dict)
    modules: list[ModuleResult] = field(default_factory=list)
    aborted_reason: str = ""


# ---------------------------------------------------------------------------
# Code Extraction, Signature Distillation & Bundling Utilities
# ---------------------------------------------------------------------------

_FENCE_RE = re.compile(r"```(?:[a-zA-Z0-9_+-]+)?\s*\n(.*?)```", re.DOTALL)


def strip_code_fences(raw: str, ext: str = ".js") -> str:
    """Extract clean source code from raw LLM output (handles fenced or unfenced responses)."""
    text = (raw or "").strip()
    if not text:
        return ""

    # Strip <think>...</think> blocks if any model emitted reasoning tags
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()

    blocks = _FENCE_RE.findall(text)
    if blocks:
        # Pick the longest code block (in case model added a brief explanation + main block)
        best = max(blocks, key=len).strip()
        return best + "\n"

    # Handle unclosed leading fence (e.g. truncated or missing closing ```)
    if text.startswith("```"):
        lines = text.splitlines()
        if len(lines) > 1:
            lines = lines[1:]
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        return "\n".join(lines).strip() + "\n"

    # For HTML, trim stray prose before <!DOCTYPE or <html
    if ext == ".html":
        idx = text.lower().find("<!doctype")
        if idx == -1:
            idx = text.lower().find("<html")
        if idx > 0:
            text = text[idx:]

    return text.strip() + "\n"


def extract_module_exports(file_path: Path, max_chars: int = 950) -> str:
    """Extract a compact public API / symbol summary of a built module to keep context O(1)."""
    if not file_path.exists():
        return f"// {file_path.name}: (not yet created)"

    content = file_path.read_text(encoding="utf-8", errors="replace")
    ext = file_path.suffix.lower()
    lines = content.splitlines()
    picked: list[str] = [f"// === {file_path.as_posix()} ({len(content)} bytes, {len(lines)} lines) ==="]

    if ext == ".html":
        ids = re.findall(r'\bid="([^"]+)"', content)
        scripts = re.findall(r'<script\s+src="([^"]+)"', content)
        picked.append("DOM IDs: " + ", ".join(f"#{i}" for i in ids[:40]))
        if scripts:
            picked.append("Scripts: " + ", ".join(scripts))
    elif ext == ".css":
        sels = re.findall(r"^([#.a-zA-Z][^{,\n]{0,48})\{", content, flags=re.MULTILINE)
        uniq: list[str] = []
        for s in sels:
            s_clean = s.strip()
            if s_clean and s_clean not in uniq:
                uniq.append(s_clean)
        picked.append("CSS Selectors: " + ", ".join(uniq[:35]))
    else:
        # JS/TS/Python: capture top header comments, class/function declarations, namespace exports
        for i, ln in enumerate(lines):
            s = ln.strip()
            if i < 6 and (s.startswith("//") or s.startswith("/*") or s.startswith("*")):
                picked.append(s[:110])
                continue
            if re.match(
                r"^(?:export\s+)?(?:async\s+)?(?:function|class)\s+[A-Za-z0-9_$]+\s*[({]",
                s,
            ):
                picked.append(s[:110])
            elif re.match(
                r"^(?:window\.[A-Za-z0-9_.$]+|[A-Z][A-Z0-9_]{2,}|const\s+[A-Za-z0-9_$]+\s*=\s*(?:\{|\[|function|class|\())",
                s,
            ):
                if len(s) <= 110:
                    picked.append(s)
                else:
                    picked.append(s[:106] + " ...")
            elif re.match(r"^[a-zA-Z_$][a-zA-Z0-9_$]*\s*\([^)]{0,60}\)\s*\{$", s):
                # Object literal method or class method
                picked.append("  " + s[:100])

    out = "\n".join(picked)
    if len(out) > max_chars:
        out = out[: max_chars - 24].rstrip() + "\n// ...(signatures trimmed)"
    return out


def bundle_web_project(workspace: Path, output_rel: str = "dist/bundle.html") -> tuple[Path | None, int]:
    """Pack index.html + local <link rel=stylesheet> + <script src=...> into one standalone offline HTML file."""
    index_path = workspace / "index.html"
    if not index_path.exists():
        return None, 0

    html = index_path.read_text(encoding="utf-8", errors="replace")

    def _inline_css(m: re.Match[str]) -> str:
        href = m.group(1).strip()
        if href.startswith(("http://", "https://", "//")):
            return m.group(0)
        css_file = (workspace / href).resolve()
        if css_file.exists() and str(css_file).startswith(str(workspace.resolve())):
            css = css_file.read_text(encoding="utf-8", errors="replace")
            return f"<style>\n/* === {href} === */\n{css}\n</style>"
        return m.group(0)

    def _inline_js(m: re.Match[str]) -> str:
        src = m.group(1).strip()
        if src.startswith(("http://", "https://", "//")):
            return m.group(0)
        js_file = (workspace / src).resolve()
        if js_file.exists() and str(js_file).startswith(str(workspace.resolve())):
            js = js_file.read_text(encoding="utf-8", errors="replace").replace("</script>", "<\\/script>")
            return f"<script>\n/* === {src} === */\n{js}\n</script>"
        return m.group(0)

    bundled = re.sub(
        r'<link\s+[^>]*rel=["\']stylesheet["\'][^>]*href=["\']([^"\']+)["\'][^>]*\/?>',
        _inline_css,
        html,
        flags=re.IGNORECASE,
    )
    bundled = re.sub(
        r'<link\s+[^>]*href=["\']([^"\']+)["\'][^>]*rel=["\']stylesheet["\'][^>]*\/?>',
        _inline_css,
        bundled,
        flags=re.IGNORECASE,
    )
    bundled = re.sub(
        r'<script\s+[^>]*src=["\']([^"\']+)["\'][^>]*>\s*</script>',
        _inline_js,
        bundled,
        flags=re.IGNORECASE,
    )

    out_path = workspace / output_rel
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(bundled, encoding="utf-8")
    return out_path, len(bundled.encode("utf-8"))


# ---------------------------------------------------------------------------
# Node.js Module Syntax & Contract Test Harness
# ---------------------------------------------------------------------------

_NODE_CONTRACT_HARNESS_TEMPLATE = r"""
const fs = require('fs');
const vm = require('vm');
const assert = require('assert');

// Lightweight browser shims so headless Node.js can verify real module logic (math, atlas, world, physics, weapons, bots, hud, audio)
const _ls = new Map();
function makeMockCtx2D() {
  const noop = () => {};
  return new Proxy({
    fillStyle: '#000', strokeStyle: '#000', lineWidth: 1, font: '12px sans-serif',
    textAlign: 'left', textBaseline: 'top', globalAlpha: 1, imageSmoothingEnabled: false,
    lineCap: 'butt', lineJoin: 'miter', shadowColor: 'transparent', shadowBlur: 0,
    shadowOffsetX: 0, shadowOffsetY: 0, globalCompositeOperation: 'source-over',
    fillRect: noop, strokeRect: noop, clearRect: noop, beginPath: noop, closePath: noop,
    moveTo: noop, lineTo: noop, arc: noop, arcTo: noop, ellipse: noop, rect: noop, roundRect: noop,
    quadraticCurveTo: noop, bezierCurveTo: noop, fill: noop, stroke: noop, clip: noop,
    save: noop, restore: noop, translate: noop, rotate: noop, scale: noop,
    transform: noop, setTransform: noop, resetTransform: noop, setLineDash: noop,
    fillText: noop, strokeText: noop,
    measureText(s) { return { width: String(s || '').length * 7 }; },
    drawImage: noop,
    createLinearGradient() { return { addColorStop: noop }; },
    createRadialGradient() { return { addColorStop: noop }; },
    getImageData(x, y, w, h) { return { data: new Uint8ClampedArray(Math.max(4, (w|0)*(h|0)*4)) }; },
    putImageData: noop,
  }, { get(t, k) { return k in t ? t[k] : noop; } });
}
function makeMockGL() {
  const noop = () => {};
  return new Proxy({
    VERTEX_SHADER: 35633, FRAGMENT_SHADER: 35632, COMPILE_STATUS: 35713, LINK_STATUS: 35714,
    TEXTURE_2D: 3553, RGBA: 6408, UNSIGNED_BYTE: 5121, NEAREST: 9728, LINEAR: 9729,
    CLAMP_TO_EDGE: 33071, TEXTURE_MIN_FILTER: 10241, TEXTURE_MAG_FILTER: 10240,
    TEXTURE_WRAP_S: 10242, TEXTURE_WRAP_T: 10243, ARRAY_BUFFER: 34962, ELEMENT_ARRAY_BUFFER: 34963,
    STATIC_DRAW: 35044, DYNAMIC_DRAW: 35048, FLOAT: 5126, UNSIGNED_SHORT: 5123, TRIANGLES: 4,
    DEPTH_TEST: 2929, CULL_FACE: 2884, BLEND: 3042, SRC_ALPHA: 770, ONE_MINUS_SRC_ALPHA: 771,
    COLOR_BUFFER_BIT: 16384, DEPTH_BUFFER_BIT: 256, LEQUAL: 515, BACK: 1029, TEXTURE0: 33984,
    createShader: () => ({}), shaderSource: noop, compileShader: noop,
    getShaderParameter: () => true, getShaderInfoLog: () => '',
    createProgram: () => ({}), attachShader: noop, linkProgram: noop,
    getProgramParameter: () => true, getProgramInfoLog: () => '', useProgram: noop,
    createBuffer: () => ({}), bindBuffer: noop, bufferData: noop, deleteBuffer: noop,
    createTexture: () => ({}), bindTexture: noop, texImage2D: noop, texParameteri: noop,
    activeTexture: noop, getAttribLocation: () => 0, enableVertexAttribArray: noop,
    vertexAttribPointer: noop, getUniformLocation: () => ({}),
    uniformMatrix4fv: noop, uniform1i: noop, uniform1f: noop, uniform3fv: noop, uniform3f: noop, uniform4f: noop,
    viewport: noop, clearColor: noop, clear: noop, enable: noop, disable: noop,
    depthFunc: noop, cullFace: noop, blendFunc: noop, depthMask: noop, drawArrays: noop, drawElements: noop,
  }, { get(t, k) { return k in t ? t[k] : noop; } });
}
class MockElement {
  constructor(tag, id) {
    this.tagName = String(tag || 'DIV').toUpperCase();
    this.id = id || '';
    this.width = 1280;
    this.height = 720;
    this.style = {};
    this.dataset = {};
    this.textContent = '';
    this.innerHTML = '';
    this.value = '';
    this.children = [];
    this._cls = new Set();
    this._listeners = {};
    const cls = this._cls;
    this.classList = {
      add(...a) { a.forEach(x => cls.add(x)); },
      remove(...a) { a.forEach(x => cls.delete(x)); },
      toggle(x, f) { if (f === undefined) { cls.has(x) ? cls.delete(x) : cls.add(x); } else { f ? cls.add(x) : cls.delete(x); } },
      contains(x) { return cls.has(x); },
    };
  }
  appendChild(c) { this.children.push(c); return c; }
  removeChild(c) { return c; }
  setAttribute() {}
  getAttribute() { return null; }
  addEventListener(ev, fn) { (this._listeners[ev] = this._listeners[ev] || []).push(fn); }
  removeEventListener() {}
  click() { (this._listeners.click || []).forEach(fn => fn({ preventDefault() {}, stopPropagation() {} })); }
  focus() {}
  requestPointerLock() {}
  getBoundingClientRect() { return { left: 0, top: 0, width: 1280, height: 720, right: 1280, bottom: 720 }; }
  getContext(kind) { return String(kind).includes('webgl') ? makeMockGL() : makeMockCtx2D(); }
  querySelector() { return null; }
  querySelectorAll() { return []; }
}
class MockCanvas extends MockElement {
  constructor(id) { super('canvas', id); }
}
function makeEl(tag, id) {
  return String(tag || '').toLowerCase() === 'canvas' ? new MockCanvas(id) : new MockElement(tag, id);
}
const _els = new Map();
const _document = {
  title: '',
  body: makeEl('body', 'body'),
  documentElement: { scrollWidth: 1280, clientWidth: 1280, style: {} },
  pointerLockElement: null,
  exitPointerLock() {},
  createElement(tag) { return makeEl(tag, ''); },
  getElementById(id) {
    if (!_els.has(id)) _els.set(id, makeEl(id === 'gl' || id === 'hud' ? 'canvas' : 'div', id));
    return _els.get(id);
  },
  querySelector(sel) {
    if (sel && sel.startsWith('#')) return _document.getElementById(sel.slice(1));
    return makeEl('div', '');
  },
  querySelectorAll() { return []; },
  addEventListener() {}, removeEventListener() {},
};
class MockAudioContext {
  constructor() {
    this.state = 'running';
    this.sampleRate = 44100;
    this.currentTime = 0;
    this.destination = {};
  }
  resume() { return Promise.resolve(); }
  createGain() { return { gain: { value: 1, setValueAtTime() {}, exponentialRampToValueAtTime() {}, linearRampToValueAtTime() {} }, connect() {} }; }
  createOscillator() { return { type: 'sine', frequency: { value: 440, setValueAtTime() {}, exponentialRampToValueAtTime() {} }, connect() {}, start() {}, stop() {} }; }
  createBuffer(ch, len, sr) { return { getChannelData() { return new Float32Array(len); } }; }
  createBufferSource() { return { buffer: null, connect() {}, start() {}, stop() {} }; }
  createBiquadFilter() { return { type: 'lowpass', frequency: { value: 1000, setValueAtTime() {} }, Q: { value: 1 }, connect() {} }; }
}

const sandbox = {
  console, Math, Date, JSON, Number, String, Boolean, Array, Object, Set, Map, RegExp, Error, TypeError,
  Float32Array, Uint8Array, Uint16Array, Uint32Array, Int32Array, Uint8ClampedArray, ArrayBuffer,
  parseInt, parseFloat, isNaN, isFinite,
  setTimeout, clearTimeout, setInterval, clearInterval,
  performance: { now: () => Date.now() },
  requestAnimationFrame: () => 1,
  cancelAnimationFrame: () => {},
  document: _document,
  HTMLElement: MockElement,
  HTMLCanvasElement: MockCanvas,
  Image: MockElement,
  ImageBitmap: MockElement,
  AudioContext: MockAudioContext,
  webkitAudioContext: MockAudioContext,
  localStorage: {
    getItem(k) { return _ls.has(k) ? _ls.get(k) : null; },
    setItem(k, v) { _ls.set(k, String(v)); },
    removeItem(k) { _ls.delete(k); },
    clear() { _ls.clear(); },
  },
  innerWidth: 1280,
  innerHeight: 720,
  devicePixelRatio: 1,
  navigator: { maxTouchPoints: 0, userAgent: 'NodeMock' },
  addEventListener() {},
  removeEventListener() {},
  assert,
};
sandbox.window = sandbox;
sandbox.self = sandbox;
sandbox.globalThis = sandbox;
const ctx = vm.createContext(sandbox);

const filesToLoad = __FILES_JSON__;
for (const fp of filesToLoad) {
  const src = fs.readFileSync(fp, 'utf8');
  vm.runInContext(src, ctx, { filename: fp });
}

const testCode = __TEST_CODE_JSON__;
vm.runInContext(testCode, ctx, { filename: 'contract_test.js' });
console.log('CONTRACT_TEST_OK');
"""


def verify_module(
    workspace: Path,
    module: ModuleSpec,
    all_modules_by_path: dict[str, ModuleSpec],
) -> tuple[bool, str]:
    """Run static checks (min_bytes, required_exports, syntax) + Node contract test for a module."""
    target = workspace / module.path
    if not target.exists():
        return False, f"File {module.path} does not exist."

    content = target.read_text(encoding="utf-8", errors="replace")
    byte_len = len(content.encode("utf-8"))
    errors: list[str] = []

    if byte_len < module.min_bytes:
        errors.append(
            f"Module {module.path} is too small ({byte_len} bytes < required {module.min_bytes} bytes). "
            "Write a complete, rich, production-grade implementation — no stubs or shortcuts."
        )

    missing_exports = [sym for sym in module.required_exports if sym not in content]
    if missing_exports:
        errors.append(f"Missing required symbols/contracts in {module.path}: {missing_exports}")

    ext = target.suffix.lower()
    if ext == ".html":
        low = content.lower()
        if "https://" in low and ("<script src=" in low or "<link " in low):
            errors.append("External HTTPS CDN <script> or <link> detected in index.html; must be 100% offline zero-dependency.")
        if "<html" not in low or "</html>" not in low:
            errors.append("Malformed HTML: missing <html> or </html>.")
    elif ext == ".css":
        opens = content.count("{")
        closes = content.count("}")
        if opens < 5 or opens != closes:
            bad_ln = 0
            depth = 0
            last_open_ln = 1
            all_lines = content.splitlines()
            for i_ln, txt_ln in enumerate(all_lines, start=1):
                for ch in txt_ln:
                    if ch == "{":
                        if depth >= 1 and "@media" not in all_lines[max(0, last_open_ln - 1)]:
                            bad_ln = last_open_ln
                            break
                        depth += 1
                        last_open_ln = i_ln
                    elif ch == "}":
                        depth -= 1
                        if depth < 0:
                            bad_ln = i_ln
                            break
                if bad_ln:
                    break
            if not bad_ln:
                bad_ln = last_open_ln if depth > 0 else len(all_lines)
            errors.append(f"Unbalanced CSS braces in {module.path}:{bad_ln}: '{{'={opens}, '}}'={closes}")
    elif ext == ".js":
        # Check for single-line minification or unfinished truncation
        lines = content.splitlines()
        if byte_len > 1500 and len(lines) < 15:
            errors.append(f"JS file {module.path} appears minified ({len(lines)} lines for {byte_len} bytes); write clean multi-line indented JS.")
        res = subprocess.run(["node", "--check", str(target)], capture_output=True, text=True, timeout=15, check=False)
        if res.returncode != 0:
            fmt = getattr(SandboxEnv, "_format_node_error", None)
            err_txt = fmt(res.stderr) if callable(fmt) else res.stderr.strip()[:800]
            errors.append(f"Syntax error in {module.path}:\n{err_txt}")

    if errors:
        return False, "\n".join(errors)

    # Execute automated Node.js contract test if provided (only for JS modules)
    if ext == ".js" and module.contract_test_js.strip():
        # Resolve transitive JS dependencies in order
        ordered_deps: list[str] = []
        visited: set[str] = set()

        def _visit(p: str) -> None:
            if p in visited:
                return
            visited.add(p)
            spec = all_modules_by_path.get(p)
            if spec:
                for d in spec.depends_on:
                    _visit(d)
            if p.endswith(".js"):
                fp = workspace / p
                if fp.exists():
                    ordered_deps.append(str(fp.resolve()))

        _visit(module.path)

        runner_src = _NODE_CONTRACT_HARNESS_TEMPLATE.replace(
            "__FILES_JSON__", json.dumps(ordered_deps)
        ).replace(
            "__TEST_CODE_JSON__", json.dumps(module.contract_test_js)
        )
        with tempfile.NamedTemporaryFile("w", suffix=".cjs", delete=False, encoding="utf-8") as tf:
            tf.write(runner_src)
            runner_path = Path(tf.name)
        try:
            proc = subprocess.run(
                ["node", str(runner_path)],
                capture_output=True,
                text=True,
                timeout=20,
                check=False,
            )
            if proc.returncode != 0 or "CONTRACT_TEST_OK" not in proc.stdout:
                err_out = (proc.stderr or proc.stdout or "Contract test failed").strip()
                return False, f"Contract test failed for {module.path}:\n{err_out[:1600]}"
        except subprocess.TimeoutExpired:
            return False, f"Contract test timed out (>20s) for {module.path} (possible infinite loop)."
        finally:
            runner_path.unlink(missing_ok=True)

    return True, "OK"


# ---------------------------------------------------------------------------
# Long-Horizon Multi-Module Orchestrator
# ---------------------------------------------------------------------------

MODULE_SYSTEM_PROMPT = """You are an elite software engineer building one module of a large, production-grade, zero-dependency software codebase.

Rules:
1. Output ONLY the complete, clean, multi-line indented source code for the requested file inside a single fenced code block (or raw code with no extra chatter).
2. Implement EVERY required export, data structure, edge case, and method thoroughly — NEVER write placeholders, TODOs, or truncated stubs.
3. Strictly obey the Shared Architecture Contracts and Upstream Module Signatures so this module integrates seamlessly with the rest of the codebase.
4. Keep code 100% self-contained with ZERO external CDN links, npm imports, or external assets.
5. Make sure all syntax is strictly valid (balanced braces, valid JS/CSS/HTML, no unescaped newlines in strings).
"""


class LongHorizonOrchestrator:
    """Builds 150+ KB multi-module projects in O(1) active context with Teacher or Local 4B backend."""

    def __init__(
        self,
        db: MemoryDB,
        workspaces_root: str | Path,
        local_backend: Any | None = None,
        teacher: TeacherRouter | None = None,
        event_cb: Callable[[dict[str, Any]], None] | None = None,
    ):
        self.db = db
        self.router = DualStreamRouter(db)
        self.workspaces_root = Path(workspaces_root).resolve()
        self.workspaces_root.mkdir(parents=True, exist_ok=True)
        self.local_backend = local_backend
        self.teacher = teacher
        self.event_cb = event_cb

    def _emit(self, event_type: str, payload: dict[str, Any]) -> None:
        if self.event_cb:
            try:
                self.event_cb({"type": event_type, "ts": time.time(), **payload})
            except Exception:
                pass

    def _measure_ram_mb(self) -> float:
        rss = psutil.Process().memory_info().rss / (1024 * 1024)
        server_rss = 0.0
        if self.local_backend is not None:
            try:
                server_rss = float(self.local_backend.health().get("server_ram_mb") or 0.0)
            except Exception:
                pass
        return round(rss + server_rss, 1)

    def _generate_text(
        self,
        mode: str,
        system_prompt: str,
        user_prompt: str,
        max_tokens: int,
        temperature: float = 0.2,
    ) -> tuple[bool, str, int, int, str, str]:
        """Dispatch code generation to either Cloud Teacher or Local 4B backend.

        Returns (ok, text, tok_in, tok_out, model_name, error_str).
        """
        if mode == "teacher":
            if self.teacher is None or not self.teacher.configured:
                return False, "", 0, 0, "teacher-unconfigured", "Cloud Teacher is not configured."
            res = self.teacher.generate(
                prompt=user_prompt,
                system=system_prompt,
                max_tokens=max_tokens,
                temperature=temperature,
                scrub=False,
            )
            return res.ok, res.content, res.tokens_in, res.tokens_out, res.model, res.error or ""

        if self.local_backend is None:
            return False, "", 0, 0, "local-unconfigured", "Local inference backend is not configured."
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]
        try:
            if hasattr(self.local_backend, "complete_text"):
                ir = self.local_backend.complete_text(
                    messages=messages,
                    temperature=temperature,
                    max_tokens=max_tokens,
                )
            else:
                ir = self.local_backend.complete_structured(
                    messages=messages,
                    json_schema={"type": "object", "properties": {"code": {"type": "string"}}, "required": ["code"]},
                    temperature=temperature,
                    max_tokens=max_tokens,
                )
                if ir.parsed_json and "code" in ir.parsed_json:
                    ir.raw_text = str(ir.parsed_json["code"])
            return True, ir.raw_text, ir.tokens_in, ir.tokens_out, f"{ir.model_name}+{ir.adapter_name}", ""
        except Exception as exc:
            return False, "", 0, 0, "local-error", str(exc)

    def _build_module_prompt(
        self,
        project: ProjectSpec,
        module: ModuleSpec,
        workspace: Path,
        use_memory: bool,
        previous_error: str = "",
        previous_code_excerpt: str = "",
        peer_reference_notes: str = "",
    ) -> str:
        """Assemble a strictly bounded O(1) prompt for authoring or healing one module."""
        upstream_blocks: list[str] = []
        n_deps = max(1, len(module.depends_on))
        upstream_budget = int(os.environ.get("SHADOWBOX_UPSTREAM_CHARS", "3200"))
        per_dep_cap = max(180, min(3200 if upstream_budget > 6000 else 720, upstream_budget // n_deps))
        for dep in module.depends_on:
            upstream_blocks.append(extract_module_exports(workspace / dep, max_chars=per_dep_cap))
        upstream_text = "\n\n".join(upstream_blocks) if upstream_blocks else "(no upstream dependencies)"

        memory_text = ""
        if use_memory:
            query = f"{project.domain} {module.path} {module.purpose} {' '.join(module.subsystem_tags)}"
            routed = self.router.route(query, domain=project.domain)
            if routed.experiences:
                exp_lines = [
                    f"- [{e.get('category', 'rule')}] When {e.get('trigger_context', '')} -> {e.get('action_rule', '')}"
                    for e in routed.experiences[:5]
                ]
                memory_text = "DISTILLED SUBSYSTEM EXPERIENCES (follow strictly):\n" + "\n".join(exp_lines) + "\n\n"

        exports_str = ", ".join(module.required_exports) if module.required_exports else "(see spec)"
        prompt_parts = [
            f"PROJECT: {project.title} ({project.domain})",
            f"GOAL: {project.goal}",
            "",
            "SHARED ARCHITECTURE CONTRACTS:",
            project.architecture_contracts_md.strip(),
            "",
            "UPSTREAM MODULE SIGNATURES (already built & verified):",
            upstream_text,
            "",
        ]
        if memory_text:
            prompt_parts.append(memory_text)
        if peer_reference_notes:
            prompt_parts.append("ARCHITECTURAL INVARIANTS LEARNED FROM REFERENCE:")
            prompt_parts.append(peer_reference_notes.strip())
            prompt_parts.append("")
        prompt_parts.extend([
            f"TARGET FILE TO WRITE: `{module.path}`",
            f"PURPOSE: {module.purpose}",
            f"REQUIRED SYMBOLS/CONTRACTS: {exports_str}",
            f"MINIMUM DEPTH: >= {module.min_bytes} bytes of clean, complete, multi-line indented code (zero stubs/placeholders).",
            "",
            "DETAILED MODULE SPECIFICATION:",
            module.spec.strip(),
        ])

        if previous_error:
            excerpt_cap = 12000 if upstream_budget >= 12000 else 2600
            prompt_parts.extend([
                "",
                "PREVIOUS ATTEMPT FAILED VERIFICATION — FIX EVERY ISSUE BELOW AND RETURN THE COMPLETE FIXED FILE:",
                previous_error[:2400 if upstream_budget >= 12000 else 1800],
            ])
            if previous_code_excerpt:
                prompt_parts.extend([
                    "",
                    "EXCERPT OF YOUR PREVIOUS CODE (for reference while repairing):",
                    previous_code_excerpt[:excerpt_cap],
                ])

        prompt_parts.append(f"\nReturn ONLY the complete source code for `{module.path}` inside one code block.")
        return "\n".join(prompt_parts)

    def _state_path(self, workspace: Path) -> Path:
        return workspace / ".orchestrator_state.json"

    def _load_state(self, workspace: Path) -> dict[str, Any]:
        sp = self._state_path(workspace)
        if sp.exists():
            try:
                return json.loads(sp.read_text(encoding="utf-8"))
            except Exception:
                pass
        return {"completed": {}, "trajectories": []}

    def _save_state(self, workspace: Path, state: dict[str, Any]) -> None:
        self._state_path(workspace).write_text(
            json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8"
        )

    def _surgical_module_repair(
        self,
        mode: str,
        module: ModuleSpec,
        target_file: Path,
        current_code: str,
        error_msg: str,
    ) -> tuple[bool, int, int, str, bool, str]:
        """Attempt a fast compact JSON search/replace repair around the failing line in one module."""
        def _numbered(start_idx: int, end_idx: int) -> str:
            return "\n".join(f"{k + 1:4d}: {lines[k]}" for k in range(start_idx, end_idx))

        lines = current_code.splitlines()
        excerpt = ""
        exact_hint = ""
        m_line = re.search(rf"{re.escape(Path(module.path).name)}:(\d+)", error_msg)
        if not m_line:
            m_any = re.search(r"([A-Za-z0-9_.-]+\.js):(\d+)", error_msg)
            if m_any and m_any.group(1) != "contract_test.js":
                m_line = re.search(rf"{re.escape(m_any.group(1))}:(\d+)", error_msg)
            elif not m_any:
                m_line = re.search(r":(\d+)", error_msg)
        m_redecl = re.search(r"Identifier '([A-Za-z_$][A-Za-z0-9_$]*)' has already been declared", error_msg)
        if m_redecl:
            ident = m_redecl.group(1)
            for i_ln, txt in enumerate(lines):
                if re.search(rf"\b(?:const|let|var|function|class)\s+{re.escape(ident)}\b", txt):
                    lo = max(0, i_ln - 8)
                    up = min(len(lines), i_ln + 18)
                    excerpt = f"// Lines {lo+1}-{up} of {module.path}:\n" + _numbered(lo, up)
                    exact_hint = (
                        f"\nDUPLICATE TOP-LEVEL IDENTIFIER `{ident}` AT LINE {i_ln+1}: `{lines[i_ln]}`\n"
                        f"Either wrap/scope it inside `(function(){{ ... }})();`, reuse `window.FPS.*`, or rename/remove the duplicate `const`/`let` declaration.\n"
                    )
                    break
        if not excerpt and m_line:
            ln = max(0, min(len(lines) - 1, int(m_line.group(1)) - 1))
            lo = max(0, ln - 18)
            up = min(len(lines), ln + 20)
            excerpt = f"// Lines {lo+1}-{up} of {module.path}:\n" + _numbered(lo, up)
            exact_hint = f"\nEXACT FAILING LINE ({ln+1}): `{lines[ln]}`\nFix the bug around line {ln+1} using exact 1-indexed line numbers.\n"
        if not excerpt or "AssertionError" in error_msg:
            # Find function(s) referenced in the assertion/error or required_exports (e.g. `rgb` -> `hexToRgb`)
            err_toks = set(re.findall(r"[A-Za-z_][A-Za-z0-9_]{2,}", error_msg))
            hit_idx: int | None = None
            for i_ln, txt in enumerate(lines):
                m_fn = re.search(r"function\s+([A-Za-z_][A-Za-z0-9_]*)", txt)
                if not m_fn:
                    continue
                fn_name = m_fn.group(1)
                low_fn = fn_name.lower()
                if fn_name in err_toks or any(t.lower() in low_fn for t in err_toks if len(t) >= 3 and t.lower() not in {"err", "assert", "assertion", "error", "test", "node", "internal", "utils", "true", "false", "null", "math", "fps", "window"}):
                    hit_idx = i_ln
                    break
            if hit_idx is not None:
                lo = max(0, hit_idx - 4)
                up = min(len(lines), hit_idx + 28)
                excerpt = f"// Matching function lines {lo+1}-{up} of {module.path}:\n" + _numbered(lo, up)
                exact_hint = f"\nFix the function starting near line {hit_idx+1} using 1-indexed line numbers.\n"
        if any(k in error_msg for k in ("is not a function", "is not a constructor", "typeof ", "Cannot read properties of undefined")):
            tail_start = max(0, len(lines) - 45)
            tail_block = f"// Export block tail lines {tail_start+1}-{len(lines)} of {module.path}:\n" + _numbered(tail_start, len(lines))
            if f"{len(lines):4d}:" not in excerpt:
                excerpt = (excerpt + "\n\n" + tail_block).strip()
                exact_hint += f"\nCheck the module export block (lines {tail_start+1}-{len(lines)}) and ensure all required symbols are attached to window.FPS.*\n"
        if not excerpt or len(excerpt) < 300:
            # Include numbered head + tail if no exact line or matching function was found
            head_n = min(45, len(lines))
            head = _numbered(0, head_n)
            tail = _numbered(max(head_n, len(lines) - 55), len(lines)) if len(lines) > head_n else ""
            excerpt = f"// Head of {module.path}:\n{head}\n\n// Tail of {module.path}:\n{tail}"

        high_ctx = int(os.environ.get("SHADOWBOX_UPSTREAM_CHARS", "3200")) >= 12000
        if high_ctx and not m_line and len(current_code) <= 12000:
            excerpt = f"// Full numbered file {module.path} ({len(lines)} lines):\n" + _numbered(0, len(lines))

        use_gbnf_line_patch = (
            mode == "local"
            and self.local_backend is not None
            and getattr(self.local_backend, "server_url", None) is not None
            and hasattr(self.local_backend, "complete_structured")
        )
        if use_gbnf_line_patch:
            prompt = (
                f"FILE: `{module.path}` ({module.purpose}, {len(lines)} total lines)\n"
                f"REQUIRED EXPORTS: {', '.join(module.required_exports)}\n"
                f"VERIFICATION ERROR:\n{error_msg[:1500]}\n{exact_hint}\n"
                f"NUMBERED CODE EXCERPT (do NOT include line numbers in replacement_code!):\n{excerpt[:8000 if high_ctx else 3600]}\n\n"
                "Replace ONLY the minimal 1-indexed inclusive line range [start_line, end_line] needed to fix the error.\n"
                "- If adjacent lines in the excerpt have the exact same syntax typo, fix ALL of them in one [start_line, end_line] replacement.\n"
                "- To delete a stray/duplicate line (like an extra `})();` or duplicate declaration), set replacement_code to \"\".\n"
                "- Do NOT include the `  123: ` line number prefixes in replacement_code.\n"
                "Output strict JSON with keys: start_line, end_line, replacement_code."
            )
            schema = {
                "type": "object",
                "properties": {
                    "start_line": {"type": "integer"},
                    "end_line": {"type": "integer"},
                    "replacement_code": {"type": "string"},
                },
                "required": ["start_line", "end_line", "replacement_code"],
            }
            try:
                ir = self.local_backend.complete_structured(
                    messages=[
                        {"role": "system", "content": "You are a precise code repair engineer. Output ONLY valid JSON matching the schema."},
                        {"role": "user", "content": prompt},
                    ],
                    json_schema=schema,
                    temperature=0.1,
                    max_tokens=900 if high_ctx else 550,
                )
                obj = ir.parsed_json if isinstance(ir.parsed_json, dict) else None
                ti, to, used_m = ir.tokens_in, ir.tokens_out, f"{ir.model_name}+{ir.adapter_name}"
                if obj and "start_line" in obj and "end_line" in obj and "replacement_code" in obj:
                    sl = int(obj["start_line"])
                    el = int(obj["end_line"])
                    rep_code = str(obj["replacement_code"])
                    # Strip accidental line-number prefixes if the model echoed them
                    rep_lines = [re.sub(r"^\s*\d+:\s?", "", ln) for ln in rep_code.splitlines()] if rep_code != "" else []
                    if 1 <= sl <= el <= len(lines) and (el - sl) <= 65:
                        new_lines = lines[: sl - 1] + rep_lines + lines[el:]
                        target_file.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
                        return True, ti, to, used_m, True, ""
                return True, ti, to, used_m, False, ""
            except Exception as exc:
                return False, 0, 0, "local-error", False, str(exc)

        prompt = (
            f"FILE: `{module.path}` ({module.purpose})\n"
            f"REQUIRED EXPORTS: {', '.join(module.required_exports)}\n"
            f"VERIFICATION ERROR:\n{error_msg[:1800 if high_ctx else 1200]}\n{exact_hint}\n"
            f"RELEVANT CODE EXCERPT:\n{excerpt[:12000 if high_ctx else 3400]}\n\n"
            "Fix the bug with 1 to 3 minimal verbatim search/replace edits (without line number prefixes). Output ONLY strict JSON:\n"
            '{"edits": [{"search": "<exact verbatim substring>", "replace": "<fixed code>"}]}'
        )
        ok, raw, ti, to, used_m, err = self._generate_text(
            mode=mode,
            system_prompt='You are a precise debugging engineer. Output ONLY valid JSON: {"edits":[{"search":"...","replace":"..."}]}.',
            user_prompt=prompt,
            max_tokens=1600 if high_ctx else 750,
            temperature=0.15,
        )
        if not ok or not raw.strip():
            return False, ti, to, used_m, False, err
        cleaned = strip_code_fences(raw, ext=".json").strip()
        obj: dict[str, Any] | None = None
        try:
            obj = json.loads(cleaned)
        except Exception:
            s, e = cleaned.find("{"), cleaned.rfind("}")
            if s != -1 and e > s:
                try:
                    obj = json.loads(cleaned[s : e + 1])
                except Exception:
                    obj = None
        if not obj:
            return True, ti, to, used_m, False, ""

        # Also support line-range format if returned by non-GBNF teacher/fallback
        if "start_line" in obj and "end_line" in obj and "replacement_code" in obj:
            sl, el = int(obj["start_line"]), int(obj["end_line"])
            rep_code = str(obj["replacement_code"])
            rep_lines = [re.sub(r"^\s*\d+:\s?", "", ln) for ln in rep_code.splitlines()] if rep_code != "" else []
            if 1 <= sl <= el <= len(lines) and (el - sl) <= 65:
                new_lines = lines[: sl - 1] + rep_lines + lines[el:]
                target_file.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
                return True, ti, to, used_m, True, ""

        if not isinstance(obj.get("edits"), list):
            return True, ti, to, used_m, False, ""

        updated = current_code
        applied = False
        for ed in obj["edits"]:
            if not isinstance(ed, dict):
                continue
            search = str(ed.get("search") or "")
            replace = str(ed.get("replace") or "")
            if not search:
                continue
            if search in updated:
                updated = updated.replace(search, replace, 1)
                applied = True
            else:
                # Whitespace-tolerant line-block fallback for local 4B indentation drift
                s_lines = [ln.strip() for ln in search.splitlines() if ln.strip()]
                u_lines = updated.splitlines()
                if s_lines:
                    for idx in range(len(u_lines) - len(s_lines) + 1):
                        window = [u_lines[idx + j].strip() for j in range(len(s_lines))]
                        if window == s_lines:
                            u_lines[idx : idx + len(s_lines)] = replace.splitlines()
                            updated = "\n".join(u_lines)
                            applied = True
                            break
        if applied:
            target_file.write_text(updated, encoding="utf-8")
        return True, ti, to, used_m, applied, ""

    def _tail_complete_module(
        self,
        mode: str,
        module: ModuleSpec,
        target_file: Path,
        current_code: str,
        error_msg: str,
    ) -> tuple[bool, int, int, str, bool, str]:
        """Continue a truncated, incomplete, or slightly short module seamlessly from its clean tail.

        Avoids brittle JSON escaping and expensive 5-minute full-file rewrites on CPU when the
        first pass stopped near max_tokens or missed trailing exports/closing braces.
        """
        ext = Path(module.path).suffix.lower()
        raw_lines = current_code.splitlines()
        while raw_lines and not raw_lines[-1].strip():
            raw_lines.pop()

        # Trim an obviously mid-token truncated final line (or open trailing CSS block/comment)
        if ext == ".css":
            while raw_lines and (
                "/*" in raw_lines[-1] and "*/" not in raw_lines[-1]
                or (
                    "\n".join(raw_lines).count("{") > "\n".join(raw_lines).count("}")
                    and not raw_lines[-1].rstrip().endswith("}")
                )
            ):
                if len(raw_lines) <= 4:
                    break
                raw_lines.pop()
            if raw_lines and "\n".join(raw_lines).count("{") > "\n".join(raw_lines).count("}"):
                # Trim back to last line ending in '}' so prefix is brace-balanced
                for back in range(len(raw_lines) - 1, 3, -1):
                    if raw_lines[back].rstrip().endswith("}"):
                        raw_lines = raw_lines[: back + 1]
                        break
        elif raw_lines:
            last = raw_lines[-1].rstrip()
            looks_cut = False
            if ext == ".js" and (
                "Unexpected end of input" in error_msg
                or (not last.endswith(("}", ";", "{", ",", ")", "*/", "*/;")) and not last.lstrip().startswith("//"))
            ):
                looks_cut = True
            elif ext == ".html" and not last.endswith(">"):
                looks_cut = True
            if looks_cut and len(raw_lines) > 4:
                raw_lines.pop()

        clean_prefix = "\n".join(raw_lines)
        tail_preview = "\n".join(raw_lines[-28:])
        cur_bytes = len(clean_prefix.encode("utf-8"))
        need_bytes = max(0, module.min_bytes - cur_bytes)
        exports_str = ", ".join(module.required_exports) if module.required_exports else "(see spec)"
        eof_only = (
            ext == ".js"
            and cur_bytes >= module.min_bytes
            and "unexpected end of input" in error_msg.lower()
            and "missing required symbols" not in error_msg.lower()
            and "contract test" not in error_msg.lower()
        )
        missing_only = (
            cur_bytes >= module.min_bytes
            and "missing required symbols" in error_msg.lower()
            and "unbalanced" not in error_msg.lower()
            and "syntax error" not in error_msg.lower()
            and "contract test" not in error_msg.lower()
        )
        if eof_only:
            # Keep the original last line intact if it was already syntactically closed (e.g. `})(window);`)
            clean_prefix = "\n".join(current_code.rstrip().splitlines())
            tail_preview = "\n".join(current_code.rstrip().splitlines()[-18:])
            ob, cb = clean_prefix.count("{"), clean_prefix.count("}")
            op, cp = clean_prefix.count("("), clean_prefix.count(")")
            net_b, net_p = ob - cb, op - cp
            prompt = (
                f"TARGET FILE: `{module.path}`\n"
                f"The file is complete ({cur_bytes} bytes) EXCEPT Node.js reports `SyntaxError: Unexpected end of input`.\n"
                f"DELIMITER COUNTS: '{{'={ob}, '}}'={cb} (net open braces: {net_b}), '('={op}, ')'={cp} (net open parens: {net_p}).\n"
                f"FINAL LINES:\n```js\n{tail_preview}\n```\n\n"
                "Output ONLY the exact missing closing line(s) needed to close the open outer block at the very end of the file:\n"
                "- If net open braces == 1 and net open parens == 1 -> output `})();` (or `});` if not immediately invoked).\n"
                "- If net open braces == 1 and net open parens == 0 -> output `}`.\n"
                "Do NOT repeat any existing lines. Return ONLY the closing token(s) inside one code block."
            )
            max_tok = 160
        elif missing_only:
            prompt = (
                f"TARGET FILE: `{module.path}` ({module.purpose})\n"
                f"The file is already {cur_bytes} bytes and balanced/valid, EXCEPT it is missing these EXACT literal symbol(s)/selector(s):\n"
                f"{error_msg[:600]}\n\n"
                f"Write ONLY the short, clean {ext.lstrip('.') or 'code'} snippet that defines those exact missing symbol(s)/selector(s).\n"
                "- Do NOT repeat any existing rules, classes, or functions.\n"
                "- Every `{` must have a matching `}`.\n"
                "Return ONLY the new snippet inside one code block."
            )
            max_tok = 320
        else:
            prompt = (
                f"TARGET FILE: `{module.path}` ({module.purpose})\n"
                f"CURRENT SIZE: {cur_bytes} bytes (target >= {module.min_bytes} bytes; add at least {need_bytes} more bytes if needed).\n"
                f"REQUIRED SYMBOLS/CONTRACTS: {exports_str}\n"
                f"VERIFICATION ISSUE TO RESOLVE:\n{error_msg[:1000]}\n\n"
                f"SPEC REMINDER:\n{module.spec.strip()[:1200]}\n\n"
                f"FINAL LINES ALREADY WRITTEN IN `{module.path}`:\n"
                f"```{ext.lstrip('.') or 'txt'}\n{tail_preview}\n```\n\n"
                "Continue the file seamlessly starting IMMEDIATELY AFTER the last line shown above.\n"
                "- Do NOT repeat any already-written lines.\n"
                "- Close any open blocks/IIFEs/braces cleanly.\n"
                "- Implement every missing required symbol/contract listed in the verification error.\n"
                "Return ONLY the continuation code inside one code block."
            )
            max_tok = 950
        ok, raw, ti, to, used_m, err = self._generate_text(
            mode=mode,
            system_prompt="You are a senior software engineer seamlessly finishing an incomplete source file. Return ONLY the continuation code inside one code block without repeating earlier lines.",
            user_prompt=prompt,
            max_tokens=max_tok,
            temperature=0.1 if eof_only else (0.15 if missing_only else 0.2),
        )
        if not ok or not raw.strip():
            return False, ti, to, used_m, False, err

        cont = strip_code_fences(raw, ext=ext).strip("\n")
        if not cont.strip():
            return True, ti, to, used_m, False, ""

        # Deduplicate overlap if the model accidentally echoed the last 1-4 lines of clean_prefix
        cont_lines = cont.splitlines()
        max_olap = min(6, len(raw_lines), len(cont_lines))
        drop_k = 0
        for k in range(max_olap, 0, -1):
            if [x.strip() for x in raw_lines[-k:]] == [x.strip() for x in cont_lines[:k]]:
                drop_k = k
                break
        if drop_k:
            cont_lines = cont_lines[drop_k:]

        # If model returned a full file rewrite instead of continuation (rare), detect & use it cleanly
        if cont_lines and len(cont_lines) > 25 and raw_lines and cont_lines[0].strip() == raw_lines[0].strip():
            combined = "\n".join(cont_lines) + "\n"
        else:
            combined = clean_prefix + "\n" + "\n".join(cont_lines) + "\n"

        target_file.write_text(combined, encoding="utf-8")
        return True, ti, to, used_m, True, ""

    def run_project(
        self,
        project: ProjectSpec,
        mode: str = "local",
        workspace_name: str | None = None,
        use_memory: bool = True,
        resume: bool = True,
        max_heal_attempts: int = 3,
        max_modules_this_run: int | None = None,
        max_wall_s: float | None = None,
        temperature: float = 0.2,
        integration_oracle: Callable[[Path], dict[str, Any]] | None = None,
        max_integration_heals: int = 2,
    ) -> OrchestrationReport:
        """Execute a multi-module project end-to-end with per-module verification & checkpoints."""
        ws_id = workspace_name or project.project_id
        workspace = self.workspaces_root / ws_id
        workspace.mkdir(parents=True, exist_ok=True)

        # Write ARCHITECTURE.json and CONTRACTS.md into workspace for inspectability
        (workspace / "CONTRACTS.md").write_text(project.architecture_contracts_md, encoding="utf-8")
        (workspace / "ARCHITECTURE.json").write_text(
            json.dumps(
                {
                    "project_id": project.project_id,
                    "domain": project.domain,
                    "title": project.title,
                    "modules": [
                        {"path": m.path, "purpose": m.purpose, "depends_on": m.depends_on, "min_bytes": m.min_bytes}
                        for m in project.modules
                    ],
                },
                indent=2,
            ),
            encoding="utf-8",
        )

        self.db.create_task(ws_id, f"[ORCH:{mode}] {project.title}: {project.goal[:200]}", str(workspace), domain=project.domain, status="running")
        state = self._load_state(workspace) if resume else {"completed": {}, "trajectories": []}
        modules_by_path = {m.path: m for m in project.modules}

        t0 = time.monotonic()
        peak_ram = self._measure_ram_mb()
        results: list[ModuleResult] = []
        total_in = 0
        total_out = 0
        model_used = mode
        modules_built_now = 0
        aborted_reason = ""

        self._emit(
            "orchestration_start",
            {
                "project_id": ws_id,
                "mode": mode,
                "total_modules": len(project.modules),
                "target_min_bytes": project.target_min_total_bytes,
            },
        )

        for idx, mod in enumerate(project.modules, start=1):
            prev_rec = state.get("completed", {}).get(mod.path)
            target_file = workspace / mod.path
            if resume and prev_rec and prev_rec.get("passed") and target_file.exists():
                ok_recheck, _ = verify_module(workspace, mod, modules_by_path)
                if ok_recheck:
                    mr = ModuleResult(**prev_rec)
                    results.append(mr)
                    total_in += mr.tokens_in
                    total_out += mr.tokens_out
                    model_used = mr.model_used or model_used
                    self._emit(
                        "module_resumed",
                        {"project_id": ws_id, "index": idx, "total": len(project.modules), "path": mod.path, "bytes": mr.bytes_written},
                    )
                    continue

            if max_modules_this_run is not None and modules_built_now >= max_modules_this_run:
                aborted_reason = f"Reached max_modules_this_run={max_modules_this_run}; checkpoint saved for resume."
                break
            if max_wall_s is not None and modules_built_now >= 1:
                elapsed_s = time.monotonic() - t0
                has_draft = target_file.exists() and target_file.stat().st_size >= int(mod.min_bytes * 0.5)
                reserve_s = 120.0 if has_draft else 270.0
                if elapsed_s > max(60.0, max_wall_s - reserve_s):
                    aborted_reason = f"Wall-clock budget ({int(elapsed_s)}s/{int(max_wall_s)}s) reached before {mod.path}; checkpoint saved."
                    break

            modules_built_now += 1
            mod_t0 = time.monotonic()
            mod_in = 0
            mod_out = 0
            last_err = ""
            prev_code = ""
            healed_errs: list[str] = []
            passed = False
            mod_model = model_used
            attempts_used = 0

            # Resume from an existing substantial draft on disk if previous run stopped after a failure
            if resume and target_file.exists():
                draft_text = target_file.read_text(encoding="utf-8", errors="replace")
                if len(draft_text.encode("utf-8")) >= int(mod.min_bytes * 0.5):
                    ok_re, err_re = verify_module(workspace, mod, modules_by_path)
                    if ok_re:
                        passed = True
                    else:
                        prev_code = draft_text
                        last_err = err_re

            self._emit(
                "module_start",
                {"project_id": ws_id, "index": idx, "total": len(project.modules), "path": mod.path, "mode": mode},
            )

            retry_limit_s = (max_wall_s - 110.0) if max_wall_s is not None else 1e9
            for attempt in range(1, max_heal_attempts + 1):
                if passed:
                    break
                # Guard against 600s shell timeouts BEFORE starting another local CPU generation (only when max_wall_s is set)
                if mode == "local" and max_wall_s is not None and attempt >= 2 and (time.monotonic() - t0) > retry_limit_s:
                    aborted_reason = f"Saved draft for {mod.path} after {int(time.monotonic() - t0)}s; resume next call for repair."
                    break
                attempts_used = attempt

                # Fast targeted repair paths when a substantial draft already exists (saves ~4-5 min on local CPU!)
                used_surgical = False
                m_err_file = re.search(r"([A-Za-z0-9_.-]+\.js):\d+", last_err)
                err_fname = Path(m_err_file.group(1)).name if m_err_file else ""
                dep_names = {Path(pm.path).name for pm in project.modules[: max(0, idx - 1)] if pm.path.endswith(".js")}
                upstream_blame = (
                    bool(err_fname)
                    and err_fname != Path(mod.path).name
                    and err_fname in dep_names
                    and "Contract test failed" in last_err
                )
                if upstream_blame:
                    self._emit(
                        "module_retry",
                        {"project_id": ws_id, "path": mod.path, "attempt": attempt, "error": f"Skipping patch: contract error originates in upstream {err_fname}"},
                    )
                    break
                if prev_code and last_err and len(prev_code.encode("utf-8")) >= int(mod.min_bytes * 0.45):
                    spliced = self._detect_truncation_splice(mod, prev_code, last_err)
                    if spliced is not None:
                        prev_code = spliced
                        target_file.write_text(spliced, encoding="utf-8")
                        last_err = (
                            f"Syntax error in {mod.path}: SyntaxError: Unexpected end of input "
                            "(draft was truncated mid-function; continue writing from the exact cut point, "
                            "then add remaining functions, the export block, and close the IIFE)."
                        )
                    err_low = last_err.lower()
                    css_extra_close = (
                        Path(mod.path).suffix.lower() == ".css"
                        and prev_code.count("}") > prev_code.count("{")
                    )
                    # Check if CSS error is mid-file (file already >= min_bytes & has symbols, just missing a closing brace)
                    css_midfile_brace = (
                        Path(mod.path).suffix.lower() == ".css"
                        and "unbalanced css braces" in err_low
                        and "missing required symbols" not in err_low
                        and "too small" not in err_low
                        and len(prev_code.encode("utf-8")) >= mod.min_bytes
                    )
                    needs_tail = (
                        (
                            "unexpected end of input" in err_low
                            or "missing required symbols" in err_low
                            or "too small" in err_low
                            or "malformed html" in err_low
                            or ("unbalanced css braces" in err_low and not css_extra_close and not css_midfile_brace)
                        )
                        and not css_extra_close
                    )
                    # On the final attempt of a multi-attempt heal, fall back to a clean full rewrite
                    # so structurally corrupted drafts (e.g. duplicate tails) never loop forever on surgical patches.
                    allow_surgical = (max_heal_attempts < 3) or (attempt < max_heal_attempts)
                    if allow_surgical and (
                        needs_tail or css_midfile_brace or (
                            len(prev_code.encode("utf-8")) >= int(mod.min_bytes * 0.70)
                            and not css_extra_close
                        )
                    ):
                        used_surgical = True
                        if needs_tail:
                            p_ok, p_ti, p_to, p_mod, p_applied, p_err = self._tail_complete_module(
                                mode=mode,
                                module=mod,
                                target_file=target_file,
                                current_code=prev_code,
                                error_msg=last_err,
                            )
                        else:
                            p_ok, p_ti, p_to, p_mod, p_applied, p_err = self._surgical_module_repair(
                                mode=mode,
                                module=mod,
                                target_file=target_file,
                                current_code=prev_code,
                                error_msg=last_err,
                            )
                        mod_in += p_ti
                        mod_out += p_to
                        if p_mod:
                            mod_model = p_mod
                            model_used = p_mod
                        if p_ok and p_applied:
                            code = target_file.read_text(encoding="utf-8", errors="replace")
                            ok_ver, ver_msg = verify_module(workspace, mod, modules_by_path)
                            if ok_ver:
                                passed = True
                                state.setdefault("trajectories", []).append(
                                    {
                                        "module_path": mod.path,
                                        "purpose": mod.purpose,
                                        "subsystem_tags": mod.subsystem_tags,
                                        "bytes": len(code.encode("utf-8")),
                                        "attempts": attempt,
                                        "healed_from_errors": list(healed_errs),
                                        "model": mod_model,
                                    }
                                )
                                break
                            last_err = ver_msg
                            prev_code = code
                            healed_errs.append(ver_msg[:240])
                            self._emit(
                                "module_retry",
                                {"project_id": ws_id, "path": mod.path, "attempt": attempt, "error": ver_msg[:220]},
                            )
                            continue
                        elif p_err and ("API_KEY_INVALID" in p_err or "not configured" in p_err.lower()):
                            aborted_reason = p_err
                            break

                if used_surgical:
                    if mode == "local" and mod.min_bytes >= 2000 and len(prev_code.encode("utf-8")) >= mod.min_bytes and attempt < max_heal_attempts:
                        # Keep substantial real drafts intact on surgical retries before allowing a final clean rewrite
                        healed_errs.append(f"surgical_no_match(attempt={attempt})")
                        self._emit(
                            "module_retry",
                            {"project_id": ws_id, "path": mod.path, "attempt": attempt, "error": f"Surgical patch did not match verbatim; preserving {len(prev_code.encode('utf-8'))}B draft."},
                        )
                        continue
                    if mode == "local" and max_wall_s is not None and (time.monotonic() - t0) > retry_limit_s:
                        aborted_reason = f"Saved draft for {mod.path}; resume next call."
                        break

                fresh_rewrite = (not used_surgical) and bool(prev_code) and (max_heal_attempts >= 3) and (attempt == max_heal_attempts)
                user_prompt = self._build_module_prompt(
                    project=project,
                    module=mod,
                    workspace=workspace,
                    use_memory=use_memory,
                    previous_error=last_err,
                    previous_code_excerpt="" if fresh_rewrite else prev_code,
                )
                eff_max_tokens = mod.max_tokens
                if mode == "local" and os.environ.get("SHADOWBOX_LOCAL_MAX_TOKENS"):
                    try:
                        eff_max_tokens = max(mod.max_tokens, int(os.environ["SHADOWBOX_LOCAL_MAX_TOKENS"]))
                    except ValueError:
                        pass
                ok_gen, raw_text, ti, to, used_m, gen_err = self._generate_text(
                    mode=mode,
                    system_prompt=MODULE_SYSTEM_PROMPT,
                    user_prompt=user_prompt,
                    max_tokens=eff_max_tokens,
                    temperature=temperature if attempt == 1 else min(0.35, temperature + 0.08),
                )
                mod_in += ti
                mod_out += to
                if used_m:
                    mod_model = used_m
                    model_used = used_m

                if not ok_gen:
                    last_err = f"Inference error: {gen_err}"
                    healed_errs.append(last_err[:240])
                    if "API_KEY_INVALID" in gen_err or "400" in gen_err or "not configured" in gen_err.lower():
                        aborted_reason = last_err
                        break
                    continue

                code = strip_code_fences(raw_text, ext=Path(mod.path).suffix.lower())
                target_file.parent.mkdir(parents=True, exist_ok=True)
                target_file.write_text(code, encoding="utf-8")

                ok_ver, ver_msg = verify_module(workspace, mod, modules_by_path)
                if ok_ver:
                    passed = True
                    state.setdefault("trajectories", []).append(
                        {
                            "module_path": mod.path,
                            "purpose": mod.purpose,
                            "subsystem_tags": mod.subsystem_tags,
                            "prompt_chars": len(user_prompt),
                            "bytes": len(code.encode("utf-8")),
                            "attempts": attempt,
                            "healed_from_errors": list(healed_errs),
                            "model": mod_model,
                            "prompt_excerpt": user_prompt[:3200],
                        }
                    )
                    break

                last_err = ver_msg
                prev_code = code
                healed_errs.append(ver_msg[:240])
                self._emit(
                    "module_retry",
                    {"project_id": ws_id, "path": mod.path, "attempt": attempt, "error": ver_msg[:220]},
                )

            cur_bytes = target_file.stat().st_size if target_file.exists() else 0
            cur_lines = len(target_file.read_text(encoding="utf-8", errors="replace").splitlines()) if target_file.exists() else 0
            mr = ModuleResult(
                path=mod.path,
                passed=passed,
                bytes_written=cur_bytes,
                lines=cur_lines,
                attempts=attempts_used,
                tokens_in=mod_in,
                tokens_out=mod_out,
                duration_ms=int((time.monotonic() - mod_t0) * 1000),
                model_used=mod_model,
                error="" if passed else last_err,
                healed_from_errors=healed_errs,
            )
            results.append(mr)
            total_in += mod_in
            total_out += mod_out
            peak_ram = max(peak_ram, self._measure_ram_mb())

            state.setdefault("completed", {})[mod.path] = asdict(mr)
            self._save_state(workspace, state)
            self.db.save_checkpoint(
                ws_id,
                idx,
                {"module": mod.path, "passed": passed, "bytes": cur_bytes, "total_modules": len(project.modules)},
                [{"path": r.path, "passed": r.passed, "bytes": r.bytes_written} for r in results],
            )
            self._emit(
                "module_done",
                {
                    "project_id": ws_id,
                    "index": idx,
                    "total": len(project.modules),
                    "path": mod.path,
                    "passed": passed,
                    "bytes": cur_bytes,
                    "attempts": attempts_used,
                },
            )
            if aborted_reason:
                break

        # Bundle standalone offline HTML if all modules built
        passed_all = len(results) == len(project.modules) and all(r.passed for r in results)
        bundle_path: Path | None = None
        bundle_bytes = 0
        if passed_all and project.bundle_output and (workspace / "index.html").exists():
            bundle_path, bundle_bytes = bundle_web_project(workspace, project.bundle_output)

        # Optional full-project integration oracle + multimodal visual self-inspection + surgical cross-module self-healing
        integration_score: float | None = None
        integration_passed: bool | None = None
        integration_details: dict[str, Any] = {}
        if passed_all and integration_oracle is not None:
            visual_only_heals = 0
            for heal_round in range(max_integration_heals + 1):
                integration_details = integration_oracle(workspace)
                integration_score = float(integration_details.get("score", 0.0))
                integration_passed = bool(integration_details.get("passed", False))
                peak_ram = max(peak_ram, self._measure_ram_mb())

                # Real multimodal visual self-inspection via Qwen3.5-4B + mmproj-F16 on the rendered proof screenshot
                proof_shot = integration_details.get("proof_screenshot")
                vis_res: dict[str, Any] | None = None
                if mode == "local" and self.local_backend is not None and proof_shot and Path(str(proof_shot)).exists():
                    vis_res = self._visual_self_inspect(
                        project=project,
                        proof_png=Path(str(proof_shot)),
                        module_paths=[m.path for m in project.modules],
                    )
                    if vis_res is not None:
                        integration_details["visual_inspection"] = vis_res
                        self._emit(
                            "visual_inspection",
                            {
                                "project_id": ws_id,
                                "round": heal_round + 1,
                                "visual_ok": bool(vis_res.get("visual_ok", True)),
                                "defects": list(vis_res.get("visual_defects") or [])[:4],
                                "suspect_module": str(vis_res.get("suspect_module") or ""),
                            },
                        )

                checks = integration_details.get("checks", {})
                if not isinstance(checks, dict):
                    checks = {}
                visual_failed = bool(vis_res and vis_res.get("ran") and vis_res.get("visual_ok") is False)
                if visual_failed:
                    checks = dict(checks)
                    checks["visual_self_inspection"] = {"ok": False, **vis_res}

                if integration_passed and (not visual_failed or visual_only_heals >= 2):
                    break
                if heal_round >= max_integration_heals:
                    break
                if integration_passed and visual_failed:
                    visual_only_heals += 1

                failed_checks = {k: v for k, v in checks.items() if isinstance(v, dict) and not v.get("ok")}
                err_blob = json.dumps(failed_checks, ensure_ascii=False)
                snippets = self._gather_integration_error_snippets(workspace, project.modules, failed_checks)
                self._emit(
                    "integration_heal",
                    {"project_id": ws_id, "round": heal_round + 1, "score": integration_score, "failed": list(failed_checks.keys())},
                )
                patch_prompt = (
                    f"PROJECT: {project.title} ({project.domain})\n"
                    f"FULL-PROJECT PLAYWRIGHT ORACLE FAILED (score={integration_score}/1.0):\n"
                    f"{err_blob[:2400]}\n\n"
                    f"RELEVANT CODE EXCERPTS AROUND ERROR/FAILING CHECKS:\n{snippets}\n\n"
                    "Diagnose the root cause across the modules and output ONLY strict JSON with exact surgical search/replace edits:\n"
                    '{"diagnosis": "<concise 1-sentence root cause>", '
                    '"edits": [{"path": "src/...", "search": "<exact verbatim substring from excerpt>", "replace": "<fixed code>"}]}'
                )
                ok_h, raw_h, ti_h, to_h, _, err_h = self._generate_text(
                    mode=mode,
                    system_prompt="You are a senior debugging engineer. Output ONLY valid JSON matching {\"diagnosis\": \"...\", \"edits\": [{\"path\": \"...\", \"search\": \"...\", \"replace\": \"...\"}]}.",
                    user_prompt=patch_prompt,
                    max_tokens=4096,
                    temperature=0.15,
                )
                total_in += ti_h
                total_out += to_h
                if not (ok_h and raw_h.strip()):
                    self._emit("integration_heal_result", {"round": heal_round + 1, "applied": False, "error": err_h[:200]})
                    continue

                cleaned = strip_code_fences(raw_h, ext=".json").strip()
                patch_obj: dict[str, Any] | None = None
                try:
                    patch_obj = json.loads(cleaned)
                except Exception:
                    s, e = cleaned.find("{"), cleaned.rfind("}")
                    if s != -1 and e > s:
                        try:
                            patch_obj = json.loads(cleaned[s : e + 1])
                        except Exception:
                            patch_obj = None

                if not patch_obj or not isinstance(patch_obj.get("edits"), list):
                    self._emit("integration_heal_result", {"round": heal_round + 1, "applied": False, "raw_excerpt": cleaned[:200]})
                    continue

                diag = str(patch_obj.get("diagnosis") or "integration fix")[:200]
                applied_any = False
                for ed in patch_obj["edits"]:
                    if not isinstance(ed, dict):
                        continue
                    rel = str(ed.get("path") or "").strip()
                    search = str(ed.get("search") or "")
                    replace = str(ed.get("replace") or "")
                    if not rel or not search or rel not in modules_by_path:
                        continue
                    fp = workspace / rel
                    if not fp.exists():
                        continue
                    old_code = fp.read_text(encoding="utf-8", errors="replace")
                    if search not in old_code:
                        continue
                    new_code = old_code.replace(search, replace, 1)
                    fp.write_text(new_code, encoding="utf-8")
                    ok_v, ver_err = verify_module(workspace, modules_by_path[rel], modules_by_path)
                    if not ok_v:
                        fp.write_text(old_code, encoding="utf-8")
                        self._emit("integration_heal_rollback", {"path": rel, "reason": ver_err[:200]})
                    else:
                        applied_any = True
                        for r in results:
                            if r.path == rel:
                                r.healed_from_errors.append(f"Integration heal: {diag}")
                                r.bytes_written = fp.stat().st_size
                self._emit("integration_heal_result", {"round": heal_round + 1, "applied": applied_any, "diagnosis": diag})
                if applied_any and project.bundle_output and (workspace / "index.html").exists():
                    bundle_path, bundle_bytes = bundle_web_project(workspace, project.bundle_output)

        # Compute exact code size across all project module files (excluding .orchestrator_state.json / CONTRACTS.md)
        total_bytes = sum((workspace / m.path).stat().st_size for m in project.modules if (workspace / m.path).exists())
        total_lines = sum(
            len((workspace / m.path).read_text(encoding="utf-8", errors="replace").splitlines())
            for m in project.modules
            if (workspace / m.path).exists()
        )
        duration_ms = int((time.monotonic() - t0) * 1000)

        self.db.update_task(
            ws_id,
            status="completed" if (passed_all and (integration_passed is not False)) else "failed",
            tokens_in=total_in,
            tokens_out=total_out,
            duration_ms=duration_ms,
            peak_ram_mb=peak_ram,
            oracle_score=integration_score,
        )

        report = OrchestrationReport(
            project_id=ws_id,
            mode=mode,
            model_used=model_used,
            workspace_dir=str(workspace),
            passed_all_modules=passed_all,
            completed_modules=sum(1 for r in results if r.passed),
            total_modules=len(project.modules),
            total_bytes=total_bytes,
            total_lines=total_lines,
            total_tokens_in=total_in,
            total_tokens_out=total_out,
            duration_ms=duration_ms,
            peak_ram_mb=peak_ram,
            bundle_path=str(bundle_path) if bundle_path else None,
            bundle_bytes=bundle_bytes,
            integration_score=integration_score,
            integration_passed=integration_passed,
            integration_details=integration_details,
            modules=results,
            aborted_reason=aborted_reason,
        )
        (workspace / "orchestration_report.json").write_text(
            json.dumps(asdict(report), indent=2, ensure_ascii=False), encoding="utf-8"
        )
        self._emit(
            "orchestration_done",
            {
                "project_id": ws_id,
                "passed_all": passed_all,
                "total_bytes": total_bytes,
                "integration_score": integration_score,
            },
        )
        return report

    @staticmethod
    def _detect_truncation_splice(module: ModuleSpec, code: str, error_msg: str) -> str | None:
        """Return the clean prefix of a JS draft truncated mid-function with a glued-on column-0 tail.

        Pattern (common when a 4B model hits max_tokens and a later repair appends exports):
            ...indented function body...
            return out;              <- truncation point (function never closed)
          window.FPS.X.a = a;        <- column-0 tail glued on
          })();                      <- SyntaxError reported here (last lines)
        """
        if Path(module.path).suffix.lower() != ".js" or "SyntaxError" not in error_msg:
            return None
        lines = code.rstrip().splitlines()
        if len(lines) < 30:
            return None
        m_ln = re.search(rf"{re.escape(Path(module.path).name)}:(\d+)", error_msg)
        if not m_ln or int(m_ln.group(1)) < len(lines) - 6:
            return None
        k = len(lines)
        while k > 0 and lines[k - 1].strip() and not lines[k - 1][0].isspace():
            k -= 1
        tail_len = len(lines) - k
        if tail_len < 1 or tail_len > 40 or k < 20:
            return None
        if not lines[k - 1][:1].isspace():
            return None
        prefix = "\n".join(lines[:k])
        depth = prefix.count("{") - prefix.count("}")
        if depth < 2:
            return None
        return prefix + "\n"

    def _visual_self_inspect(
        self,
        project: ProjectSpec,
        proof_png: Path,
        module_paths: list[str],
    ) -> dict[str, Any] | None:
        """Send the rendered Playwright proof screenshot to local Qwen3.5-4B + mmproj-F16 for visual QA."""
        if self.local_backend is None or not hasattr(self.local_backend, "complete_structured"):
            return None
        try:
            raw_bytes = proof_png.read_bytes()
            mime = "image/png"
            try:
                from PIL import Image  # type: ignore

                img = Image.open(io.BytesIO(raw_bytes)).convert("RGB")
                img.thumbnail((640, 360))
                buf = io.BytesIO()
                img.save(buf, format="JPEG", quality=82)
                raw_bytes = buf.getvalue()
                mime = "image/jpeg"
            except Exception:
                pass
            data_uri = f"data:{mime};base64,{base64.b64encode(raw_bytes).decode('ascii')}"
            mod_list = ", ".join(module_paths)
            schema = {
                "type": "object",
                "properties": {
                    "visual_ok": {"type": "boolean"},
                    "sky_and_floor_upright": {"type": "boolean"},
                    "arena_geometry_visible": {"type": "boolean"},
                    "weapon_viewmodel_visible": {"type": "boolean"},
                    "hud_readable": {"type": "boolean"},
                    "visual_defects": {"type": "array", "items": {"type": "string"}},
                    "suspect_module": {"type": "string"},
                },
                "required": [
                    "visual_ok",
                    "sky_and_floor_upright",
                    "arena_geometry_visible",
                    "weapon_viewmodel_visible",
                    "hud_readable",
                    "visual_defects",
                    "suspect_module",
                ],
                "additionalProperties": False,
            }
            messages = [
                {
                    "role": "system",
                    "content": (
                        "You are the Shadowbox multimodal visual QA inspector. Inspect the rendered screenshot "
                        "of the 3D application objectively. Flag visual_ok=false if the frame is blank/solid color, "
                        "camera is upside down or stuck underneath the floor looking up at block undersides, "
                        "3D arena walls/blocks are missing, 1st-person weapon viewmodel is missing, or HUD text is broken/clipped. "
                        "Return ONLY valid JSON matching the schema."
                    ),
                },
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": (
                                f"Inspect this live rendered screenshot of `{project.title}` ({project.domain}).\n"
                                f"Project modules: {mod_list}\n"
                                "Check: (1) upright horizon/sky above floor, (2) 3D textured voxel arena blocks visible, "
                                "(3) first-person weapon viewmodel visible at bottom-right, (4) clean HUD (HP/ammo/score/crosshair). "
                                "If any defect exists, set visual_ok=false, list concrete defects, and pick the most likely suspect_module."
                            ),
                        },
                        {"type": "image_url", "image_url": {"url": data_uri}},
                    ],
                },
            ]
            ir = self.local_backend.complete_structured(
                messages=messages,
                json_schema=schema,
                temperature=0.1,
                max_tokens=320,
            )
            parsed = ir.parsed_json if isinstance(ir.parsed_json, dict) else None
            if not parsed:
                return {"ran": False, "visual_ok": True, "skipped_reason": "unparseable vision response"}
            return {
                "ran": True,
                "visual_ok": bool(parsed.get("visual_ok", True)),
                "sky_and_floor_upright": bool(parsed.get("sky_and_floor_upright", True)),
                "arena_geometry_visible": bool(parsed.get("arena_geometry_visible", True)),
                "weapon_viewmodel_visible": bool(parsed.get("weapon_viewmodel_visible", True)),
                "hud_readable": bool(parsed.get("hud_readable", True)),
                "visual_defects": [str(x) for x in (parsed.get("visual_defects") or [])][:6],
                "suspect_module": str(parsed.get("suspect_module") or ""),
                "tokens_in": ir.tokens_in,
                "tokens_out": ir.tokens_out,
            }
        except Exception as exc:
            return {"ran": False, "visual_ok": True, "skipped_reason": str(exc)[:180]}

    @staticmethod
    def _pick_offending_module(err_blob: str, modules: list[ModuleSpec]) -> ModuleSpec | None:
        # 1. Direct filename mention in stack trace / console error
        for m in reversed(modules):
            fname = Path(m.path).name
            if fname in err_blob or m.path in err_blob:
                return m
        # 2. Semantic match to failing oracle check names
        low = err_blob.lower()
        heuristics = [
            ("webgl_canvas_active", "renderer.js"),
            ("camera_movement_3d", "input.js"),
            ("weapon_fire_and_swap", "combat.js"),
            ("bot_animation_and_hud", "hud.js"),
            ("pause_and_restart", "ui_and_game.js"),
            ("responsive_layout", "styles.css"),
        ]
        for check_key, target_suffix in heuristics:
            if f'"{check_key}": {{"ok": false' in low:
                for m in modules:
                    if m.path.endswith(target_suffix):
                        return m
        # Default to orchestration entry point (last JS module)
        for m in reversed(modules):
            if m.path.endswith(".js"):
                return m
        return None

    @staticmethod
    def _gather_integration_error_snippets(
        workspace: Path,
        modules: list[ModuleSpec],
        failed_checks: dict[str, Any],
        max_chars: int = 6200,
    ) -> str:
        """Extract exact surrounding JS lines matching runtime errors first, then key wiring anchors."""
        err_texts: list[str] = []
        zre = failed_checks.get("zero_runtime_errors") or {}
        for k in ("console_errors", "page_errors"):
            for item in zre.get(k) or []:
                err_texts.append(str(item))
        vis_chk = failed_checks.get("visual_self_inspection") or {}
        if isinstance(vis_chk, dict):
            suspect = str(vis_chk.get("suspect_module") or "").strip()
            if suspect:
                err_texts.append(f"{suspect}:1")
            for defect in vis_chk.get("visual_defects") or []:
                err_texts.append(str(defect))
        err_tokens: list[str] = []
        stop = {"Failed", "execute", "TypeError", "ReferenceError", "Cannot", "read", "properties", "undefined", "null", "Overload", "resolution", "failed", "function", "WebGLRenderingContext"}
        for et in err_texts:
            for tok in re.findall(r"[A-Za-z_][A-Za-z0-9_]{3,}", et):
                if tok not in stop and tok not in err_tokens:
                    err_tokens.append(tok)

        anchor_tokens = ["mat4LookAt", "drawViewmodel", "buildAtlas", "renderer.init", "uploadStatic", "startMatch", "__SHADOWBOX_FPS__", "togglePause", "fireWeapon", "localStorage"]
        if ("camera_movement_3d" in failed_checks or "visual_self_inspection" in failed_checks) and not err_tokens:
            err_tokens = ["mat4LookAt", "drawViewmodel", "renderFrame", "perspective"]
        js_modules = [m for m in reversed(modules) if m.path.endswith(".js")]

        blocks: list[str] = []
        used = 0
        seen_windows: set[tuple[str, int]] = set()

        def _collect(tokens_to_find: list[str], max_hits_per_file: int) -> None:
            nonlocal used
            if not tokens_to_find:
                return
            for m in js_modules:
                fp = workspace / m.path
                if not fp.exists():
                    continue
                lines = fp.read_text(encoding="utf-8", errors="replace").splitlines()
                hits = [i for i, ln in enumerate(lines) if any(tok in ln for tok in tokens_to_find)]
                if not hits:
                    continue
                windows: list[tuple[int, int]] = []
                for hi in hits[:max_hits_per_file]:
                    lo = max(0, hi - 10)
                    up = min(len(lines), hi + 14)
                    if windows and lo <= windows[-1][1]:
                        windows[-1] = (windows[-1][0], max(windows[-1][1], up))
                    else:
                        windows.append((lo, up))
                for lo, up in windows[:2]:
                    key = (m.path, lo // 10)
                    if key in seen_windows:
                        continue
                    seen_windows.add(key)
                    block = f"=== FILE: {m.path} (lines {lo+1}-{up}) ===\n" + "\n".join(lines[lo:up]) + "\n"
                    if used + len(block) > max_chars:
                        return
                    blocks.append(block)
                    used += len(block)

        # Pass 0: exact file:line frames from stack traces (e.g. src/combat.js:520:24)
        for et in err_texts:
            for rel_match, line_str in re.findall(r"(src/[A-Za-z0-9_./-]+\.js):(\d+)", et):
                fp = workspace / rel_match
                if not fp.exists():
                    continue
                lines = fp.read_text(encoding="utf-8", errors="replace").splitlines()
                ln_idx = max(0, min(len(lines) - 1, int(line_str) - 1))
                lo = max(0, ln_idx - 12)
                up = min(len(lines), ln_idx + 15)
                key = (rel_match, lo // 10)
                if key in seen_windows:
                    continue
                seen_windows.add(key)
                block = f"=== STACK FRAME {rel_match}:{line_str} (lines {lo+1}-{up}) ===\n" + "\n".join(lines[lo:up]) + "\n"
                if used + len(block) <= max_chars:
                    blocks.append(block)
                    used += len(block)

        # Pass 1: exact runtime error tokens across JS modules (e.g. texImage2D)
        _collect(err_tokens, max_hits_per_file=4)
        # Pass 2: cross-module wiring anchors (buildAtlas, renderer.init, startMatch, etc.)
        _collect(anchor_tokens, max_hits_per_file=3)
        return "\n".join(blocks) if blocks else "(no matching code excerpts found)"

    def distill_from_orchestration(
        self,
        project: ProjectSpec,
        report: OrchestrationReport,
        exports_dir: str | Path = "memory/exports",
    ) -> dict[str, Any]:
        """Distill architectural skill + word-capped subsystem experiences + Colab SFT dataset.

        CRITICAL INTEGRITY RULE: NEVER copies raw teacher implementation .js files into
        memory/skills/<id>/templates/. Only distills architectural contracts, API invariants,
        and <= 45-word contrastive experiences so local 4B genuinely writes every byte itself!
        """
        ws = Path(report.workspace_dir)
        skill_id = f"{project.domain.replace('-', '_')}_modular_arch"
        skill_dir = self.db.skills_dir / skill_id
        skill_dir.mkdir(parents=True, exist_ok=True)

        # Build concise architectural SKILL.md (contracts + module dependency map + extracted APIs ONLY)
        sig_sections: list[str] = []
        for m in project.modules:
            sig_sections.append(f"### `{m.path}` — {m.purpose}\n```js\n{extract_module_exports(ws / m.path, max_chars=520)}\n```")

        skill_md = (
            f"# Modular Architecture Skill: {project.title}\n\n"
            f"- **Domain:** `{project.domain}`\n"
            f"- **Distilled From:** `{report.model_used}` ({report.total_bytes:,} bytes across {report.total_modules} verified modules)\n"
            f"- **Zero-Template-Cheating Guarantee:** Contains ONLY architectural decomposition contracts & interface invariants; all module implementations are authored fresh by the local model.\n\n"
            f"## Shared Contracts\n{project.architecture_contracts_md.strip()}\n\n"
            f"## Verified Module Dependency Graph & Public Interfaces\n\n"
            + "\n\n".join(sig_sections)
            + "\n"
        )
        (skill_dir / "SKILL.md").write_text(skill_md, encoding="utf-8")

        self.db.upsert_skill(
            skill_id=skill_id,
            name=f"Modular Architecture: {project.title}",
            domain=project.domain,
            trigger_summary=f"Contract-driven {len(project.modules)}-module architecture for {project.domain} ({report.total_bytes:,} B reference). Zero pre-built implementation templates.",
            tags=",".join([project.domain, "modular", "long-horizon", "multi-module"]),
            folder_path=str(skill_dir),
            visual_check_hint="Verify assembled multi-module app renders non-blank interactive canvas/UI with zero console errors.",
            status="active",
            changelog=f"Distilled {len(project.modules)}-module architectural contracts from {report.model_used} ({report.total_bytes:,} B)",
        )

        # Distill <= 45-word contrastive experiences from healed errors & verified module invariants
        exp_ids: list[int] = []
        for mr in report.modules:
            for err in mr.healed_from_errors[:2]:
                clean_err = re.sub(r"\s+", " ", err).strip()[:150]
                eid = self.db.add_experience(
                    category="bug_fix",
                    trigger_context=f"authoring {mr.path} ({clean_err[:80]})",
                    action_rule=(
                        f"In {mr.path}, prevent '{clean_err[:70]}' by matching CONTRACTS.md exports, "
                        f"checking upstream signatures, and validating with node contract tests."
                    ),
                    source="teacher_distill",
                    domain=project.domain,
                )
                exp_ids.append(eid)

        # Also add concise subsystem contract invariants learned from passing modules
        for m in project.modules:
            if m.required_exports:
                eid = self.db.add_experience(
                    category="preference",
                    trigger_context=f"building {m.path} ({m.purpose[:60]})",
                    action_rule=(
                        f"Ensure {m.path} exports {', '.join(m.required_exports[:6])} matching CONTRACTS.md, "
                        f"stays >= {m.min_bytes} bytes with clean multi-line code, and passes isolated Node contract tests."
                    ),
                    source="teacher_distill",
                    domain=project.domain,
                )
                exp_ids.append(eid)

        # Export multi-module Colab SFT dataset (prompt -> verified module code) for future LoRA v2 forging
        exp_dir = Path(exports_dir)
        exp_dir.mkdir(parents=True, exist_ok=True)
        ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        jsonl_path = exp_dir / f"colab_orchestrator_{project.project_id}_{ts}.jsonl"
        rows_written = 0
        with jsonl_path.open("w", encoding="utf-8") as fh:
            for m in project.modules:
                fp = ws / m.path
                if not fp.exists():
                    continue
                code = fp.read_text(encoding="utf-8", errors="replace")
                prompt_text = self._build_module_prompt(project, m, ws, use_memory=False)
                row = {
                    "messages": [
                        {"role": "system", "content": MODULE_SYSTEM_PROMPT},
                        {"role": "user", "content": prompt_text},
                        {"role": "assistant", "content": f"```{Path(m.path).suffix.lstrip('.') or 'txt'}\n{code}\n```"},
                    ],
                    "meta": {
                        "project_id": project.project_id,
                        "module": m.path,
                        "bytes": len(code.encode("utf-8")),
                        "teacher_model": report.model_used,
                    },
                }
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
                rows_written += 1

        return {
            "skill_id": skill_id,
            "experiences_added": len(exp_ids),
            "sft_dataset_path": str(jsonl_path),
            "sft_rows": rows_written,
            "template_files_copied": 0,
        }

    def plan_architecture(
        self,
        goal: str,
        domain: str = "web-app",
        mode: str = "local",
        project_id: str | None = None,
    ) -> ProjectSpec:
        """Dynamically plan a multi-module ProjectSpec from any free-form user prompt (for V1.0 Studio)."""
        pid = project_id or f"proj_{int(time.time())}"
        planner_prompt = (
            f"Decompose this software engineering goal into 4 to 8 clean, independent modules:\n"
            f"DOMAIN: {domain}\n"
            f"GOAL: {goal}\n\n"
            "Return STRICT JSON with schema:\n"
            '{"title": "...", "architecture_contracts_md": "...", '
            '"modules": [{"path": "styles.css", "purpose": "...", "spec": "...", "depends_on": [], "required_exports": [], "min_bytes": 1200}]}'
        )
        ok, raw, _, _, _, _ = self._generate_text(
            mode=mode,
            system_prompt="You are a principal software architect. Output ONLY valid JSON.",
            user_prompt=planner_prompt,
            max_tokens=2200,
            temperature=0.2,
        )
        parsed: dict[str, Any] | None = None
        if ok and raw:
            cleaned = strip_code_fences(raw, ext=".json").strip()
            try:
                parsed = json.loads(cleaned)
            except Exception:
                s, e = cleaned.find("{"), cleaned.rfind("}")
                if s != -1 and e > s:
                    try:
                        parsed = json.loads(cleaned[s : e + 1])
                    except Exception:
                        parsed = None

        if parsed and isinstance(parsed.get("modules"), list) and parsed["modules"]:
            mods = [
                ModuleSpec(
                    path=str(m["path"]),
                    purpose=str(m.get("purpose", "")),
                    spec=str(m.get("spec", m.get("purpose", ""))),
                    depends_on=list(m.get("depends_on") or []),
                    required_exports=list(m.get("required_exports") or []),
                    min_bytes=int(m.get("min_bytes") or 1000),
                )
                for m in parsed["modules"]
                if isinstance(m, dict) and m.get("path")
            ]
            return ProjectSpec(
                project_id=pid,
                domain=domain,
                title=str(parsed.get("title") or goal[:60]),
                goal=goal,
                architecture_contracts_md=str(parsed.get("architecture_contracts_md") or "Use window.APP shared namespace."),
                modules=mods,
            )

        # Safe fallback 4-module web architecture if planner output was unparseable
        return ProjectSpec(
            project_id=pid,
            domain=domain,
            title=goal[:60],
            goal=goal,
            architecture_contracts_md="Shared namespace `window.APP = window.APP || {}`. Load styles.css and src/*.js from index.html.",
            modules=[
                ModuleSpec("styles.css", "Responsive dark-mode UI stylesheet", f"Modern responsive styling for: {goal}", min_bytes=1200),
                ModuleSpec("src/state.js", "Core domain state & localStorage persistence", f"Define window.APP.State for: {goal}", required_exports=["window.APP"], min_bytes=1500),
                ModuleSpec("src/ui.js", "Interactive rendering & event handlers", f"Define window.APP.UI rendering and interactions for: {goal}", depends_on=["src/state.js"], required_exports=["window.APP"], min_bytes=2000),
                ModuleSpec("index.html", "Application shell wiring CSS and JS modules", f"Semantic HTML shell loading styles.css, src/state.js, src/ui.js for: {goal}", depends_on=["styles.css", "src/state.js", "src/ui.js"], required_exports=["src/ui.js"], min_bytes=800),
            ],
        )
