from __future__ import annotations

import asyncio
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

from partner_bot.computer_use import (
    AllowAllApproval,
    ComputerUseConfig,
    ComputerUseService,
    CuaDriver,
    DriverSupervisor,
    IsolatedDesktop,
)

GTK_APP = Path(__file__).with_name("gtk_app.py")


@dataclass
class App:
    proc: asyncio.subprocess.Process
    window: object
    snapshot: object

    async def close(self) -> None:
        if self.proc.returncode is None:
            self.proc.terminate()
            try:
                await asyncio.wait_for(self.proc.wait(), timeout=3)
            except asyncio.TimeoutError:
                self.proc.kill()
                await self.proc.wait()


class Live:
    def __init__(self, loop, iso, info, config, driver, service):
        self.loop = loop
        self.iso = iso
        self.info = info
        self.config = config
        self.driver = driver
        self.service = service
        self.apps: list[App] = []

    def run(self, coro):
        return self.loop.run_until_complete(coro)

    async def launch(self, title: str, *, initial: str = "", canvas: bool = False) -> App:
        argv = [sys.executable, str(GTK_APP), "--title", title, "--initial", initial]
        if canvas:
            argv.append("--canvas")
        proc = await asyncio.create_subprocess_exec(
            *argv,
            env=self.info.env,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.PIPE,
        )
        window = await _wait_window(self.service, title)
        snapshot = await _wait_tree(self.service, window)
        app = App(proc=proc, window=window, snapshot=snapshot)
        self.apps.append(app)
        return app

    async def observe(self, app: App):
        app.snapshot = await self.service.observe(
            app.window.pid, app.window.window_id
        )
        return app.snapshot

    async def close(self) -> None:
        for app in self.apps:
            await app.close()
        await self.service.close()
        await self.iso.stop()

    def xdotool(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["xdotool", *args],
            env=self.info.env,
            capture_output=True,
            text=True,
            timeout=10,
        )

    def focus(self, window_id: int) -> int | None:
        result = self.xdotool("windowfocus", "--sync", str(window_id))
        if result.returncode != 0:
            return None
        return self.focused()

    def focused(self) -> int | None:
        result = self.xdotool("getwindowfocus")
        if result.returncode != 0:
            return None
        try:
            return int(result.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            return None

    def raise_window(self, window_id: int) -> None:
        self.xdotool("windowraise", "--sync", str(window_id))

    def pointer(self) -> tuple[int, int]:
        result = self.xdotool("getmouselocation", "--shell")
        if result.returncode != 0:
            return (-1, -1)
        values = {}
        for line in result.stdout.splitlines():
            if "=" in line:
                key, value = line.split("=", 1)
                values[key] = value
        try:
            return (int(values["X"]), int(values["Y"]))
        except (KeyError, ValueError):
            return (-1, -1)


async def _wait_window(service: ComputerUseService, title: str, timeout: float = 10.0):
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    while loop.time() < deadline:
        for window in await service.list_windows(title):
            if title.lower() in (window.title or "").lower():
                return window
        await asyncio.sleep(0.2)
    raise AssertionError(f"window {title!r} did not appear")


async def _wait_tree(service: ComputerUseService, window, timeout: float = 10.0):
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    last = None
    while loop.time() < deadline:
        last = await service.observe(window.pid, window.window_id)
        if any(e.role not in ("window", "frame") for e in last.elements):
            return last
        await asyncio.sleep(0.3)
    raise AssertionError(
        f"window {window.title!r} never exposed an AT-SPI tree: {last!r}"
    )


def _pick_display() -> str:
    for number in range(90, 130):
        if not Path(f"/tmp/.X11-unix/X{number}").exists() and not Path(
            f"/tmp/.X{number}-lock"
        ).exists():
            return f":{number}"
    raise RuntimeError("no free X display in :90-:129")


@pytest.fixture
def live(tmp_path):
    if os.environ.get("PARTNER_BOT_ACCEPTANCE") != "1":
        pytest.skip("set PARTNER_BOT_ACCEPTANCE=1 to run desktop acceptance tests")
    for binary in ("cua-driver", "Xvfb", "dbus-daemon", "xdotool"):
        if shutil.which(binary) is None:
            pytest.skip(f"{binary} is not installed")

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    display = _pick_display()
    iso = IsolatedDesktop(display=display, startup_timeout=15)
    try:
        info = loop.run_until_complete(iso.start())
    except Exception as exc:  # noqa: BLE001 - environment skip, not a code pass
        loop.close()
        asyncio.set_event_loop(None)
        pytest.skip(f"could not start isolated desktop: {exc}")

    config = ComputerUseConfig(
        display=display,
        driver_socket=info.socket,
        default_app_policy="allow",
        allow_foreground="never",
        audit_path=str(tmp_path / "audit.jsonl"),
        browser_enabled=False,
        browser_engine="none",
    )
    driver = CuaDriver(config, env=info.env)
    service = ComputerUseService(
        config,
        driver=driver,
        approvals=AllowAllApproval(),
        supervisor=DriverSupervisor(config, driver, env=info.env),
    )
    try:
        loop.run_until_complete(service.start())
    except Exception as exc:  # noqa: BLE001
        loop.run_until_complete(iso.stop())
        loop.close()
        asyncio.set_event_loop(None)
        pytest.skip(f"computer-use service did not start: {exc}")

    live = Live(loop, iso, info, config, driver, service)
    try:
        yield live
    finally:
        try:
            loop.run_until_complete(live.close())
        finally:
            loop.close()
            asyncio.set_event_loop(None)
