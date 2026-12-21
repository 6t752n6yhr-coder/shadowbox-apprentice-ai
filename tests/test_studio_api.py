"""V1.0 Shadowbox Studio API & Responsive UI Verification Tests."""

from __future__ import annotations

import threading
import time
from pathlib import Path

import httpx
import uvicorn
from playwright.sync_api import sync_playwright

from core.main import create_app


def test_studio_v1_api_and_responsive_ui(tmp_path: Path) -> None:
    app = create_app()
    port = 8772
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    time.sleep(1.2)

    base = f"http://127.0.0.1:{port}"
    try:
        # Verify core Studio V1.0 pages and endpoints
        assert httpx.get(f"{base}/", timeout=5.0).status_code == 200
        assert httpx.get(f"{base}/studio", timeout=5.0).status_code == 200
        assert httpx.get(f"{base}/mission-control", timeout=5.0).status_code == 200

        doc = httpx.get(f"{base}/api/v1/doctor", timeout=5.0)
        assert doc.status_code == 200
        assert "hardware" in doc.json() and "checks" in doc.json()

        ws = httpx.get(f"{base}/api/v1/workspaces", timeout=5.0)
        assert ws.status_code == 200 and "workspaces" in ws.json()

        ex = httpx.get(f"{base}/api/v1/exports", timeout=5.0)
        assert ex.status_code == 200 and "exports" in ex.json()

        bs = httpx.get(f"{base}/api/v1/benchmarks/summary", timeout=5.0)
        assert bs.status_code == 200

        hk = httpx.get(f"{base}/api/v1/observer/hooks/status", timeout=5.0)
        assert hk.status_code == 200 and "snippet" in hk.json()
        hk_pre = httpx.post(f"{base}/api/v1/observer/hooks/install", json={"target": "claude_code", "apply": False}, timeout=5.0)
        assert hk_pre.status_code == 200 and hk_pre.json().get("applied") is False

        ad = httpx.get(f"{base}/api/v1/models/adapters", timeout=5.0)
        assert ad.status_code == 200 and "adapters" in ad.json()

        sk_list = httpx.get(f"{base}/api/skills", timeout=5.0).json().get("skills", [])
        if sk_list:
            sid = sk_list[0]["skill_id"]
            sv = httpx.get(f"{base}/api/v1/skills/{sid}/versions", timeout=5.0)
            assert sv.status_code == 200 and "versions" in sv.json()

        # Playwright visual + responsive overflow + zero console error verification (1280x720 + 390x844)
        console_errs: list[str] = []
        page_errs: list[str] = []
        with sync_playwright() as pw:
            launch_kwargs = {"headless": True, "args": ["--no-sandbox", "--disable-dev-shm-usage"]}
            if Path("/usr/bin/google-chrome").exists():
                launch_kwargs["executable_path"] = "/usr/bin/google-chrome"
            browser = pw.chromium.launch(**launch_kwargs)
            page = browser.new_page(viewport={"width": 1280, "height": 720})
            page.on("console", lambda m: console_errs.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: page_errs.append(str(e)))

            page.goto(f"{base}/studio", wait_until="networkidle", timeout=15000)
            page.wait_for_timeout(400)
            desk_ov = int(page.evaluate("() => Math.max(0, document.documentElement.scrollWidth - window.innerWidth)"))
            assert desk_ov <= 4, f"Desktop horizontal overflow: {desk_ov}px"

            # Exercise all 5 Studio navigation views
            for view_name in ("memory", "teacher", "models", "benchmarks", "build"):
                page.locator(f".nav-item[data-view='{view_name}']").click()
                page.wait_for_timeout(150)

            # Mobile viewport check (390x844)
            page.set_viewport_size({"width": 390, "height": 844})
            page.wait_for_timeout(250)
            mob_ov = int(page.evaluate("() => Math.max(0, document.documentElement.scrollWidth - window.innerWidth)"))
            assert mob_ov <= 4, f"Mobile horizontal overflow: {mob_ov}px"

            browser.close()

        assert not console_errs, f"Studio console errors: {console_errs}"
        assert not page_errs, f"Studio page errors: {page_errs}"
    finally:
        server.should_exit = True
        t.join(timeout=5)
