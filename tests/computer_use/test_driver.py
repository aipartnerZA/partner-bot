from __future__ import annotations

import asyncio

import pytest

from partner_bot.computer_use.driver import CuaDriver, _parse_doctor
from partner_bot.computer_use.errors import BackgroundUnavailable
from partner_bot.computer_use.models import DoctorReport

from .conftest import make_driver


def test_parse_doctor_checks():
    report = _parse_doctor(
        "[ok  ] display server: X11 (DISPLAY=:99)\n"
        "[warn] AT-SPI: bus not reachable\n"
        "[fail] daemon: not running\n"
    )
    assert [c.status for c in report] == ["ok", "warn", "fail"]
    assert report[1].name == "AT-SPI"


def test_list_windows_filters_client_side(tmp_path):
    async def run():
        _, driver = make_driver(tmp_path)
        await driver.start()
        try:
            windows = await driver.list_windows("Fake")
            assert len(windows) == 1
            assert windows[0].title == "Fake Editor"
            assert await driver.list_windows("nope") == []
        finally:
            await driver.close()

    asyncio.run(run())


def test_snapshot_parsing_and_generation(tmp_path):
    async def run():
        _, driver = make_driver(tmp_path)
        await driver.start()
        try:
            first = await driver.get_window_state(100, 10)
            second = await driver.get_window_state(100, 10)
            assert first.generation < second.generation
            assert first.title == "Fake Editor"
            assert first.find(role="button").label == "Save"
            assert first.find(token="bg-fail").label == "Unstable"
        finally:
            await driver.close()

    asyncio.run(run())


def test_background_refusal_maps_to_taxonomy(tmp_path):
    async def run():
        _, driver = make_driver(tmp_path)
        await driver.start()
        try:
            with pytest.raises(BackgroundUnavailable):
                await driver.click(100, 10, element_token="bg-fail")
        finally:
            await driver.close()

    asyncio.run(run())


def test_launch_app_adds_window(tmp_path):
    async def run():
        _, driver = make_driver(tmp_path)
        await driver.start()
        try:
            await driver.launch_app("new-app")
            windows = await driver.list_windows("new-app")
            assert windows and windows[0].app_name == "new-app"
        finally:
            await driver.close()

    asyncio.run(run())


def test_doctor_uses_injected_runner(tmp_path):
    async def run():
        _, driver = make_driver(tmp_path)
        report = await driver.doctor()
        assert report.ok
        assert report.version == "fake"
        assert report.checks

    asyncio.run(run())
