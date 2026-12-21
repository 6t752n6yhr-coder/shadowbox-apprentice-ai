"""Strict 10-check Playwright Functional & WebGL Visual Oracle for 3D Voxel Arena FPS games.

Kept strictly separate from bench/oracle_grader.py so bench/LOCK_SHA256.json remains 100% intact.
"""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image
from playwright.sync_api import sync_playwright

from core.browser_env import _LocalStaticServer


@dataclass
class Fps3dOracleReport:
    task_id: str
    passed: bool
    score: float
    checks: dict[str, Any] = field(default_factory=dict)
    clip_path: str | None = None
    proof_screenshot: str | None = None


def _img_stats(png_path: Path) -> tuple[float, int]:
    arr = np.asarray(Image.open(png_path).convert("RGB").resize((320, 180)), dtype=np.float32)
    std = float(arr.std())
    # Quantize to 16-level buckets to count distinct color clusters (catches flat monochrome renders)
    buckets = (arr // 16).astype(np.int32)
    uniq = len(np.unique(buckets.reshape(-1, 3), axis=0))
    return round(std, 2), int(uniq)


def _img_diff(p1: Path, p2: Path) -> float:
    a = np.asarray(Image.open(p1).convert("RGB").resize((320, 180)), dtype=np.float32)
    b = np.asarray(Image.open(p2).convert("RGB").resize((320, 180)), dtype=np.float32)
    return round(float(np.abs(a - b).mean() / 255.0), 4)


def _check_static(ws: Path) -> dict[str, Any]:
    index = ws / "index.html"
    if not index.exists():
        return {"ok": False, "error": "Missing index.html"}
    html = index.read_text(encoding="utf-8", errors="replace")
    external_cdn = "https://" in html and ("<script src=" in html or "<link " in html)
    js_files = [p for p in sorted(ws.rglob("*.js")) if not any(part.startswith(".") for part in p.relative_to(ws).parts)]
    errors: list[str] = []
    for jf in js_files:
        res = subprocess.run(["node", "--check", str(jf)], capture_output=True, text=True, timeout=10, check=False)
        if res.returncode != 0:
            errors.append(f"{jf.name}: {res.stderr.strip()[:200]}")
    ok = (not external_cdn) and (not errors) and (len(js_files) >= 1 or "<script>" in html.lower())
    return {"ok": ok, "js_files": [j.name for j in js_files], "external_cdn": external_cdn, "errors": errors}


def grade_3d_fps(
    workspace_dir: str | Path,
    task_id: str,
    clip_dir: str | Path | None = None,
    proof_screenshot_path: str | Path | None = None,
    executable_path: str = "/usr/bin/google-chrome",
) -> Fps3dOracleReport:
    ws = Path(workspace_dir).resolve()
    checks: dict[str, Any] = {}
    checks["static_syntax"] = _check_static(ws)
    if not (ws / "index.html").exists():
        return Fps3dOracleReport(task_id=task_id, passed=False, score=0.0, checks=checks)

    clip_out = Path(clip_dir).resolve() if clip_dir else None
    if clip_out:
        clip_out.mkdir(parents=True, exist_ok=True)
    raw_vid = ws / ".oracle_3d_video"
    shutil.rmtree(raw_vid, ignore_errors=True)
    raw_vid.mkdir(parents=True, exist_ok=True)

    proof = Path(proof_screenshot_path).resolve() if proof_screenshot_path else (ws / ".oracle_3d_proof.png")
    proof.parent.mkdir(parents=True, exist_ok=True)
    shot_menu = ws / ".s3d_menu.png"
    shot_start = ws / ".s3d_start.png"
    shot_move = ws / ".s3d_move.png"
    shot_fire = ws / ".s3d_fire.png"
    shot_idle1 = ws / ".s3d_idle1.png"
    shot_idle2 = ws / ".s3d_idle2.png"

    server = _LocalStaticServer(ws)
    console_errors: list[str] = []
    page_errors: list[str] = []
    final_clip: Path | None = None

    try:
        with sync_playwright() as pw:
            launch_kwargs: dict[str, Any] = {
                "headless": True,
                "args": [
                    "--no-sandbox",
                    "--disable-dev-shm-usage",
                    "--use-gl=angle",
                    "--use-angle=swiftshader",
                    "--enable-unsafe-swiftshader",
                    "--enable-webgl",
                    "--autoplay-policy=no-user-gesture-required",
                ],
            }
            if Path(executable_path).exists():
                launch_kwargs["executable_path"] = executable_path
            browser = pw.chromium.launch(**launch_kwargs)
            ctx_kwargs: dict[str, Any] = {"viewport": {"width": 1280, "height": 720}}
            if clip_out:
                ctx_kwargs["record_video_dir"] = str(raw_vid)
                ctx_kwargs["record_video_size"] = {"width": 1280, "height": 720}
            context = browser.new_context(**ctx_kwargs)
            page = context.new_page()
            page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: page_errors.append((getattr(e, "stack", None) or str(e))[:420]))

            # Instrument getContext before load so we can verify real WebGL usage objectively
            page.add_init_script(
                """(() => {
                    window.__WEBGL_CONTEXTS__ = 0;
                    const orig = HTMLCanvasElement.prototype.getContext;
                    HTMLCanvasElement.prototype.getContext = function(type, ...rest) {
                        const ctx = orig.call(this, type, ...rest);
                        if (ctx && typeof type === 'string' && type.toLowerCase().includes('webgl')) {
                            window.__WEBGL_CONTEXTS__ += 1;
                        }
                        return ctx;
                    };
                })();"""
            )

            page.goto(f"{server.base_url}/index.html", wait_until="load", timeout=15000)
            page.wait_for_timeout(450)
            page.screenshot(path=str(shot_menu))

            # Start match via #start-btn or Play button
            start_clicked = False
            for sel in ("#start-btn", "button:has-text('START')", "button:has-text('PLAY')"):
                loc = page.locator(sel)
                if loc.count() > 0 and loc.first.is_visible():
                    try:
                        loc.first.click(timeout=3000)
                        start_clicked = True
                        break
                    except Exception:
                        pass
            page.wait_for_timeout(600)
            page.screenshot(path=str(shot_start))
            shutil.copy2(shot_start, proof)

            # Check 2: Active WebGL canvas with rich 3D pixel variance
            gl_info = page.evaluate(
                """() => {
                    const canvases = Array.from(document.querySelectorAll('canvas')).map(c => {
                        const r = c.getBoundingClientRect();
                        return { id: c.id || '', w: c.width, h: c.height, bw: Math.round(r.width), bh: Math.round(r.height) };
                    });
                    return { webgl_contexts: window.__WEBGL_CONTEXTS__ || 0, canvases };
                }"""
            )
            std_start, uniq_start = _img_stats(shot_start)
            big_canvas = any(c["w"] >= 320 and c["h"] >= 200 and c["bw"] >= 300 for c in gl_info["canvases"])
            checks["webgl_canvas_active"] = {
                "ok": gl_info["webgl_contexts"] >= 1 and big_canvas and std_start > 12.0 and uniq_start >= 12,
                "webgl_contexts": gl_info["webgl_contexts"],
                "pixel_std": std_start,
                "distinct_color_buckets": uniq_start,
                "canvases": gl_info["canvases"],
            }

            # Check 3: Start menu dismissed & real 3D scene rendered
            menu_diff = _img_diff(shot_menu, shot_start)
            checks["start_and_3d_scene"] = {
                "ok": start_clicked and (menu_diff > 0.04 or std_start > 15.0),
                "start_clicked": start_clicked,
                "menu_to_game_diff": menu_diff,
            }

            # Check 4: First-person movement & camera look (W + ArrowRight)
            page.keyboard.down("KeyW")
            page.keyboard.down("ArrowRight")
            page.wait_for_timeout(650)
            page.keyboard.up("ArrowRight")
            page.keyboard.up("KeyW")
            page.wait_for_timeout(120)
            page.screenshot(path=str(shot_move))
            move_diff = _img_diff(shot_start, shot_move)
            checks["camera_movement_3d"] = {"ok": move_diff > 0.025, "move_diff": move_diff}

            # Check 5: Weapon fire (F + click) & weapon slot swap (2 -> 3 -> 1)
            state_before_fire = page.evaluate(
                "() => (window.__SHADOWBOX_FPS__ && window.__SHADOWBOX_FPS__.getState) ? window.__SHADOWBOX_FPS__.getState() : null"
            )
            page.keyboard.press("KeyF")
            page.mouse.click(640, 360)
            page.wait_for_timeout(180)
            page.keyboard.press("Digit2")
            page.wait_for_timeout(180)
            page.keyboard.press("KeyF")
            page.wait_for_timeout(180)
            page.screenshot(path=str(shot_fire))
            shutil.copy2(shot_fire, proof)
            state_after_fire = page.evaluate(
                "() => (window.__SHADOWBOX_FPS__ && window.__SHADOWBOX_FPS__.getState) ? window.__SHADOWBOX_FPS__.getState() : null"
            )
            fire_diff = _img_diff(shot_move, shot_fire)
            shots_changed = bool(
                state_before_fire
                and state_after_fire
                and (
                    state_after_fire.get("shotsFired", 0) > state_before_fire.get("shotsFired", 0)
                    or state_after_fire.get("ammo") != state_before_fire.get("ammo")
                    or state_after_fire.get("weaponIndex") != state_before_fire.get("weaponIndex")
                )
            )
            checks["weapon_fire_and_swap"] = {
                "ok": shots_changed or fire_diff > 0.015,
                "fire_diff": fire_diff,
                "shots_changed": shots_changed,
                "state_after": state_after_fire,
            }

            # Check 6: Live enemy bot animation while player is idle + HUD presence
            page.screenshot(path=str(shot_idle1))
            page.wait_for_timeout(650)
            page.screenshot(path=str(shot_idle2))
            idle_diff = _img_diff(shot_idle1, shot_idle2)
            hud_present = page.evaluate(
                """() => {
                    const hud = document.getElementById('hud');
                    const txt = (document.body.innerText || '').toUpperCase();
                    const hasHudCanvas = Boolean(hud && hud.width >= 300 && hud.height >= 200);
                    const hasDomHud = /(HP|HEALTH|AMMO|SCORE|KILLS)/.test(txt);
                    const st = (window.__SHADOWBOX_FPS__ && window.__SHADOWBOX_FPS__.getState) ? window.__SHADOWBOX_FPS__.getState() : null;
                    return { hasHudCanvas, hasDomHud, bots: st ? (st.botsAlive || 0) : 0 };
                }"""
            )
            checks["bot_animation_and_hud"] = {
                "ok": (idle_diff > 0.002 or hud_present["bots"] >= 1) and (hud_present["hasHudCanvas"] or hud_present["hasDomHud"]),
                "idle_anim_diff": idle_diff,
                **hud_present,
            }

            # Check 7: Pause & Restart hygiene
            pause_ok = False
            restart_ok = False
            try:
                page.keyboard.press("Escape")
                page.wait_for_timeout(250)
                st_p = page.evaluate(
                    "() => (window.__SHADOWBOX_FPS__ && window.__SHADOWBOX_FPS__.getState) ? window.__SHADOWBOX_FPS__.getState() : null"
                )
                pause_vis = page.evaluate(
                    "() => { const el = document.querySelector('#pause-overlay, #pause'); return Boolean(el && getComputedStyle(el).display !== 'none' && !el.classList.contains('hidden')); }"
                )
                pause_ok = bool((st_p and st_p.get("mode") == "paused") or pause_vis)
                # Trigger restart via game hook or button
                restarted = page.evaluate(
                    """() => {
                        if (window.__SHADOWBOX_FPS__ && window.__SHADOWBOX_FPS__.restart) {
                            window.__SHADOWBOX_FPS__.restart();
                            return true;
                        }
                        const btn = document.querySelector('#restart-btn, #pRestart, #ovAgain');
                        if (btn) { btn.click(); return true; }
                        return false;
                    }"""
                )
                page.wait_for_timeout(250)
                st_r = page.evaluate(
                    "() => (window.__SHADOWBOX_FPS__ && window.__SHADOWBOX_FPS__.getState) ? window.__SHADOWBOX_FPS__.getState() : null"
                )
                restart_ok = bool(restarted and (st_r is None or st_r.get("mode") == "playing"))
            except Exception:
                pass
            checks["pause_and_restart"] = {"ok": pause_ok and restart_ok, "pause_ok": pause_ok, "restart_ok": restart_ok}

            # Check 8: localStorage persistence
            ls_keys = page.evaluate("() => Object.keys(localStorage)")
            src_all = "\n".join(p.read_text(encoding="utf-8", errors="ignore") for p in ws.rglob("*.js"))
            checks["local_storage_profile"] = {
                "ok": len(ls_keys) >= 1 and "localStorage" in src_all,
                "keys": ls_keys,
            }

            # Check 9: Responsive layout (desktop + mobile 390x844)
            desk_ov = int(page.evaluate("() => Math.max(0, document.documentElement.scrollWidth - window.innerWidth)"))
            page.set_viewport_size({"width": 390, "height": 844})
            page.wait_for_timeout(200)
            mob_ov = int(page.evaluate("() => Math.max(0, document.documentElement.scrollWidth - window.innerWidth)"))
            checks["responsive_layout"] = {"ok": desk_ov <= 4 and mob_ov <= 4, "desktop_overflow": desk_ov, "mobile_overflow": mob_ov}

            # Check 10: Zero console/page runtime errors
            checks["zero_runtime_errors"] = {
                "ok": len(console_errors) == 0 and len(page_errors) == 0,
                "console_errors": console_errors[:10],
                "page_errors": page_errors[:10],
            }

            video = page.video
            context.close()
            browser.close()
            if video is not None and clip_out is not None:
                vpath = Path(video.path())
                if vpath.exists():
                    final_clip = clip_out / f"{task_id}.webm"
                    shutil.copy2(vpath, final_clip)
    finally:
        server.stop()
        shutil.rmtree(raw_vid, ignore_errors=True)
        for tmp in (shot_menu, shot_start, shot_move, shot_fire, shot_idle1, shot_idle2):
            tmp.unlink(missing_ok=True)

    ordered = [
        "static_syntax",
        "webgl_canvas_active",
        "start_and_3d_scene",
        "camera_movement_3d",
        "weapon_fire_and_swap",
        "bot_animation_and_hud",
        "pause_and_restart",
        "local_storage_profile",
        "responsive_layout",
        "zero_runtime_errors",
    ]
    score = round(sum(0.10 for k in ordered if (checks.get(k) or {}).get("ok")), 3)
    passed = (
        score >= 0.90
        and checks["static_syntax"]["ok"]
        and checks["webgl_canvas_active"]["ok"]
        and checks["camera_movement_3d"]["ok"]
        and checks["zero_runtime_errors"]["ok"]
    )
    return Fps3dOracleReport(
        task_id=task_id,
        passed=passed,
        score=score,
        checks=checks,
        clip_path=str(final_clip) if final_clip else None,
        proof_screenshot=str(proof) if proof.exists() else None,
    )
