from __future__ import annotations

from partner_bot.computer_use.errors import (
    AtSpiUnavailable,
    BackgroundUnavailable,
    DriverToolError,
    DriverUnavailable,
    StaleSnapshot,
    classify_driver_error,
)


def test_stale_classification():
    exc = classify_driver_error("click", "element token 's1:3' is stale")
    assert isinstance(exc, StaleSnapshot)
    assert exc.token == "s1:3"


def test_background_classification():
    exc = classify_driver_error(
        "click", "background_unavailable: toolkit rejected synthetic background events"
    )
    assert isinstance(exc, BackgroundUnavailable)


def test_atspi_classification():
    exc = classify_driver_error("get_window_state", "AT-SPI bus not reachable")
    assert isinstance(exc, AtSpiUnavailable)


def test_daemon_classification():
    exc = classify_driver_error("list_windows", "daemon not reachable on /tmp/x.sock")
    assert isinstance(exc, DriverUnavailable)


def test_unknown_is_tool_error():
    exc = classify_driver_error("click", "point_outside_window")
    assert isinstance(exc, DriverToolError)
    assert exc.tool == "click"
