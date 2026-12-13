"""Browser routing.

Desktop pixels are never the right surface for web content. This module provides a
small, explicit browser session that the service routes to when a target is an
HTTP(S) URL. Playwright is an optional dependency; without it the desktop backend
still works and browser tasks fail with a clear error.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Literal, Protocol
from urllib.parse import urlparse

from .config import ComputerUseConfig
from .errors import BrowserUnavailable
from .models import ActionStatus

BrowserActionKind = Literal["goto", "fill", "click", "press", "wait", "expect_text"]


@dataclass(frozen=True, slots=True)
class BrowserAction:
    kind: BrowserActionKind
    selector: str = ""
    value: str = ""
    key: str = ""
    seconds: float = 0.0
    expected: str = ""


@dataclass(frozen=True, slots=True)
class BrowserResult:
    status: ActionStatus
    url: str = ""
    title: str = ""
    text: str = ""
    detail: str = ""
    steps: tuple[str, ...] = field(default_factory=tuple)


class BrowserSession(Protocol):
    available: bool

    async def start(self) -> None: ...
    async def close(self) -> None: ...
    async def run(self, url: str, actions: list[BrowserAction]) -> BrowserResult: ...


class NullBrowser:
    available = False

    async def start(self) -> None:
        return None

    async def close(self) -> None:
        return None

    async def run(self, url: str, actions: list[BrowserAction]) -> BrowserResult:
        raise BrowserUnavailable(
            "no browser engine is installed; install the 'browser' extra "
            "(playwright) or set computer_use.browser.engine = \"none\""
        )


class PlaywrightBrowser:
    available = True

    def __init__(self, config: ComputerUseConfig) -> None:
        self.config = config
        self._playwright = None
        self._browser = None
        self._page = None

    async def start(self) -> None:
        if self._page is not None:
            return
        try:
            from playwright.async_api import async_playwright
        except ImportError as exc:
            raise BrowserUnavailable(
                "playwright is not installed; pip install 'partner-bot[browser]'"
            ) from exc
        try:
            self._playwright = await async_playwright().start()
            self._browser = await self._playwright.chromium.launch(
                headless=self.config.browser_headless
            )
            self._page = await self._browser.new_page()
        except Exception as exc:  # noqa: BLE001 - browser startup is environment-specific
            await self.close()
            raise BrowserUnavailable(f"could not start browser: {exc}") from exc

    async def close(self) -> None:
        if self._browser is not None:
            try:
                await self._browser.close()
            except Exception:
                pass
        if self._playwright is not None:
            try:
                await self._playwright.stop()
            except Exception:
                pass
        self._page = None
        self._browser = None
        self._playwright = None

    async def run(self, url: str, actions: list[BrowserAction]) -> BrowserResult:
        if self._page is None:
            await self.start()
        assert self._page is not None
        timeout = self.config.browser_timeout_ms
        steps: list[str] = []
        text = ""
        try:
            await self._page.goto(url, wait_until="domcontentloaded", timeout=timeout)
            steps.append(f"goto {url}")
            for action in actions:
                if action.kind == "goto":
                    await self._page.goto(action.value or action.selector, wait_until="domcontentloaded", timeout=timeout)
                    steps.append(f"goto {action.value or action.selector}")
                elif action.kind == "fill":
                    await self._page.fill(action.selector, action.value, timeout=timeout)
                    steps.append(f"fill {action.selector}")
                elif action.kind == "click":
                    await self._page.click(action.selector, timeout=timeout)
                    steps.append(f"click {action.selector}")
                elif action.kind == "press":
                    target = action.selector or "body"
                    await self._page.press(target, action.key, timeout=timeout)
                    steps.append(f"press {action.key}")
                elif action.kind == "wait":
                    await asyncio.sleep(max(0.0, action.seconds))
                    steps.append(f"wait {action.seconds}s")
                elif action.kind == "expect_text":
                    text = await self._page.inner_text("body")
                    if action.expected and action.expected not in text:
                        return BrowserResult(
                            status=ActionStatus.FAILED,
                            url=self._page.url,
                            title=await self._page.title(),
                            text=text[:4000],
                            detail=f"expected text not found: {action.expected!r}",
                            steps=tuple(steps),
                        )
                    steps.append(f"expect_text {action.expected!r}")
                else:
                    return BrowserResult(
                        status=ActionStatus.UNVERIFIED,
                        url=self._page.url,
                        title=await self._page.title(),
                        text=text[:4000],
                        detail=f"unknown browser action {action.kind!r}",
                        steps=tuple(steps),
                    )
            text = await self._page.inner_text("body")
            title = await self._page.title()
            return BrowserResult(
                status=ActionStatus.VERIFIED,
                url=self._page.url,
                title=title,
                text=text[:4000],
                detail="browser actions dispatched",
                steps=tuple(steps),
            )
        except Exception as exc:  # noqa: BLE001 - page errors are reported, not raised raw
            return BrowserResult(
                status=ActionStatus.FAILED,
                url=url,
                text=text[:4000],
                detail=str(exc),
                steps=tuple(steps),
            )


def make_browser(config: ComputerUseConfig) -> BrowserSession:
    if not config.browser_enabled or config.browser_engine == "none":
        return NullBrowser()
    if config.browser_engine in ("playwright", "cdp"):
        return PlaywrightBrowser(config)
    return NullBrowser()


def is_web_url(target: str) -> bool:
    try:
        parsed = urlparse(target)
    except ValueError:
        return False
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)
