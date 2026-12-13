from __future__ import annotations

import sys
from pathlib import Path

import pytest

from partner_bot.computer_use import (
    AllowAllApproval,
    ComputerUseConfig,
    ComputerUseService,
    CuaDriver,
    DoctorCheck,
    DoctorReport,
    DriverSupervisor,
)

FAKE_SERVER = Path(__file__).with_name("fake_mcp_server.py")


def fake_doctor() -> DoctorReport:
    return DoctorReport(
        ok=True,
        output="[ok  ] display server: X11 (DISPLAY=:99)\n[ok  ] AT-SPI: reachable",
        checks=(
            DoctorCheck("ok", "display server", "X11 (DISPLAY=:99)"),
            DoctorCheck("ok", "AT-SPI", "reachable via session bus"),
        ),
        version="fake",
    )


def make_config(tmp_path: Path, **overrides) -> ComputerUseConfig:
    values = {
        "driver_command": sys.executable,
        "driver_args": (str(FAKE_SERVER),),
        "display": ":99",
        "default_app_policy": "allow",
        "allow_foreground": "never",
        "audit_path": str(tmp_path / "audit.jsonl"),
        "browser_enabled": False,
        "browser_engine": "none",
    }
    values.update(overrides)
    return ComputerUseConfig(**values)


def make_driver(tmp_path: Path, **overrides) -> tuple[ComputerUseConfig, CuaDriver]:
    config = make_config(tmp_path, **overrides)
    driver = CuaDriver(
        config,
        env={"DISPLAY": ":99"},
        doctor_runner=fake_doctor,
    )
    return config, driver


def make_service(
    tmp_path: Path,
    *,
    approvals=None,
    browser=None,
    **overrides,
) -> tuple[ComputerUseConfig, CuaDriver, ComputerUseService]:
    config, driver = make_driver(tmp_path, **overrides)
    service = ComputerUseService(
        config,
        driver=driver,
        approvals=approvals or AllowAllApproval(),
        browser=browser,
        supervisor=DriverSupervisor(config, driver, env={"DISPLAY": ":99"}),
    )
    return config, driver, service


@pytest.fixture
def fake_driver(tmp_path):
    return make_driver(tmp_path)


@pytest.fixture
def fake_service(tmp_path):
    config, driver, service = make_service(tmp_path)
    return config, driver, service
