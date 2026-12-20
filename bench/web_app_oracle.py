"""Strict 10-check Playwright Functional & Visual Oracle for multi-view interactive web applications.

Kept strictly separate from bench/oracle_grader.py so bench/LOCK_SHA256.json remains 100% intact.
"""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from PIL import Image
from playwright.sync_api import sync_playwright

from core.browser_env import _LocalStaticServer


@dataclass
class WebAppOracleReport:
    task_id: str
    passed: bool
    score: float
    checks: dict[str, Any] = field(default_factory=dict)
    clip_path: str | None = None
    desktop_screenshot: str | None = None
    mobile_screenshot: str | None = None


def _avg_luminance(png_path: Path) -> float:
    img = Image.open(png_path).convert("RGB").resize((240, 135))
    px = list(img.getdata())
    return sum(0.299 * r + 0.587 * g + 0.114 * b for r, g, b in px) / max(len(px), 1)


def _check_static_syntax(workspace_dir: Path) -> dict[str, Any]:
    index = workspace_dir / "index.html"
    if not index.exists():
        return {"ok": False, "error": "Missing index.html"}
    html = index.read_text(encoding="utf-8", errors="replace")
    external_cdn = "https://" in html and ("<script src=" in html or "<link " in html)
    js_files = sorted(workspace_dir.rglob("*.js"))
    errors: list[str] = []
    for jf in js_files:
        if any(part.startswith(".") for part in jf.relative_to(workspace_dir).parts):
            continue
        res = subprocess.run(["node", "--check", str(jf)], capture_output=True, text=True, timeout=10, check=False)
        if res.returncode != 0:
            errors.append(f"{jf.name}: {res.stderr.strip()[:200]}")
    ok = (not external_cdn) and (not errors) and len(js_files) >= 1
    return {
        "ok": ok,
        "js_files": [j.name for j in js_files],
        "external_cdn": external_cdn,
        "errors": errors,
    }


def grade_web_app(
    workspace_dir: str | Path,
    task_id: str,
    probe_title: str = "Fix OAuth token refresh race",
    search_token: str = "OAuth",
    clip_dir: str | Path | None = None,
    desktop_screenshot_path: str | Path | None = None,
    mobile_screenshot_path: str | Path | None = None,
    executable_path: str = "/usr/bin/google-chrome",
) -> WebAppOracleReport:
    ws = Path(workspace_dir).resolve()
    checks: dict[str, Any] = {}
    static = _check_static_syntax(ws)
    checks["static_syntax"] = static

    if not (ws / "index.html").exists():
        return WebAppOracleReport(task_id=task_id, passed=False, score=0.0, checks=checks)

    clip_out_dir = Path(clip_dir).resolve() if clip_dir else None
    if clip_out_dir:
        clip_out_dir.mkdir(parents=True, exist_ok=True)
    raw_video_dir = ws / ".oracle_web_video"
    if raw_video_dir.exists():
        shutil.rmtree(raw_video_dir, ignore_errors=True)
    raw_video_dir.mkdir(parents=True, exist_ok=True)

    server = _LocalStaticServer(ws)
    console_errors: list[str] = []
    page_errors: list[str] = []
    final_clip: Path | None = None

    desk_shot = Path(desktop_screenshot_path).resolve() if desktop_screenshot_path else (ws / ".oracle_desktop.png")
    mob_shot = Path(mobile_screenshot_path).resolve() if mobile_screenshot_path else (ws / ".oracle_mobile.png")
    light_shot = ws / ".oracle_theme_after.png"
    desk_shot.parent.mkdir(parents=True, exist_ok=True)
    mob_shot.parent.mkdir(parents=True, exist_ok=True)

    try:
        with sync_playwright() as pw:
            launch_kwargs: dict[str, Any] = {"headless": True, "args": ["--no-sandbox", "--disable-dev-shm-usage"]}
            if Path(executable_path).exists():
                launch_kwargs["executable_path"] = executable_path
            browser = pw.chromium.launch(**launch_kwargs)
            ctx_kwargs: dict[str, Any] = {"viewport": {"width": 1280, "height": 720}}
            if clip_out_dir:
                ctx_kwargs["record_video_dir"] = str(raw_video_dir)
                ctx_kwargs["record_video_size"] = {"width": 1280, "height": 720}
            context = browser.new_context(**ctx_kwargs)
            page = context.new_page()
            page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: page_errors.append(str(e)))

            page.goto(f"{server.base_url}/index.html", wait_until="load", timeout=15000)
            page.wait_for_timeout(350)
            page.screenshot(path=str(desk_shot))
            dark_lum = round(_avg_luminance(desk_shot), 2)

            # Check 2: Multi-view navigation across 3 distinct views
            nav_info = page.evaluate(
                """() => {
                    const btns = Array.from(document.querySelectorAll('[data-view]'));
                    return btns.map(b => b.getAttribute('data-view'));
                }"""
            )
            unique_views = list(dict.fromkeys([v for v in nav_info if v]))
            switched_ok = False
            view_texts: list[str] = []
            if len(unique_views) >= 3:
                for vw in unique_views[:3]:
                    try:
                        page.locator(f'[data-view="{vw}"]').first.click(timeout=3000)
                        page.wait_for_timeout(180)
                        panel_vis = page.evaluate(
                            """(v) => {
                                const el = document.querySelector('#view-' + v) || document.querySelector('[data-panel="' + v + '"]');
                                if (!el) return { visible: false, text: '' };
                                const st = getComputedStyle(el);
                                const r = el.getBoundingClientRect();
                                return { visible: st.display !== 'none' && r.height > 10, text: (el.innerText || '').trim().slice(0, 120) };
                            }""",
                            vw,
                        )
                        if panel_vis["visible"]:
                            view_texts.append(panel_vis["text"])
                    except Exception:
                        pass
                # Return to first view (board/main)
                try:
                    page.locator(f'[data-view="{unique_views[0]}"]').first.click(timeout=3000)
                    page.wait_for_timeout(180)
                except Exception:
                    pass
                switched_ok = len(view_texts) >= 3 and len(set(view_texts)) >= 2
            checks["multi_view_nav"] = {
                "ok": switched_ok,
                "views_found": unique_views,
                "distinct_visible_panels": len(set(view_texts)),
            }

            # Check 3: CRUD Create via modal/form & visible render
            def _count_items() -> int:
                return int(
                    page.evaluate(
                        """() => document.querySelectorAll('[data-item-id], .item-card, .issue-card, tbody tr').length"""
                    )
                )

            initial_count = _count_items()
            crud_ok = False
            crud_err = ""
            try:
                new_btn = page.locator("#new-item-btn, [data-action='new-item']").first
                new_btn.click(timeout=3000)
                page.wait_for_timeout(180)
                title_in = page.locator("#item-title, input[name='title']").first
                title_in.fill(probe_title, timeout=3000)
                save_btn = page.locator("#save-item-btn, #item-modal button[type='submit']").first
                save_btn.click(timeout=3000)
                page.wait_for_timeout(250)
                after_count = _count_items()
                body_text = page.locator("body").inner_text()
                crud_ok = (probe_title in body_text) and (after_count >= initial_count + 1 or after_count >= 1)
                # Refresh desktop screenshot now that new item is visible
                page.screenshot(path=str(desk_shot))
            except Exception as exc:
                after_count = _count_items()
                crud_err = str(exc)[:180]
            checks["crud_create_and_render"] = {
                "ok": crud_ok,
                "initial_count": initial_count,
                "after_count": after_count,
                "error": crud_err,
            }

            # Check 4: Live search filtering
            search_ok = False
            search_detail: dict[str, Any] = {}
            try:
                search_in = page.locator("#search-input").first
                before_vis = _count_items()
                search_in.fill(search_token, timeout=3000)
                page.wait_for_timeout(220)
                filtered_vis = _count_items()
                filtered_text = page.locator("body").inner_text()
                search_in.fill("", timeout=3000)
                page.wait_for_timeout(220)
                restored_vis = _count_items()
                search_ok = (
                    probe_title in filtered_text
                    and filtered_vis >= 1
                    and (filtered_vis < before_vis if before_vis > 1 else True)
                    and restored_vis >= before_vis
                )
                search_detail = {"before": before_vis, "filtered": filtered_vis, "restored": restored_vis}
            except Exception as exc:
                search_detail = {"error": str(exc)[:180]}
            checks["search_and_filter"] = {"ok": search_ok, **search_detail}

            # Check 5: Status transition on an item
            status_ok = False
            status_detail: dict[str, Any] = {}
            try:
                adv_btn = page.locator("[data-action='advance']").first
                before_body = page.locator("body").inner_text()
                before_item = page.locator("[data-item-id], .item-card, .issue-card").first.inner_text()
                adv_btn.click(timeout=3000)
                page.wait_for_timeout(220)
                after_item = page.locator("[data-item-id], .item-card, .issue-card").first.inner_text()
                after_body = page.locator("body").inner_text()
                status_ok = (after_item != before_item) or (after_body != before_body)
                status_detail = {"changed": status_ok, "before": before_item[:80], "after": after_item[:80]}
            except Exception as exc:
                status_detail = {"error": str(exc)[:180]}
            checks["status_transition"] = {"ok": status_ok, **status_detail}

            # Check 6: Analytics view chart (SVG shapes or non-blank canvas)
            chart_ok = False
            chart_info: dict[str, Any] = {}
            try:
                if "analytics" in unique_views:
                    page.locator('[data-view="analytics"]').first.click(timeout=3000)
                elif len(unique_views) >= 2:
                    page.locator(f'[data-view="{unique_views[1]}"]').first.click(timeout=3000)
                page.wait_for_timeout(250)
                chart_info = page.evaluate(
                    """() => {
                        const root = document.querySelector('#view-analytics') || document.body;
                        const svgShapes = root.querySelectorAll('svg rect, svg path, svg circle, svg polygon').length;
                        const canvases = Array.from(root.querySelectorAll('canvas')).map(c => ({w: c.width, h: c.height}));
                        return { svgShapes, canvases };
                    }"""
                )
                chart_ok = int(chart_info.get("svgShapes", 0)) >= 2 or any(
                    c["w"] >= 120 and c["h"] >= 60 for c in chart_info.get("canvases", [])
                )
            except Exception as exc:
                chart_info = {"error": str(exc)[:180]}
            checks["analytics_chart"] = {"ok": chart_ok, **chart_info}

            # Check 7: Theme toggle (Dark default + visible Dark <-> Light change)
            theme_ok = False
            theme_detail: dict[str, Any] = {"dark_default_lum": dark_lum}
            try:
                if "settings" in unique_views and not page.locator("#theme-toggle").first.is_visible():
                    page.locator('[data-view="settings"]').first.click(timeout=3000)
                    page.wait_for_timeout(200)
                bg_before = page.evaluate("() => getComputedStyle(document.body).backgroundColor")
                attr_before = page.evaluate("() => document.documentElement.getAttribute('data-theme') || document.body.getAttribute('data-theme') || document.body.className")
                page.locator("#theme-toggle").first.click(timeout=3000)
                page.wait_for_timeout(250)
                bg_after = page.evaluate("() => getComputedStyle(document.body).backgroundColor")
                attr_after = page.evaluate("() => document.documentElement.getAttribute('data-theme') || document.body.getAttribute('data-theme') || document.body.className")
                page.screenshot(path=str(light_shot))
                lum_after = round(_avg_luminance(light_shot), 2)
                # Toggle back to dark so final state stays dark
                page.locator("#theme-toggle").first.click(timeout=3000)
                page.wait_for_timeout(180)
                theme_ok = (dark_lum < 115.0) and (
                    abs(lum_after - dark_lum) >= 25.0 or (bg_before != bg_after and attr_before != attr_after)
                )
                theme_detail.update({"lum_after": lum_after, "bg_before": bg_before, "bg_after": bg_after})
            except Exception as exc:
                theme_detail["error"] = str(exc)[:180]
            checks["theme_toggle"] = {"ok": theme_ok, **theme_detail}

            # Check 8: Full page reload persistence via localStorage
            persist_ok = False
            persist_detail: dict[str, Any] = {}
            try:
                ls_keys = page.evaluate("() => Object.keys(localStorage)")
                page.reload(wait_until="load", timeout=15000)
                page.wait_for_timeout(300)
                if unique_views:
                    try:
                        page.locator(f'[data-view="{unique_views[0]}"]').first.click(timeout=2000)
                        page.wait_for_timeout(150)
                    except Exception:
                        pass
                reloaded_text = page.locator("body").inner_text()
                persist_ok = (len(ls_keys) >= 1) and (probe_title in reloaded_text)
                persist_detail = {"ls_keys": ls_keys, "item_survived_reload": probe_title in reloaded_text}
            except Exception as exc:
                persist_detail["error"] = str(exc)[:180]
            checks["persistence_reload"] = {"ok": persist_ok, **persist_detail}

            # Check 9: Responsive Mobile viewport (390x844, <= 4px horizontal overflow)
            page.set_viewport_size({"width": 390, "height": 844})
            page.wait_for_timeout(250)
            mob = page.evaluate(
                """() => ({
                    overflow: Math.max(0, document.documentElement.scrollWidth - window.innerWidth),
                    scrollWidth: document.documentElement.scrollWidth,
                    innerWidth: window.innerWidth
                })"""
            )
            page.screenshot(path=str(mob_shot))
            checks["responsive_mobile"] = {"ok": int(mob["overflow"]) <= 4, **mob}

            # Check 10: Zero console/page runtime errors across all interactions
            checks["zero_runtime_errors"] = {
                "ok": len(console_errors) == 0 and len(page_errors) == 0,
                "console_errors": console_errors[:10],
                "page_errors": page_errors[:10],
            }

            video = page.video
            context.close()
            browser.close()
            if video is not None and clip_out_dir is not None:
                vpath = Path(video.path())
                if vpath.exists():
                    final_clip = clip_out_dir / f"{task_id}.webm"
                    shutil.copy2(vpath, final_clip)
    finally:
        server.stop()
        shutil.rmtree(raw_video_dir, ignore_errors=True)
        light_shot.unlink(missing_ok=True)

    ordered_keys = [
        "static_syntax",
        "multi_view_nav",
        "crud_create_and_render",
        "search_and_filter",
        "status_transition",
        "analytics_chart",
        "theme_toggle",
        "persistence_reload",
        "responsive_mobile",
        "zero_runtime_errors",
    ]
    score = round(sum(0.10 for k in ordered_keys if (checks.get(k) or {}).get("ok")), 3)
    passed = (
        score >= 0.90
        and checks["static_syntax"]["ok"]
        and checks["crud_create_and_render"]["ok"]
        and checks["persistence_reload"]["ok"]
        and checks["zero_runtime_errors"]["ok"]
    )
    return WebAppOracleReport(
        task_id=task_id,
        passed=passed,
        score=score,
        checks=checks,
        clip_path=str(final_clip) if final_clip else None,
        desktop_screenshot=str(desk_shot) if desk_shot.exists() else None,
        mobile_screenshot=str(mob_shot) if mob_shot.exists() else None,
    )
