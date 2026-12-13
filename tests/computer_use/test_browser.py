from __future__ import annotations

import asyncio

import pytest

from partner_bot.computer_use.browser import (
    NullBrowser,
    PlaywrightBrowser,
    is_web_url,
    make_browser,
)
from partner_bot.computer_use.config import ComputerUseConfig
from partner_bot.computer_use.errors import BrowserUnavailable


def test_is_web_url():
    assert is_web_url("https://example.com/path")
    assert is_web_url("http://localhost:8000")
    assert not is_web_url("file:///tmp/x")
    assert not is_web_url("not a url")
    assert not is_web_url("https://")


def test_null_browser_refuses():
    async def run():
        with pytest.raises(BrowserUnavailable):
            await NullBrowser().run("https://example.com", [])

    asyncio.run(run())


def test_make_browser_respects_disable():
    cfg = ComputerUseConfig(browser_enabled=False)
    assert isinstance(make_browser(cfg), NullBrowser)
    cfg = ComputerUseConfig(browser_enabled=True, browser_engine="playwright")
    assert isinstance(make_browser(cfg), PlaywrightBrowser)
