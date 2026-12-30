from __future__ import annotations

import importlib.util
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from .tools import ToolError, ToolResult, WorkspaceBoundary


@dataclass(frozen=True)
class BrowserStatus:
    available: bool
    package: bool
    browser: bool
    error: str | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "available": self.available,
            "package": self.package,
            "browser": self.browser,
            "error": self.error,
        }


class BrowserAutomation:
    def __init__(self, workspace: Path) -> None:
        self.boundary = WorkspaceBoundary(workspace)
        self._allowlist = {
            item.strip().lower()
            for item in os.environ.get("MACHI_BROWSER_ALLOWLIST", "").split(",")
            if item.strip()
        }

    def detect(self) -> BrowserStatus:
        package = importlib.util.find_spec("playwright") is not None
        if not package:
            return BrowserStatus(False, False, False, "Playwright package unavailable")
        try:
            from playwright.sync_api import sync_playwright

            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(headless=True)
                browser.close()
            return BrowserStatus(True, True, True, None)
        except Exception as exc:
            return BrowserStatus(False, True, False, str(exc))

    def _validate_url(self, url: str, approved: bool) -> None:
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
        if parsed.scheme not in ("http", "https") or not host:
            raise ToolError("Only HTTP and HTTPS URLs are allowed")
        local = host in ("127.0.0.1", "localhost")
        if not local and host not in self._allowlist and not approved:
            raise ToolError("External URL requires explicit approval")

    def analyse(
        self,
        url: str,
        approved: bool = False,
        screenshot_name: str = "browser.png",
    ) -> ToolResult:
        self._validate_url(url, approved)
        status = self.detect()
        if not status.available:
            return ToolResult("unavailable", status.error or "Browser automation unavailable")
        screenshot = self.boundary.resolve(f"browser/{screenshot_name}")
        screenshot.parent.mkdir(parents=True, exist_ok=True)
        try:
            from playwright.sync_api import sync_playwright

            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(headless=True)
                page = browser.new_page(viewport={"width": 1280, "height": 720})
                response = page.goto(url, wait_until="domcontentloaded", timeout=15_000)
                title = page.title()
                text = page.locator("body").inner_text(timeout=5_000)[:20_000]
                page.screenshot(path=str(screenshot), full_page=True)
                status_code = response.status if response else None
                browser.close()
            return ToolResult(
                "completed",
                f"Analysed browser page: {url}",
                data={
                    "url": url,
                    "title": title,
                    "status_code": status_code,
                    "text": text,
                    "screenshot": str(screenshot),
                },
            )
        except Exception as exc:
            raise ToolError(f"Browser automation failed: {exc}") from exc
