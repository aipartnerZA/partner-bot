from __future__ import annotations

import asyncio

import pytest

from partner_bot.computer_use.browser import BrowserResult, NullBrowser
from partner_bot.computer_use.errors import (
    BackgroundUnavailable,
    BrowserUnavailable,
    ForegroundApprovalRequired,
    PolicyError,
    StaleSnapshot,
)
from partner_bot.computer_use.models import ActionStatus, Delivery
from partner_bot.computer_use.service import Step
from partner_bot.computer_use.verify import text_present, value_is

from .conftest import make_service


class FakeBrowser:
    available = True

    def __init__(self) -> None:
        self.started = False
        self.closed = False
        self.calls = []

    async def start(self) -> None:
        self.started = True

    async def close(self) -> None:
        self.closed = True

    async def run(self, url, actions):
        self.calls.append((url, actions))
        return BrowserResult(
            status=ActionStatus.VERIFIED,
            url=url,
            title="Fake page",
            text="ok",
            detail="fake browser",
        )


def test_start_reports_ready_and_observes(tmp_path):
    async def run():
        _, _, service = make_service(tmp_path)
        await service.start()
        try:
            health = await service.health()
            assert health.status.value == "ready"
            windows = await service.list_windows()
            assert windows[0].title == "Fake Editor"
            snap = await service.observe(100, 10)
            assert snap.elements
        finally:
            await service.close()

    asyncio.run(run())


def test_set_value_verified_and_audited(tmp_path):
    async def run():
        _, _, service = make_service(tmp_path)
        await service.start()
        try:
            snap = await service.observe(100, 10)
            entry = snap.require(role="text")
            result = await service.set_value(
                snap,
                entry,
                "hello",
                expect=value_is(token=entry.token, expected="hello"),
            )
            assert result.status is ActionStatus.VERIFIED
            records = service.audit.read_lines()
            assert records[-1]["action"] == "set_value"
            assert records[-1]["status"] == "verified"
            assert records[-1]["element"]["value"] == ""
        finally:
            await service.close()

    asyncio.run(run())


def test_click_without_expect_is_unverified(tmp_path):
    async def run():
        _, _, service = make_service(tmp_path)
        await service.start()
        try:
            snap = await service.observe(100, 10)
            button = snap.require(role="button", name="Save")
            result = await service.click(snap, button)
            assert result.status is ActionStatus.UNVERIFIED
        finally:
            await service.close()

    asyncio.run(run())


def test_click_with_expect_is_verified(tmp_path):
    async def run():
        _, _, service = make_service(tmp_path)
        await service.start()
        try:
            snap = await service.observe(100, 10)
            button = snap.require(role="button", name="Save")
            result = await service.click(snap, button, expect=text_present("saved"))
            assert result.status is ActionStatus.VERIFIED
        finally:
            await service.close()

    asyncio.run(run())


def test_stale_snapshot_is_rejected_before_dispatch(tmp_path):
    async def run():
        _, _, service = make_service(tmp_path)
        await service.start()
        try:
            first = await service.observe(100, 10)
            await service.observe(100, 10)
            with pytest.raises(StaleSnapshot):
                await service.click(first, first.require(role="button"))
        finally:
            await service.close()

    asyncio.run(run())


def test_background_refusal_is_raised_and_audited(tmp_path):
    async def run():
        _, _, service = make_service(tmp_path)
        await service.start()
        try:
            snap = await service.observe(100, 10)
            element = snap.require(token="bg-fail")
            with pytest.raises(BackgroundUnavailable):
                await service.click(snap, element)
            records = service.audit.read_lines()
            assert records[-1]["status"] == "failed"
            assert "background" in records[-1]["detail"]
        finally:
            await service.close()

    asyncio.run(run())


def test_foreground_never_requires_approval_before_dispatch(tmp_path):
    async def run():
        _, _, service = make_service(tmp_path, allow_foreground="never")
        await service.start()
        try:
            snap = await service.observe(100, 10)
            button = snap.require(role="button", name="Save")
            with pytest.raises(ForegroundApprovalRequired):
                await service.click(snap, button, delivery=Delivery.FOREGROUND)
        finally:
            await service.close()

    asyncio.run(run())


def test_execute_steps_verifies_each_step(tmp_path):
    async def run():
        _, _, service = make_service(tmp_path)
        await service.start()
        try:
            results = await service.execute_steps(
                100,
                10,
                [
                    Step(
                        "set_value",
                        role="text",
                        value="hello",
                        expect=value_is(role="text", expected="hello"),
                    ),
                    Step(
                        "click",
                        role="button",
                        name="Save",
                        expect=text_present("saved"),
                    ),
                ],
            )
            assert [r.status for r in results] == [
                ActionStatus.VERIFIED,
                ActionStatus.VERIFIED,
            ]
        finally:
            await service.close()

    asyncio.run(run())


def test_launch_returns_matching_window(tmp_path):
    async def run():
        _, _, service = make_service(tmp_path)
        await service.start()
        try:
            windows = await service.launch("new-app")
            assert windows
            assert any(w.app_name == "new-app" for w in windows)
        finally:
            await service.close()

    asyncio.run(run())


def test_web_task_routes_to_browser(tmp_path):
    async def run():
        browser = FakeBrowser()
        _, _, service = make_service(tmp_path, browser=browser)
        await service.start()
        try:
            result = await service.web_task("https://example.com")
            assert result.status is ActionStatus.VERIFIED
            assert browser.calls[0][0] == "https://example.com"
            assert not browser.closed
        finally:
            await service.close()

    asyncio.run(run())


def test_web_task_without_browser_raises_and_audits(tmp_path):
    async def run():
        _, _, service = make_service(tmp_path, browser=NullBrowser())
        await service.start()
        try:
            with pytest.raises(BrowserUnavailable):
                await service.web_task("https://example.com")
            records = service.audit.read_lines()
            assert records[-1]["status"] == "failed"
        finally:
            await service.close()

    asyncio.run(run())


def test_closed_service_refuses_work(tmp_path):
    async def run():
        _, _, service = make_service(tmp_path)
        await service.start()
        await service.close()
        with pytest.raises(PolicyError):
            await service.observe(100, 10)

    asyncio.run(run())
