"""BrowserController ABC — Playwright now, embedded native WebView/OS bridge in v1.0."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class BrowserState:
    url: str
    title: str
    viewport: tuple[int, int]
    console_errors: list[str] = field(default_factory=list)
    page_errors: list[str] = field(default_factory=list)
    ok: bool = True


@dataclass
class DomSnapshot:
    url: str
    title: str
    viewport: tuple[int, int]
    interactive_nodes: list[dict[str, Any]] = field(default_factory=list)
    canvases: list[dict[str, Any]] = field(default_factory=list)
    visible_text_excerpt: str = ""
    console_errors: list[str] = field(default_factory=list)
    page_errors: list[str] = field(default_factory=list)


class BrowserController(ABC):
    """Abstract isolated browser/computer-use environment."""

    @abstractmethod
    def open(
        self,
        url_or_file: str,
        viewport: tuple[int, int] = (1280, 720),
    ) -> BrowserState:
        """Navigate to URL or local workspace HTML file and capture errors."""

    @abstractmethod
    def inspect_dom(self, selector: str = "body", max_nodes: int = 40) -> DomSnapshot:
        """Return compact interactive accessibility/DOM tree and canvas info."""

    @abstractmethod
    def interact(
        self,
        action: str,
        target: str | None = None,
        keys_or_xy: Any = None,
        hold_ms: int = 0,
    ) -> dict[str, Any]:
        """Perform click, type, key press/hold, drag, or wait."""

    @abstractmethod
    def screenshot(self, region: dict[str, int] | None = None, wait_ms: int = 150) -> bytes:
        """Capture viewport or region PNG bytes for visual grounding."""

    @abstractmethod
    def close(self) -> None:
        """Cleanly dispose of browser resources and any temporary static server."""
