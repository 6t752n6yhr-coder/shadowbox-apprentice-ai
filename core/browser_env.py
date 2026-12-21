"""Isolated Playwright browser environment for Hybrid DOM + Vision grounding."""

from __future__ import annotations

import functools
import http.server
import io
import socketserver
import threading
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image
from playwright.sync_api import Browser, BrowserContext, Page, Playwright, sync_playwright

from interfaces.browser import BrowserController, BrowserState, DomSnapshot


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return

    def do_GET(self) -> None:
        if self.path.split("?", 1)[0] == "/favicon.ico":
            fav = Path(self.directory) / "favicon.ico"
            if not fav.exists():
                self.send_response(204)
                self.end_headers()
                return
        super().do_GET()


class _LocalStaticServer:
    """Serves a task workspace over 127.0.0.1 on an ephemeral free port."""

    def __init__(self, root_dir: Path):
        self.root_dir = root_dir.resolve()
        handler = functools.partial(_QuietHandler, directory=str(self.root_dir))
        self._httpd = socketserver.TCPServer(("127.0.0.1", 0), handler)
        self.port = self._httpd.server_address[1]
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def stop(self) -> None:
        self._httpd.shutdown()
        self._httpd.server_close()


def check_non_blank_png(png_bytes: bytes) -> tuple[bool, float]:
    """Return (is_non_blank, pixel_stddev) to catch blank/black/white renders."""
    with Image.open(io.BytesIO(png_bytes)) as img:
        arr = np.asarray(img.convert("RGB"), dtype=np.float32)
        std = float(arr.std())
        return std > 3.5, round(std, 2)


class PlaywrightBrowserEnv(BrowserController):
    """Isolated Chromium workspace with DOM tree extraction, input, and screenshots."""

    def __init__(
        self,
        workspace_dir: str | Path,
        executable_path: str = "/usr/bin/google-chrome",
        headless: bool = True,
        record_video_dir: str | Path | None = None,
    ):
        self.workspace_dir = Path(workspace_dir).resolve()
        self.executable_path = executable_path
        self.headless = headless
        self.record_video_dir = Path(record_video_dir) if record_video_dir else None

        self._server: _LocalStaticServer | None = None
        self._pw: Playwright | None = None
        self._browser: Browser | None = None
        self._context: BrowserContext | None = None
        self._page: Page | None = None
        self.console_errors: list[str] = []
        self.page_errors: list[str] = []
        self.current_viewport: tuple[int, int] = (1280, 720)
        self.last_video_path: Path | None = None

    def _ensure_started(self, viewport: tuple[int, int]) -> Page:
        if self._server is None:
            self._server = _LocalStaticServer(self.workspace_dir)
        if self._pw is None:
            self._pw = sync_playwright().start()
            launch_kwargs: dict[str, Any] = {
                "headless": self.headless,
                "args": [
                    "--no-sandbox",
                    "--disable-dev-shm-usage",
                    "--disable-gpu-sandbox",
                    "--use-gl=angle",
                    "--use-angle=swiftshader",
                    "--enable-unsafe-swiftshader",
                    "--enable-webgl",
                    "--autoplay-policy=no-user-gesture-required",
                ],
            }
            if Path(self.executable_path).exists():
                launch_kwargs["executable_path"] = self.executable_path
            self._browser = self._pw.chromium.launch(**launch_kwargs)
        if self._context is None:
            ctx_kwargs: dict[str, Any] = {
                "viewport": {"width": viewport[0], "height": viewport[1]}
            }
            if self.record_video_dir:
                self.record_video_dir.mkdir(parents=True, exist_ok=True)
                ctx_kwargs["record_video_dir"] = str(self.record_video_dir)
                ctx_kwargs["record_video_size"] = {"width": viewport[0], "height": viewport[1]}
            self._context = self._browser.new_context(**ctx_kwargs)
            self._page = self._context.new_page()
            self._page.on(
                "console",
                lambda msg: self.console_errors.append(msg.text)
                if msg.type == "error"
                else None,
            )
            self._page.on("pageerror", lambda err: self.page_errors.append(str(err)))
        elif self.current_viewport != viewport and self._page is not None:
            self._page.set_viewport_size({"width": viewport[0], "height": viewport[1]})
        self.current_viewport = viewport
        assert self._page is not None
        return self._page

    def _resolve_url(self, url_or_file: str) -> str:
        raw = (url_or_file or "index.html").strip()
        if raw.startswith(("http://127.0.0.1", "http://localhost")):
            return raw
        if raw.startswith(("http://", "https://")):
            raise PermissionError("Isolated workspace browser only permits localhost/workspace files.")
        clean = raw.lstrip("/")
        assert self._server is not None
        return f"{self._server.base_url}/{clean}"

    def open(
        self,
        url_or_file: str = "index.html",
        viewport: tuple[int, int] = (1280, 720),
    ) -> BrowserState:
        page = self._ensure_started(viewport)
        self.console_errors.clear()
        self.page_errors.clear()
        url = self._resolve_url(url_or_file)
        page.goto(url, wait_until="load", timeout=15000)
        page.wait_for_timeout(200)
        return BrowserState(
            url=page.url,
            title=page.title(),
            viewport=viewport,
            console_errors=list(self.console_errors),
            page_errors=list(self.page_errors),
            ok=(len(self.console_errors) == 0 and len(self.page_errors) == 0),
        )

    def inspect_dom(self, selector: str = "body", max_nodes: int = 40) -> DomSnapshot:
        if self._page is None:
            raise RuntimeError("Call browser_open before browser_inspect_dom.")
        data = self._page.evaluate(
            """([sel, limit]) => {
                const root = document.querySelector(sel) || document.body;
                const interactive = [];
                const q = 'button, a, input, select, textarea, [role="button"], [id*="score"], [id*="lives"], [id*="high"], [id*="status"], [id*="pause"], [id*="restart"], [id*="start"]';
                for (const el of root.querySelectorAll(q)) {
                    if (interactive.length >= limit) break;
                    const r = el.getBoundingClientRect();
                    const style = getComputedStyle(el);
                    const visible = style.display !== 'none' && style.visibility !== 'hidden' && r.width > 0 && r.height > 0;
                    interactive.push({
                        tag: el.tagName.toLowerCase(),
                        id: el.id || '',
                        classes: (el.className && typeof el.className === 'string') ? el.className.slice(0, 60) : '',
                        text: (el.innerText || el.value || '').trim().slice(0, 80),
                        visible,
                        box: { x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.width), h: Math.round(r.height) }
                    });
                }
                const canvases = [];
                for (const c of root.querySelectorAll('canvas')) {
                    const r = c.getBoundingClientRect();
                    canvases.push({
                        id: c.id || '',
                        width: c.width,
                        height: c.height,
                        box: { x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.width), h: Math.round(r.height) }
                    });
                }
                const text = (root.innerText || '').replace(/\\s+/g, ' ').trim().slice(0, 400);
                return { interactive, canvases, text };
            }""",
            [selector or "body", max_nodes],
        )
        return DomSnapshot(
            url=self._page.url,
            title=self._page.title(),
            viewport=self.current_viewport,
            interactive_nodes=data["interactive"],
            canvases=data["canvases"],
            visible_text_excerpt=data["text"],
            console_errors=list(self.console_errors),
            page_errors=list(self.page_errors),
        )

    def interact(
        self,
        action: str,
        target: str | None = None,
        keys_or_xy: Any = None,
        hold_ms: int = 0,
    ) -> dict[str, Any]:
        if self._page is None:
            raise RuntimeError("Call browser_open before browser_interact.")
        act = (action or "").lower().strip()
        if act == "click":
            if target:
                self._page.locator(target).first.click(timeout=5000)
            elif isinstance(keys_or_xy, (list, tuple)) and len(keys_or_xy) == 2:
                self._page.mouse.click(float(keys_or_xy[0]), float(keys_or_xy[1]))
            else:
                return {"ok": False, "error": "click requires target selector or [x, y]"}
        elif act == "type":
            if not target:
                return {"ok": False, "error": "type requires target selector"}
            self._page.locator(target).first.fill(str(keys_or_xy or ""), timeout=5000)
        elif act == "select":
            if not target:
                return {"ok": False, "error": "select requires target selector"}
            self._page.locator(target).first.select_option(str(keys_or_xy or ""), timeout=5000)
        elif act in {"press", "key", "key_hold", "hold"}:
            key = str(keys_or_xy or target or "Space")
            if hold_ms and hold_ms > 0:
                self._page.keyboard.down(key)
                self._page.wait_for_timeout(min(int(hold_ms), 3000))
                self._page.keyboard.up(key)
            else:
                self._page.keyboard.press(key)
        elif act == "wait":
            ms = int(hold_ms or keys_or_xy or 300)
            self._page.wait_for_timeout(min(ms, 4000))
        else:
            return {"ok": False, "error": f"Unsupported browser action: {action!r}"}

        self._page.wait_for_timeout(120)
        return {
            "ok": True,
            "action": act,
            "console_errors": list(self.console_errors),
            "page_errors": list(self.page_errors),
        }

    def screenshot(self, region: dict[str, int] | None = None, wait_ms: int = 150) -> bytes:
        if self._page is None:
            raise RuntimeError("Call browser_open before browser_screenshot.")
        if wait_ms > 0:
            self._page.wait_for_timeout(min(wait_ms, 2000))
        kwargs: dict[str, Any] = {"type": "png"}
        if region and all(k in region for k in ("x", "y", "width", "height")):
            kwargs["clip"] = {
                "x": float(region["x"]),
                "y": float(region["y"]),
                "width": float(region["width"]),
                "height": float(region["height"]),
            }
        return self._page.screenshot(**kwargs)

    @property
    def page(self) -> Page | None:
        return self._page

    def close(self) -> None:
        try:
            if self._page is not None and self._page.video is not None:
                self.last_video_path = Path(self._page.video.path())
        except Exception:
            pass
        for obj in (self._context, self._browser):
            if obj is not None:
                try:
                    obj.close()
                except Exception:
                    pass
        if self._pw is not None:
            try:
                self._pw.stop()
            except Exception:
                pass
        if self._server is not None:
            try:
                self._server.stop()
            except Exception:
                pass
        self._page = None
        self._context = None
        self._browser = None
        self._pw = None
        self._server = None
