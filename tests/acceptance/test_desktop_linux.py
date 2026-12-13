from __future__ import annotations

import asyncio
import os
import signal

import pytest

from partner_bot.computer_use import (
    ActionStatus,
    BackgroundUnavailable,
    Delivery,
    DriverUnavailable,
    ForegroundApprovalRequired,
    StaleSnapshot,
    text_present,
    value_is,
)

pytestmark = pytest.mark.desktop


def entry_of(snapshot):
    return snapshot.require(role="text")


def button_of(snapshot):
    return snapshot.require(role="button", name="Save")


def test_t1_background_set_value_preserves_focus_and_pointer(live):
    first = live.run(live.launch("T1-A"))
    second = live.run(live.launch("T1-B"))
    live.run(live.observe(first))
    live.run(live.observe(second))

    live.focus(second.window.window_id)
    focus_before = live.focused()
    pointer_before = live.pointer()

    entry = entry_of(first.snapshot)
    result = live.run(
        live.service.set_value(
            first.snapshot,
            entry,
            "hello",
            expect=value_is(token=entry.token, expected="hello"),
        )
    )

    assert result.status is ActionStatus.VERIFIED
    assert live.pointer() == pointer_before
    if focus_before is not None:
        assert live.focused() == focus_before

    live.run(live.observe(first))
    assert entry_of(first.snapshot).value == "hello"


def test_t2_occluded_window_still_accepts_background_input(live):
    target = live.run(live.launch("T2-target"))
    cover = live.run(live.launch("T2-cover"))
    live.run(live.observe(target))
    live.raise_window(cover.window.window_id)
    pointer_before = live.pointer()

    entry = entry_of(target.snapshot)
    result = live.run(
        live.service.set_value(
            target.snapshot,
            entry,
            "occluded",
            expect=value_is(token=entry.token, expected="occluded"),
        )
    )
    assert result.status is ActionStatus.VERIFIED
    assert live.pointer() == pointer_before


def test_t3_pixel_background_refusal_is_explicit(live):
    app = live.run(live.launch("T3-canvas", canvas=True))
    snapshot = app.snapshot

    # The driver refuses a background pixel action when the target has no
    # focus-free input backend. The service must surface that refusal and must
    # not silently foreground the window.
    with pytest.raises(BackgroundUnavailable):
        live.run(
            live.service.click(
                snapshot,
                delivery=Delivery.PIXEL,
                x=150,
                y=70,
                expect=text_present("canvas-clicked"),
            )
        )

    live.run(live.observe(app))
    assert not any(
        e.label == "canvas-clicked" for e in app.snapshot.elements
    )


def test_t4_stale_snapshot_is_rejected(live):
    app = live.run(live.launch("T4-stale"))
    first = app.snapshot
    button = button_of(first)
    live.run(live.observe(app))
    with pytest.raises(StaleSnapshot):
        live.run(live.service.click(first, button))


def test_t7_foreground_requires_explicit_approval(live):
    app = live.run(live.launch("T7-foreground"))
    button = button_of(app.snapshot)
    with pytest.raises(ForegroundApprovalRequired):
        live.run(
            live.service.click(
                app.snapshot,
                button,
                delivery=Delivery.FOREGROUND,
            )
        )


def test_t8_audit_is_redacted(live):
    app = live.run(live.launch("T8-audit"))
    entry = entry_of(app.snapshot)
    result = live.run(
        live.service.set_value(
            app.snapshot,
            entry,
            "secret-value",
            expect=value_is(token=entry.token, expected="secret-value"),
        )
    )
    assert result.status is ActionStatus.VERIFIED
    records = live.service.audit.read_lines()
    assert records[-1]["action"] == "set_value"
    assert records[-1]["status"] == "verified"
    raw = open(live.config.audit_path, encoding="utf-8").read()
    assert "secret-value" not in raw


def test_t10_driver_crash_is_structured(live):
    app = live.run(live.launch("T10-crash"))
    client = live.service.driver.client
    assert client is not None and client.pid
    os.kill(client.pid, signal.SIGKILL)
    live.run(asyncio.sleep(0.5))
    with pytest.raises(DriverUnavailable):
        live.run(
            live.service.observe(app.window.pid, app.window.window_id)
        )


@pytest.mark.skip(reason="browser acceptance needs the optional Playwright extra")
def test_t5_web_task(live):
    pass


@pytest.mark.skip(reason="no native Wayland compositor in the acceptance image")
def test_t6_native_wayland_refusal(live):
    pass


@pytest.mark.skip(reason="latency/token budget is benchmarked separately, not in CI")
def test_t9_observation_budget(live):
    pass
