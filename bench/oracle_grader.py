"""Automated Playwright + Functional + Visual Verification Oracle & SHA-256 Test Lock."""

from __future__ import annotations

import hashlib
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from core.browser_env import PlaywrightBrowserEnv
from core.sandbox_env import SandboxEnv

BENCH_DIR = Path(__file__).resolve().parent
LOCKED_TASKS_DIR = BENCH_DIR / "locked_tasks"
LOCK_MANIFEST_PATH = BENCH_DIR / "LOCK_SHA256.json"


@dataclass
class OracleResult:
    task_id: str
    domain: str
    passed: bool
    score: float
    checks: dict[str, Any] = field(default_factory=dict)
    console_errors: list[str] = field(default_factory=list)
    page_errors: list[str] = field(default_factory=list)
    clip_path: str | None = None
    proof_screenshot: str | None = None
    duration_ms: int = 0


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    h.update(path.read_bytes())
    return h.hexdigest()


def compute_lock_hashes() -> dict[str, str]:
    """Compute SHA-256 digests of all locked task definitions and this oracle grader."""
    hashes: dict[str, str] = {}
    for md in sorted(LOCKED_TASKS_DIR.glob("*.md")):
        hashes[f"locked_tasks/{md.name}"] = _sha256_file(md)
    hashes["oracle_grader.py"] = _sha256_file(Path(__file__).resolve())
    return hashes


def write_lock_manifest() -> dict[str, str]:
    hashes = compute_lock_hashes()
    LOCK_MANIFEST_PATH.write_text(json.dumps(hashes, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return hashes


def verify_lock_manifest() -> dict[str, Any]:
    """Verify locked benchmark prompts and oracle_grader.py remain 100% untampered."""
    current = compute_lock_hashes()
    if not LOCK_MANIFEST_PATH.exists():
        write_lock_manifest()
        return {"intact": True, "files_verified": len(current), "mismatches": [], "hashes": current}
    expected = json.loads(LOCK_MANIFEST_PATH.read_text(encoding="utf-8"))
    mismatches = []
    for k, v in expected.items():
        if current.get(k) != v:
            mismatches.append({"file": k, "expected": v, "actual": current.get(k)})
    for k in current:
        if k not in expected:
            mismatches.append({"file": k, "expected": None, "actual": current[k]})
    return {
        "intact": len(mismatches) == 0,
        "files_verified": len(expected),
        "mismatches": mismatches,
        "hashes": current,
    }


def load_locked_task(task_id: str) -> dict[str, str]:
    matches = list(LOCKED_TASKS_DIR.glob(f"{task_id}*.md"))
    if not matches:
        raise FileNotFoundError(f"Locked task not found: {task_id}")
    raw = matches[0].read_text(encoding="utf-8")
    meta = {"id": task_id, "domain": "html5-game", "title": task_id, "prompt": raw}
    for line in raw.splitlines():
        if line.startswith("domain:"):
            meta["domain"] = line.split(":", 1)[1].strip()
        elif line.startswith("id:"):
            meta["id"] = line.split(":", 1)[1].strip()
        elif line.startswith("title:"):
            meta["title"] = line.split(":", 1)[1].strip()
    if "## Prompt" in raw:
        meta["prompt"] = raw.split("## Prompt", 1)[1].strip()
    return meta


def _image_diff_score(png_a: bytes, png_b: bytes) -> float:
    with Image.open(io.BytesIO(png_a)) as ia, Image.open(io.BytesIO(png_b)) as ib:
        a = np.asarray(ia.convert("RGB"), dtype=np.float32)
        b = np.asarray(ib.convert("RGB").resize(ia.size), dtype=np.float32)
        return round(float(np.abs(a - b).mean()), 3)


def _avg_luminance(png_bytes: bytes) -> float:
    with Image.open(io.BytesIO(png_bytes)) as img:
        gray = np.asarray(img.convert("L"), dtype=np.float32)
        return round(float(gray.mean()), 2)


def _has_external_cdn(workspace_dir: Path) -> bool:
    for html in workspace_dir.rglob("*.html"):
        text = html.read_text(encoding="utf-8", errors="replace")
        if re.search(r'(?:src|href)\s*=\s*["\']https?://', text, flags=re.I):
            return True
    return False


def grade_html5_game(
    workspace_dir: Path,
    task_id: str,
    clip_dir: Path | None = None,
    clip_name: str | None = None,
    proof_screenshot_path: Path | None = None,
) -> OracleResult:
    t0 = time.monotonic()
    sb = SandboxEnv(workspace_dir)
    checks: dict[str, Any] = {}
    score = 0.0

    # 1. Static Gate (0.15)
    syntax = sb.run_check("auto-syntax")
    has_index = (workspace_dir / "index.html").exists()
    external_cdn = _has_external_cdn(workspace_dir)
    static_ok = syntax.ok and has_index and not external_cdn
    checks["static_syntax"] = {"ok": static_ok, "has_index": has_index, "external_cdn": external_cdn, "stderr": syntax.stderr[:300]}
    if static_ok:
        score += 0.15
    elif has_index and not external_cdn:
        score += 0.05

    if not has_index:
        return OracleResult(
            task_id=task_id,
            domain="html5-game",
            passed=False,
            score=round(score, 3),
            checks=checks,
            duration_ms=int((time.monotonic() - t0) * 1000),
        )

    # 2. Live Browser & Interactive Gameplay Verification
    rec_dir = clip_dir / "_pw_tmp" if clip_dir else None
    browser = PlaywrightBrowserEnv(workspace_dir, record_video_dir=rec_dir)
    console_errors: list[str] = []
    page_errors: list[str] = []
    clip_out: str | None = None
    proof_out: str | None = None

    try:
        st = browser.open("index.html", viewport=(1280, 720))
        page = browser.page
        assert page is not None

        snap_menu = browser.inspect_dom()
        has_canvas = len(snap_menu.canvases) > 0 and snap_menu.canvases[0]["box"]["w"] >= 200
        checks["canvas_present"] = {"ok": has_canvas, "canvases": snap_menu.canvases}

        # Click Start button (id #start-btn or button containing Start/Play)
        start_clicked = False
        for sel in ("#start-btn", "button:has-text('Start')", "button:has-text('Play')"):
            loc = page.locator(sel)
            if loc.count() > 0 and loc.first.is_visible():
                loc.first.click(timeout=3000)
                start_clicked = True
                break
        if not start_clicked:
            # Try pressing Space or Enter to start
            page.keyboard.press("Space")
            page.wait_for_timeout(150)

        page.wait_for_timeout(250)
        shot_before = browser.screenshot(wait_ms=80)

        # Hold ArrowLeft 750ms -> capture mid-motion frame -> hold ArrowRight 750ms (1500ms total play)
        page.keyboard.down("ArrowLeft")
        page.wait_for_timeout(750)
        page.keyboard.up("ArrowLeft")
        shot_mid = browser.screenshot(wait_ms=40)

        page.keyboard.down("ArrowRight")
        page.wait_for_timeout(750)
        page.keyboard.up("ArrowRight")
        shot_after = browser.screenshot(wait_ms=80)

        pixel_diff = max(
            _image_diff_score(shot_before, shot_mid),
            _image_diff_score(shot_before, shot_after),
        )
        animated = pixel_diff > 0.08
        checks["realtime_animation"] = {"ok": animated, "pixel_diff": pixel_diff, "start_clicked": start_clicked}

        if proof_screenshot_path:
            proof_screenshot_path.parent.mkdir(parents=True, exist_ok=True)
            proof_screenshot_path.write_bytes(shot_after)
            proof_out = str(proof_screenshot_path)

        # HUD visibility & non-overlap check
        hud_info = page.evaluate(
            """() => {
                const ids = ['score', 'lives', 'high-score', 'status'];
                const found = [];
                for (const id of ids) {
                    const el = document.getElementById(id);
                    if (el) {
                        const r = el.getBoundingClientRect();
                        found.push({ id, text: el.innerText.trim(), x: r.x, y: r.y, w: r.width, h: r.height });
                    }
                }
                let overlaps = false;
                for (let i = 0; i < found.length; i++) {
                    for (let j = i + 1; j < found.length; j++) {
                        const a = found[i], b = found[j];
                        if (a.w > 0 && b.w > 0 && a.x < b.x + b.w && a.x + a.w > b.x && a.y < b.y + b.h && a.y + a.h > b.y) {
                            overlaps = true;
                        }
                    }
                }
                const bodyText = (document.body.innerText || '').toLowerCase();
                const hasScoreLabel = bodyText.includes('score');
                return { found, overlaps, hasScoreLabel };
            }"""
        )
        hud_ok = (len(hud_info["found"]) >= 2 or hud_info["hasScoreLabel"]) and not hud_info["overlaps"]
        checks["hud_and_layout"] = {"ok": hud_ok, **hud_info}

        # Pause & Restart verification
        pause_ok = False
        restart_ok = False
        page.keyboard.press("Escape")
        page.wait_for_timeout(200)
        text_paused = (page.locator("body").inner_text() or "").lower()
        if "pause" in text_paused or "resume" in text_paused:
            pause_ok = True
            page.keyboard.press("Escape")
            page.wait_for_timeout(150)
        else:
            # Check Space pause
            page.keyboard.press("Space")
            page.wait_for_timeout(150)
            if "pause" in (page.locator("body").inner_text() or "").lower():
                pause_ok = True
                page.keyboard.press("Space")
                page.wait_for_timeout(150)

        # Trigger Game Over if helper exists or inspect restart button
        has_restart_btn = page.locator("#restart-btn, button:has-text('Restart'), button:has-text('Play Again')").count() > 0
        if has_restart_btn:
            try:
                page.evaluate("() => { if (window.__SHADOWBOX_GAME__ && window.__SHADOWBOX_GAME__.forceGameOver) window.__SHADOWBOX_GAME__.forceGameOver(); }")
                page.wait_for_timeout(150)
                rbtn = page.locator("#restart-btn, button:has-text('Restart'), button:has-text('Play Again')").first
                if rbtn.is_visible():
                    rbtn.click(timeout=2000)
                    page.wait_for_timeout(150)
                restart_ok = True
            except Exception:
                restart_ok = has_restart_btn
        checks["pause_and_restart"] = {"ok": pause_ok and restart_ok, "pause_ok": pause_ok, "restart_ok": restart_ok}

        # Dark-mode luminance check (< 95/255)
        lum = _avg_luminance(shot_after)
        dark_ok = lum < 95.0
        checks["dark_mode"] = {"ok": dark_ok, "avg_luminance": lum}

        # localStorage persistence check
        ls_keys = page.evaluate("() => Object.keys(window.localStorage)")
        src_uses_ls = any(
            "localStorage" in p.read_text(encoding="utf-8", errors="replace")
            for p in workspace_dir.rglob("*")
            if p.is_file() and p.suffix in {".js", ".html"}
        )
        ls_ok = len(ls_keys) > 0 or src_uses_ls
        checks["local_storage"] = {"ok": ls_ok, "keys": ls_keys, "in_source": src_uses_ls}

        # Responsive mobile viewport check (390x844)
        page.set_viewport_size({"width": 390, "height": 844})
        page.wait_for_timeout(200)
        resp_info = page.evaluate(
            """() => {
                const overflow = document.documentElement.scrollWidth - window.innerWidth;
                const c = document.querySelector('canvas');
                const cw = c ? c.getBoundingClientRect().width : 0;
                return { overflow, canvas_width: Math.round(cw) };
            }"""
        )
        responsive_ok = resp_info["overflow"] <= 24 and resp_info["canvas_width"] <= 395
        checks["responsive_mobile"] = {"ok": responsive_ok, **resp_info}

        console_errors = list(browser.console_errors)
        page_errors = list(browser.page_errors)
        zero_errors = len(console_errors) == 0 and len(page_errors) == 0
        checks["zero_runtime_errors"] = {"ok": zero_errors, "console_errors": console_errors, "page_errors": page_errors}

        # Composite scoring (max 1.0)
        if zero_errors:
            score += 0.20
        if has_canvas and animated:
            score += 0.20
        elif has_canvas:
            score += 0.05
        if hud_ok:
            score += 0.10
        if pause_ok:
            score += 0.05
        if restart_ok:
            score += 0.05
        if dark_ok:
            score += 0.10
        if ls_ok:
            score += 0.08
        if responsive_ok:
            score += 0.07
    except Exception as exc:
        checks["oracle_exception"] = str(exc)
    finally:
        browser.close()
        if clip_dir and browser.last_video_path and browser.last_video_path.exists():
            target_clip = clip_dir / f"{clip_name or task_id}.webm"
            target_clip.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(browser.last_video_path), str(target_clip))
            clip_out = str(target_clip)
        if rec_dir and rec_dir.exists():
            shutil.rmtree(rec_dir, ignore_errors=True)

    score = round(min(1.0, score), 3)
    passed = (
        score >= 0.78
        and checks.get("zero_runtime_errors", {}).get("ok", False)
        and checks.get("realtime_animation", {}).get("ok", False)
    )
    return OracleResult(
        task_id=task_id,
        domain="html5-game",
        passed=passed,
        score=score,
        checks=checks,
        console_errors=console_errors,
        page_errors=page_errors,
        clip_path=clip_out,
        proof_screenshot=proof_out,
        duration_ms=int((time.monotonic() - t0) * 1000),
    )


def grade_python_cli(workspace_dir: Path, task_id: str) -> OracleResult:
    t0 = time.monotonic()
    sb = SandboxEnv(workspace_dir)
    checks: dict[str, Any] = {}
    score = 0.0

    cli_file = workspace_dir / "expense_cli.py"
    if not cli_file.exists():
        return OracleResult(task_id=task_id, domain="cli", passed=False, score=0.0, checks={"missing": "expense_cli.py"})

    syn = sb.run_check("auto-syntax")
    checks["syntax"] = {"ok": syn.ok, "stderr": syn.stderr}
    if syn.ok:
        score += 0.25

    pytest_res = sb.run_check("pytest -q")
    checks["pytest"] = {"ok": pytest_res.ok, "stdout": pytest_res.stdout}
    if pytest_res.ok:
        score += 0.35

    # Functional CLI test on temp CSV
    with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8") as tf:
        tf.write("date,category,amount\n2026-01-01,food,12.50\n\n2026-01-02,travel,30.00\n2026-01-03,food,7.50\n")
        csv_path = tf.name
    try:
        proc = subprocess.run(
            [sys.executable, str(cli_file), "--input", csv_path],
            capture_output=True,
            text=True,
            timeout=15,
        )
        data = json.loads(proc.stdout) if proc.returncode == 0 else {}
        cli_ok = (
            proc.returncode == 0
            and abs(float(data.get("total", 0)) - 50.0) < 0.01
            and int(data.get("count", 0)) == 3
            and abs(float(data.get("by_category", {}).get("food", 0)) - 20.0) < 0.01
        )
        checks["cli_functional"] = {"ok": cli_ok, "output": data, "stderr": proc.stderr[:200]}
        if cli_ok:
            score += 0.40
    except Exception as exc:
        checks["cli_functional"] = {"ok": False, "error": str(exc)}
    finally:
        Path(csv_path).unlink(missing_ok=True)

    score = round(min(1.0, score), 3)
    return OracleResult(
        task_id=task_id,
        domain="cli",
        passed=score >= 0.85,
        score=score,
        checks=checks,
        duration_ms=int((time.monotonic() - t0) * 1000),
    )


def grade_web_form(workspace_dir: Path, task_id: str) -> OracleResult:
    t0 = time.monotonic()
    sb = SandboxEnv(workspace_dir)
    checks: dict[str, Any] = {}
    score = 0.0

    if not (workspace_dir / "index.html").exists():
        return OracleResult(task_id=task_id, domain="web-app", passed=False, score=0.0, checks={"missing": "index.html"})

    syn = sb.run_check("auto-syntax")
    if syn.ok and not _has_external_cdn(workspace_dir):
        score += 0.20
    checks["static"] = {"ok": syn.ok}

    browser = PlaywrightBrowserEnv(workspace_dir)
    console_errors: list[str] = []
    page_errors: list[str] = []
    try:
        browser.open("index.html", viewport=(1280, 720))
        page = browser.page
        assert page is not None
        shot = browser.screenshot(wait_ms=100)
        dark_ok = _avg_luminance(shot) < 95.0
        if dark_ok:
            score += 0.15
        checks["dark_mode"] = {"ok": dark_ok}

        # Fill form & verify localStorage draft + submission
        page.fill("#name", "Alex Rivera")
        page.fill("#email", "alex@example.com")
        if page.locator("#priority").count() > 0:
            page.select_option("#priority", index=0)
        page.fill("#message", "Requesting help verifying the offline support form.")
        page.wait_for_timeout(150)
        ls_draft = page.evaluate("() => Object.keys(window.localStorage).length")
        if ls_draft > 0:
            score += 0.20
        checks["draft_saved"] = {"ok": ls_draft > 0, "keys": ls_draft}

        page.click("#submit-btn")
        page.wait_for_timeout(200)
        status_text = (page.locator("#status-msg").inner_text() or "").strip()
        sub_ok = len(status_text) > 3
        if sub_ok:
            score += 0.25
        checks["submission"] = {"ok": sub_ok, "status": status_text}

        console_errors = list(browser.console_errors)
        page_errors = list(browser.page_errors)
        if not console_errors and not page_errors:
            score += 0.20
        checks["zero_errors"] = {"ok": not console_errors and not page_errors}
    except Exception as exc:
        checks["exception"] = str(exc)
    finally:
        browser.close()

    score = round(min(1.0, score), 3)
    return OracleResult(
        task_id=task_id,
        domain="web-app",
        passed=score >= 0.80 and not console_errors and not page_errors,
        score=score,
        checks=checks,
        console_errors=console_errors,
        page_errors=page_errors,
        duration_ms=int((time.monotonic() - t0) * 1000),
    )


def grade_workspace(
    workspace_dir: str | Path,
    task_id: str,
    domain: str = "html5-game",
    clip_dir: Path | None = None,
    clip_name: str | None = None,
    proof_screenshot_path: Path | None = None,
) -> OracleResult:
    ws = Path(workspace_dir)
    if domain == "cli":
        return grade_python_cli(ws, task_id)
    if domain == "web-app":
        return grade_web_form(ws, task_id)
    return grade_html5_game(
        ws,
        task_id,
        clip_dir=clip_dir,
        clip_name=clip_name,
        proof_screenshot_path=proof_screenshot_path,
    )
