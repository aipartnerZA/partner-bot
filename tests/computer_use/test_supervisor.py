from __future__ import annotations

import asyncio

import pytest

from partner_bot.computer_use.config import ComputerUseConfig
from partner_bot.computer_use.driver import CuaDriver
from partner_bot.computer_use.errors import UnsupportedSession
from partner_bot.computer_use.models import DoctorCheck, DoctorReport, HealthStatus, SessionKind
from partner_bot.computer_use.supervisor import DriverSupervisor, detect_session

from .conftest import fake_doctor, make_config


def supervisor_with(report, *, env=None, config=None):
    config = config or make_config(__import__("pathlib").Path("/tmp"))
    driver = CuaDriver(
        config,
        env=env or {"DISPLAY": ":99"},
        doctor_runner=lambda: report,
    )
    return DriverSupervisor(config, driver, env=env or {"DISPLAY": ":99"})


def test_detect_x11():
    info = detect_session({"DISPLAY": ":0.0"})
    assert info.kind is SessionKind.X11
    assert info.supported


def test_detect_xwayland():
    info = detect_session({"DISPLAY": ":0", "WAYLAND_DISPLAY": "wayland-0"})
    assert info.kind is SessionKind.XWAYLAND
    assert info.supported


def test_detect_native_wayland_is_unsupported():
    info = detect_session({"WAYLAND_DISPLAY": "wayland-0"})
    assert info.kind is SessionKind.WAYLAND
    assert not info.supported


def test_detect_headless():
    info = detect_session({})
    assert info.kind is SessionKind.HEADLESS
    assert not info.supported


def test_health_ready():
    async def run():
        sup = supervisor_with(fake_doctor())
        health = await sup.health()
        assert health.status is HealthStatus.READY
        assert health.session.kind is SessionKind.X11

    asyncio.run(run())


def test_health_unavailable_on_fail():
    report = DoctorReport(
        ok=False,
        output="",
        checks=(DoctorCheck("fail", "display server", "auth failed"),),
    )

    async def run():
        health = await supervisor_with(report).health()
        assert health.status is HealthStatus.UNAVAILABLE

    asyncio.run(run())


def test_health_unavailable_on_atspi_warn():
    report = DoctorReport(
        ok=True,
        output="",
        checks=(
            DoctorCheck("ok", "display server", "X11"),
            DoctorCheck("warn", "AT-SPI", "bus not reachable"),
        ),
    )

    async def run():
        health = await supervisor_with(report).health()
        assert health.status is HealthStatus.UNAVAILABLE
        assert "AT-SPI" in health.reasons[0]

    asyncio.run(run())


def test_benign_display_warning_stays_ready():
    report = DoctorReport(
        ok=True,
        output="",
        checks=(
            DoctorCheck("warn", "X11 connection", "no top-level windows returned"),
            DoctorCheck("ok", "AT-SPI", "reachable"),
        ),
    )

    async def run():
        health = await supervisor_with(report).health()
        assert health.status is HealthStatus.READY

    asyncio.run(run())


def test_wayland_unsupported_before_doctor():
    async def run():
        sup = supervisor_with(
            fake_doctor(),
            env={"WAYLAND_DISPLAY": "wayland-0", "XDG_SESSION_TYPE": "wayland"},
            config=ComputerUseConfig(enable_wayland=False),
        )
        health = await sup.health()
        assert health.status is HealthStatus.UNSUPPORTED
        with pytest.raises(UnsupportedSession):
            await sup.ensure_ready()

    asyncio.run(run())
