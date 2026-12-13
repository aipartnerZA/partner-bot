"""Driver supervision, health gating, and isolated displays.

Health is evidence-based: ``cua-driver doctor`` must show a working display and a
reachable AT-SPI bus. A missing bus is not "degraded until the first click"; it is
a hard stop, because every element action depends on it.
"""

from __future__ import annotations

import asyncio
import contextlib
import os
import shutil
import signal
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from .config import ComputerUseConfig
from .driver import CuaDriver
from .errors import (
    AtSpiUnavailable,
    DriverUnavailable,
    UnsupportedSession,
)
from .models import (
    DoctorCheck,
    DoctorReport,
    Health,
    HealthStatus,
    SessionInfo,
    SessionKind,
)


def detect_session(env: dict[str, str] | None = None) -> SessionInfo:
    env = dict(os.environ if env is None else env)
    display = env.get("DISPLAY") or None
    wayland = env.get("WAYLAND_DISPLAY") or None
    xdg = (env.get("XDG_SESSION_TYPE") or "").lower()

    if display and wayland:
        return SessionInfo(
            kind=SessionKind.XWAYLAND,
            display=display,
            wayland_display=wayland,
            supported=True,
            reason="Wayland session with XWayland",
        )
    if display:
        return SessionInfo(
            kind=SessionKind.X11,
            display=display,
            supported=True,
            reason="X11 display",
        )
    if wayland or xdg == "wayland":
        return SessionInfo(
            kind=SessionKind.WAYLAND,
            wayland_display=wayland,
            supported=False,
            reason=(
                "native Wayland has no per-window background input; "
                "use XWayland or an isolated X11 desktop"
            ),
        )
    return SessionInfo(
        kind=SessionKind.HEADLESS,
        supported=False,
        reason="no DISPLAY or WAYLAND_DISPLAY is set",
    )


class DriverSupervisor:
    def __init__(
        self,
        config: ComputerUseConfig,
        driver: CuaDriver,
        *,
        env: dict[str, str] | None = None,
    ) -> None:
        self.config = config
        self.driver = driver
        self._env = env

    def session(self) -> SessionInfo:
        return detect_session(self._env)

    async def doctor(self) -> DoctorReport:
        return await self.driver.doctor()

    async def health(self) -> Health:
        session = self.session()
        if not self.config.enabled:
            return Health(
                HealthStatus.UNSUPPORTED,
                session,
                reasons=("computer use is disabled",),
            )
        if session.kind is SessionKind.HEADLESS:
            return Health(
                HealthStatus.UNSUPPORTED,
                session,
                reasons=(session.reason or "headless session",),
            )
        if session.kind is SessionKind.WAYLAND and not self.config.enable_wayland:
            return Health(
                HealthStatus.UNSUPPORTED,
                session,
                reasons=(session.reason or "native Wayland is unsupported",),
            )

        try:
            report = await self.doctor()
        except DriverUnavailable as exc:
            return Health(
                HealthStatus.UNAVAILABLE,
                session,
                reasons=(str(exc),),
            )

        reasons: list[str] = []
        if not report.ok or report.has_status("fail"):
            reasons.extend(
                f"{c.name}: {c.detail}"
                for c in report.checks
                if c.status == "fail"
            )
            if not reasons:
                reasons.append("cua-driver doctor reported a failure")
            return Health(
                HealthStatus.UNAVAILABLE,
                session,
                reasons=tuple(reasons),
                checks=report.checks,
                driver_version=report.version,
            )

        atspi = _find_check(report.checks, "at-spi")
        if atspi is None:
            reasons.append("AT-SPI check missing from cua-driver doctor")
        elif atspi.status != "ok":
            return Health(
                HealthStatus.UNAVAILABLE,
                session,
                reasons=(f"AT-SPI: {atspi.detail or atspi.name}",),
                checks=report.checks,
                driver_version=report.version,
            )

        display = _find_check(report.checks, "display")
        if display is not None and display.status == "fail":
            return Health(
                HealthStatus.UNAVAILABLE,
                session,
                reasons=(f"display: {display.detail}",),
                checks=report.checks,
                driver_version=report.version,
            )
        if display is not None and display.status == "warn":
            # "no top-level windows" is normal on a fresh desktop and is not a
            # health failure. Auth/protocol warnings are.
            if not _benign_display_warning(display.detail):
                reasons.append(f"display: {display.detail}")

        if session.kind is SessionKind.WAYLAND:
            reasons.append("native Wayland input is experimental and compositor-limited")

        status = HealthStatus.DEGRADED if reasons else HealthStatus.READY
        return Health(
            status,
            session,
            reasons=tuple(reasons),
            checks=report.checks,
            driver_version=report.version,
        )

    async def ensure_ready(self) -> Health:
        health = await self.health()
        if health.status is HealthStatus.READY:
            return health
        if health.status is HealthStatus.DEGRADED:
            # Degraded means a known limitation, not a broken prerequisite. The
            # first action will surface the specific refusal if it matters.
            return health
        if health.status is HealthStatus.UNSUPPORTED:
            raise UnsupportedSession("; ".join(health.reasons) or "unsupported session")
        raise DriverUnavailable("; ".join(health.reasons) or "driver unavailable")

    async def restart(self) -> None:
        await self.driver.close()
        await self.driver.start()


@dataclass(frozen=True, slots=True)
class IsolatedDesktopInfo:
    display: str
    socket: str
    dbus_address: str
    env: dict[str, str] = field(default_factory=dict)
    xvfb_pid: int = 0
    dbus_pid: int = 0
    driver_pid: int = 0


class IsolatedDesktop:
    """A private Xvfb display, D-Bus session, and cua-driver daemon.

    The daemon gets its own socket so it cannot accidentally drive the user's real
    display. The target app must be launched with ``info.env`` so it shares the
    private AT-SPI bus.
    """

    def __init__(
        self,
        *,
        display: str = ":99",
        socket: str | None = None,
        size: str = "1920x1080x24",
        xvfb_command: str = "Xvfb",
        dbus_daemon_command: str = "dbus-daemon",
        driver_command: str = "cua-driver",
        startup_timeout: float = 10.0,
    ) -> None:
        self.display = display
        self.socket = socket
        self.size = size
        self.xvfb_command = xvfb_command
        self.dbus_daemon_command = dbus_daemon_command
        self.driver_command = driver_command
        self.startup_timeout = startup_timeout
        self._xvfb: asyncio.subprocess.Process | None = None
        self._driver: asyncio.subprocess.Process | None = None
        self._dbus_pid = 0
        self._info: IsolatedDesktopInfo | None = None

    @property
    def info(self) -> IsolatedDesktopInfo | None:
        return self._info

    async def start(self) -> IsolatedDesktopInfo:
        if self._info is not None:
            return self._info
        if shutil.which(self.xvfb_command) is None:
            raise DriverUnavailable(f"{self.xvfb_command} is not installed")
        if shutil.which(self.dbus_daemon_command) is None:
            raise DriverUnavailable(f"{self.dbus_daemon_command} is not installed")

        display_num = self.display.lstrip(":").split(".")[0]
        x_socket = Path(f"/tmp/.X11-unix/X{display_num}")
        try:
            self._xvfb = await asyncio.create_subprocess_exec(
                self.xvfb_command,
                self.display,
                "-screen",
                "0",
                self.size,
                "-nolisten",
                "tcp",
                "-ac",
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
            )
            await _wait_for_path(x_socket, self.startup_timeout, "Xvfb socket")

            session_env = dict(os.environ)
            session_env["DISPLAY"] = self.display
            dbus = await asyncio.create_subprocess_exec(
                self.dbus_daemon_command,
                "--session",
                "--fork",
                "--print-address=1",
                "--print-pid=1",
                env=session_env,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            out, err = await asyncio.wait_for(dbus.communicate(), timeout=5.0)
            if dbus.returncode != 0:
                raise DriverUnavailable(
                    f"dbus-daemon failed: {err.decode('utf-8', 'replace').strip()}"
                )
            lines = [line.strip() for line in out.decode().splitlines() if line.strip()]
            address = next((line for line in lines if line.startswith("unix:")), "")
            pid_line = next((line for line in lines if line.isdigit()), "0")
            if not address:
                raise DriverUnavailable("dbus-daemon did not print a session address")
            self._dbus_pid = int(pid_line)

            socket = self.socket or _default_socket(display_num)
            env = session_env
            env["DBUS_SESSION_BUS_ADDRESS"] = address
            env.setdefault("NO_AT_BRIDGE", "0")
            env.setdefault("GTK_A11Y", "atspi")
            env.setdefault("QT_ACCESSIBILITY", "1")
            env.setdefault("GDK_BACKEND", "x11")
            # GTK/Qt apps only start their AT-SPI bridge after the accessibility
            # bus has been activated. cua-driver sets org.a11y.Status, but on a
            # fresh private session the bus service may not have been started
            # yet when the driver does it. Activate it explicitly and export the
            # resolved address to every child.
            atspi_address = await _activate_atspi(env)
            if atspi_address:
                env["AT_SPI_BUS_ADDRESS"] = atspi_address
                env["ACCESSIBILITY_ENABLED"] = "1"
            self._driver = await asyncio.create_subprocess_exec(
                self.driver_command,
                "serve",
                "--socket",
                socket,
                env=env,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.PIPE,
            )
            await _wait_for_path(Path(socket), self.startup_timeout, "driver socket")
            await _wait_for_daemon(
                self.driver_command, socket, env, self.startup_timeout
            )
            self._info = IsolatedDesktopInfo(
                display=self.display,
                socket=socket,
                dbus_address=address,
                env=env,
                xvfb_pid=self._xvfb.pid or 0,
                dbus_pid=self._dbus_pid,
                driver_pid=self._driver.pid or 0,
            )
            return self._info
        except BaseException:
            await self.stop()
            raise

    async def stop(self) -> None:
        await _terminate(self._driver)
        self._driver = None
        if self._dbus_pid:
            with contextlib.suppress(ProcessLookupError):
                os.kill(self._dbus_pid, signal.SIGTERM)
            self._dbus_pid = 0
        await _terminate(self._xvfb)
        self._xvfb = None
        if self._info is not None:
            Path(self._info.socket).unlink(missing_ok=True)
        elif self.socket:
            Path(self.socket).unlink(missing_ok=True)
        self._info = None


def _find_check(checks: tuple[DoctorCheck, ...], needle: str) -> DoctorCheck | None:
    needle = needle.lower()
    return next((c for c in checks if needle in c.name.lower()), None)


def _benign_display_warning(detail: str) -> bool:
    low = (detail or "").lower()
    return "no top-level windows" in low or "no windows" in low


async def _activate_atspi(env: dict[str, str]) -> str:
    """Ask the session bus to activate org.a11y.Bus and return its address."""

    dbus_send = shutil.which("dbus-send")
    if dbus_send is None:
        return ""
    try:
        proc = await asyncio.create_subprocess_exec(
            dbus_send,
            "--session",
            "--print-reply",
            "--dest=org.a11y.Bus",
            "/org/a11y/bus",
            "org.a11y.Bus.GetAddress",
            env=env,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        out, _ = await asyncio.wait_for(proc.communicate(), timeout=5.0)
    except (OSError, asyncio.TimeoutError):
        return ""
    if proc.returncode != 0:
        return ""
    text = out.decode("utf-8", "replace")
    for token in text.split():
        cleaned = token.strip('"')
        if cleaned.startswith("unix:path=") or cleaned.startswith("unix:abstract="):
            return cleaned
    return ""


async def _wait_for_path(path: Path, timeout: float, label: str) -> None:
    deadline = asyncio.get_running_loop().time() + timeout
    while asyncio.get_running_loop().time() < deadline:
        if path.exists():
            return
        await asyncio.sleep(0.05)
    raise DriverUnavailable(f"timed out waiting for {label} at {path}")


def _default_socket(display_num: str) -> str:
    # Unique per isolated desktop. A fixed path can be left behind by a crashed
    # daemon, and cua-driver mcp will then connect to a socket nobody is serving.
    suffix = uuid.uuid4().hex[:8]
    return f"/tmp/cua-driver-{os.getuid()}-{display_num}-{suffix}.sock"


async def _wait_for_daemon(
    command: str, socket: str, env: dict[str, str], timeout: float
) -> None:
    deadline = asyncio.get_running_loop().time() + timeout
    while asyncio.get_running_loop().time() < deadline:
        try:
            proc = await asyncio.create_subprocess_exec(
                command,
                "status",
                "--socket",
                socket,
                env=env,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
            )
            code = await proc.wait()
            if code == 0:
                return
        except OSError:
            pass
        await asyncio.sleep(0.1)
    raise DriverUnavailable(f"daemon did not become ready on {socket}")


async def _terminate(proc: asyncio.subprocess.Process | None) -> None:
    if proc is None:
        return
    if proc.returncode is None:
        with contextlib.suppress(ProcessLookupError):
            proc.terminate()
        with contextlib.suppress(asyncio.TimeoutError):
            await asyncio.wait_for(proc.wait(), timeout=2.0)
    if proc.returncode is None:
        with contextlib.suppress(ProcessLookupError):
            proc.kill()
        with contextlib.suppress(asyncio.TimeoutError):
            await asyncio.wait_for(proc.wait(), timeout=2.0)
