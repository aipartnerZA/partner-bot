"""cua-driver adapter.

The driver is treated as a narrow executor. This module owns:
- starting/stopping ``cua-driver mcp``;
- mapping tool results into Partner Bot's data contracts;
- turning driver error text into the error taxonomy;
- running ``cua-driver doctor`` for the health gate.

It does not decide whether an action is allowed, nor whether it worked. Those are
the policy and verifier layers.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
from typing import Any, Callable

from .config import ComputerUseConfig
from .errors import (
    AtSpiUnavailable,
    DriverError,
    DriverUnavailable,
    McpError,
    McpTimeout,
    StaleSnapshot,
    classify_driver_error,
)
from .mcp import McpStdioClient, McpToolError, ToolResult
from .models import (
    DoctorCheck,
    DoctorReport,
    Element,
    Frame,
    Snapshot,
    Window,
)


class CuaDriver:
    def __init__(
        self,
        config: ComputerUseConfig,
        *,
        env: dict[str, str] | None = None,
        client_factory: Callable[..., McpStdioClient] | None = None,
        stderr_sink: Callable[[str], None] | None = None,
        doctor_runner: Callable[[], Any] | None = None,
    ) -> None:
        self.config = config
        self._env_override = env
        self._client_factory = client_factory or McpStdioClient
        self._stderr_sink = stderr_sink
        self._doctor_runner = doctor_runner
        self._client: McpStdioClient | None = None
        self._generation = 0
        self._started = False

    @property
    def client(self) -> McpStdioClient | None:
        return self._client

    @property
    def argv(self) -> list[str]:
        argv = [self.config.driver_command, *self.config.driver_args]
        if self.config.driver_socket and "--socket" not in argv:
            argv.extend(["--socket", self.config.driver_socket])
        return argv

    @property
    def env(self) -> dict[str, str]:
        env = dict(os.environ if self._env_override is None else self._env_override)
        if self.config.display:
            env["DISPLAY"] = self.config.display
        if self.config.enable_wayland:
            env["CUA_DRIVER_RS_ENABLE_WAYLAND"] = "1"
        return env

    async def start(self) -> None:
        if self._started:
            return
        client = self._client_factory(
            self.argv,
            env=self.env,
            stderr_sink=self._stderr_sink,
            request_timeout=max(10.0, self.config.action_timeout_ms / 1000),
        )
        await client.start()
        self._client = client
        self._started = True

    async def close(self) -> None:
        if self._client is not None:
            await self._client.close()
        self._client = None
        self._started = False

    async def list_tools(self) -> list[dict[str, Any]]:
        client = self._require_client()
        return await client.list_tools()

    async def call(
        self,
        tool: str,
        arguments: dict[str, Any] | None = None,
        *,
        timeout: float | None = None,
    ) -> ToolResult:
        client = self._require_client()
        try:
            return await client.call_tool(tool, arguments or {}, timeout=timeout)
        except McpToolError as exc:
            raise classify_driver_error(tool, exc.message) from exc
        except McpTimeout:
            raise
        except McpError:
            raise
        except Exception as exc:  # noqa: BLE001 - transport boundary
            raise DriverUnavailable(f"{tool}: {exc}") from exc

    async def list_windows(self, query: str | None = None) -> list[Window]:
        # cua-driver accepts app / on_screen_only / pid, not a free-text query.
        # Filtering is our job so the CLI and agent see the same semantics across
        # driver versions.
        result = await self.call("list_windows", {})
        windows = _parse_windows(result)
        if not query:
            return windows
        needle = query.lower()
        return [
            w
            for w in windows
            if needle in (w.title or "").lower() or needle in (w.app_name or "").lower()
        ]

    async def list_apps(self) -> list[dict[str, Any]]:
        result = await self.call("list_apps", {})
        data = result.data
        if isinstance(data, dict):
            data = data.get("apps") or data.get("items") or []
        if isinstance(data, list):
            return [item for item in data if isinstance(item, dict)]
        return []

    async def launch_app(
        self,
        name: str,
        *,
        arguments: list[str] | None = None,
        urls: list[str] | None = None,
    ) -> ToolResult:
        args: dict[str, Any] = {"name": name}
        if arguments:
            args["additional_arguments"] = arguments
        if urls:
            args["urls"] = urls
        return await self.call(
            "launch_app",
            args,
            timeout=max(5.0, self.config.launch_timeout_ms / 1000),
        )

    async def get_window_state(
        self,
        pid: int,
        window_id: int,
        *,
        query: str | None = None,
        screenshot: bool = False,
        max_depth: int | None = None,
        timeout_ms: int = 3000,
        screenshot_out_file: str | None = None,
    ) -> Snapshot:
        args: dict[str, Any] = {
            "pid": pid,
            "window_id": window_id,
            "tree_format": "elements",
            "include_screenshot": bool(screenshot),
            "timeout_ms": int(timeout_ms),
        }
        if query:
            args["query"] = query
        if max_depth is not None:
            args["max_depth"] = int(max_depth)
        if screenshot_out_file:
            args["screenshot_out_file"] = screenshot_out_file
        result = await self.call(
            "get_window_state",
            args,
            timeout=max(10.0, timeout_ms / 1000 + 5),
        )
        self._generation += 1
        return _parse_snapshot(
            result,
            pid=pid,
            window_id=window_id,
            generation=self._generation,
            screenshot=screenshot,
        )

    async def click(
        self,
        pid: int,
        window_id: int,
        *,
        element_token: str | None = None,
        x: float | None = None,
        y: float | None = None,
        delivery_mode: str = "background",
        count: int = 1,
    ) -> ToolResult:
        args: dict[str, Any] = {
            "pid": pid,
            "window_id": window_id,
            "delivery_mode": delivery_mode,
        }
        if element_token is not None:
            args["element_token"] = element_token
        if x is not None and y is not None:
            args["x"] = x
            args["y"] = y
        if count != 1:
            args["count"] = count
        return await self.call("click", args)

    async def set_value(
        self,
        pid: int,
        window_id: int,
        element_token: str,
        value: str,
        *,
        delivery_mode: str = "background",
    ) -> ToolResult:
        return await self.call(
            "set_value",
            {
                "pid": pid,
                "window_id": window_id,
                "element_token": element_token,
                "value": value,
                "delivery_mode": delivery_mode,
            },
        )

    async def type_text(
        self,
        pid: int,
        window_id: int,
        *,
        text: str,
        element_token: str | None = None,
        x: float | None = None,
        y: float | None = None,
        delivery_mode: str = "background",
    ) -> ToolResult:
        args: dict[str, Any] = {
            "pid": pid,
            "window_id": window_id,
            "text": text,
            "delivery_mode": delivery_mode,
        }
        if element_token is not None:
            args["element_token"] = element_token
        if x is not None and y is not None:
            args["x"] = x
            args["y"] = y
        return await self.call("type_text", args)

    async def press_key(
        self,
        pid: int,
        window_id: int,
        key: str,
        *,
        element_token: str | None = None,
        modifiers: list[str] | None = None,
        delivery_mode: str = "background",
    ) -> ToolResult:
        args: dict[str, Any] = {
            "pid": pid,
            "window_id": window_id,
            "key": key,
            "delivery_mode": delivery_mode,
        }
        if element_token is not None:
            args["element_token"] = element_token
        if modifiers:
            args["modifiers"] = modifiers
        return await self.call("press_key", args)

    async def scroll(
        self,
        pid: int,
        window_id: int,
        *,
        direction: str,
        amount: int = 3,
        element_token: str | None = None,
        x: float | None = None,
        y: float | None = None,
    ) -> ToolResult:
        args: dict[str, Any] = {
            "pid": pid,
            "window_id": window_id,
            "direction": direction,
            "amount": amount,
        }
        if element_token is not None:
            args["element_token"] = element_token
        if x is not None and y is not None:
            args["x"] = x
            args["y"] = y
        return await self.call("scroll", args)

    async def doctor(self, timeout_s: float = 15.0) -> DoctorReport:
        if self._doctor_runner is not None:
            result = self._doctor_runner()
            if asyncio.iscoroutine(result):
                result = await result
            return result

        argv = [self.config.driver_command, "doctor"]
        try:
            proc = await asyncio.create_subprocess_exec(
                *argv,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
                env=self.env,
            )
        except FileNotFoundError as exc:
            raise DriverUnavailable(
                f"driver command not found: {self.config.driver_command!r}"
            ) from exc
        try:
            output_bytes, _ = await asyncio.wait_for(
                proc.communicate(), timeout=timeout_s
            )
        except asyncio.TimeoutError:
            proc.kill()
            await proc.wait()
            raise DriverUnavailable(f"cua-driver doctor timed out after {timeout_s}s")
        output = output_bytes.decode("utf-8", "replace")
        checks = _parse_doctor(output)
        version_match = re.search(r"cua-driver\s+([0-9][^\s]*)", output)
        version = version_match.group(1) if version_match else ""
        return DoctorReport(
            ok=proc.returncode == 0 and not any(c.status == "fail" for c in checks),
            output=output,
            checks=tuple(checks),
            version=version,
        )

    async def health_report(self) -> ToolResult:
        return await self.call("health_report", {})

    def _require_client(self) -> McpStdioClient:
        if self._client is None or not self._started:
            raise DriverUnavailable("driver is not started")
        return self._client


def _parse_windows(result: ToolResult) -> list[Window]:
    data = result.data
    if isinstance(data, dict):
        for key in ("windows", "items", "results"):
            if isinstance(data.get(key), list):
                data = data[key]
                break
    if isinstance(data, list):
        return [Window.from_driver(w) for w in data if isinstance(w, dict)]
    if result.text:
        try:
            parsed = json.loads(result.text)
        except json.JSONDecodeError:
            parsed = None
        if isinstance(parsed, dict):
            for key in ("windows", "items", "results"):
                if isinstance(parsed.get(key), list):
                    return [
                        Window.from_driver(w)
                        for w in parsed[key]
                        if isinstance(w, dict)
                    ]
        if isinstance(parsed, list):
            return [Window.from_driver(w) for w in parsed if isinstance(w, dict)]
    return []


def _parse_snapshot(
    result: ToolResult,
    *,
    pid: int,
    window_id: int,
    generation: int,
    screenshot: bool,
) -> Snapshot:
    data = result.data
    elements_raw: Any = None
    title = ""
    app_name = ""
    truncated = False
    screenshot_path = None
    degraded = False
    degraded_reason = ""

    if isinstance(data, dict):
        elements_raw = data.get("elements")
        if elements_raw is None and isinstance(data.get("tree"), dict):
            elements_raw = data["tree"].get("elements")
            title = str(data["tree"].get("window_title") or data["tree"].get("title") or "")
        title = str(
            data.get("window_title")
            or data.get("title")
            or title
            or ""
        )
        app_name = str(data.get("app_name") or data.get("application") or "")
        truncated = bool(
            data.get("truncated")
            or data.get("elements_truncated")
            or data.get("elements_complete") is False
        )
        degraded = bool(data.get("degraded"))
        degraded_reason = str(data.get("degraded_reason") or "")
        screenshot_path = data.get("screenshot_file_path") or data.get("screenshot_path")
        if elements_raw is None:
            markdown = data.get("tree_markdown") or data.get("markdown")
            if isinstance(markdown, str):
                elements_raw = _parse_markdown_elements(markdown)
    elif isinstance(data, list):
        elements_raw = data

    elements: list[Element] = []
    if isinstance(elements_raw, list):
        for i, raw in enumerate(elements_raw):
            if isinstance(raw, dict):
                elements.append(Element.from_driver(raw, fallback_index=i))

    # cua-driver returns actionable elements in ``elements`` and non-actionable
    # labels/text in ``observations``. The latter is where GTK labels and other
    # read-only state live; include it so text postconditions can see it.
    observations_raw = data.get("observations") if isinstance(data, dict) else None
    if isinstance(observations_raw, list):
        offset = len(elements)
        for i, raw in enumerate(observations_raw):
            if not isinstance(raw, dict):
                continue
            item = dict(raw)
            item.setdefault("element_token", f"obs:{i}")
            item.setdefault("element_index", offset + i)
            item.setdefault("enabled", True)
            elements.append(Element.from_driver(item, fallback_index=offset + i))

    if not elements and result.text:
        # Some driver paths return only the Markdown tree in text content.
        elements = _parse_markdown_elements(result.text)
        truncated = truncated or "truncated" in result.text.lower()

    if screenshot and screenshot_path is None and result.images:
        # The caller asked for an image but the driver embedded it. We do not
        # write image bytes here; the path is the contract. Mark that an image
        # exists without pretending it is a file.
        screenshot_path = None

    return Snapshot(
        pid=pid,
        window_id=window_id,
        generation=generation,
        title=title,
        app_name=app_name,
        elements=tuple(elements),
        truncated=truncated,
        screenshot_path=str(screenshot_path) if screenshot_path else None,
        degraded=degraded,
        degraded_reason=degraded_reason,
    )


_ELEMENT_LINE = re.compile(r"^\s*\[(?:element_index\s+)?(\d+)\]\s*(.*)$")


def _parse_markdown_elements(markdown: str) -> list[dict[str, Any]]:
    """Best-effort parser for the driver's compact Markdown fallback.

    Structured ``tree_format: "elements"`` is the contract. This parser exists so
    the adapter still produces something useful if an older driver ignores that
    flag. It deliberately drops lines it cannot understand rather than guessing.
    """

    parsed: list[dict[str, Any]] = []
    for line in markdown.splitlines():
        match = _ELEMENT_LINE.match(line)
        if not match:
            continue
        index = int(match.group(1))
        rest = match.group(2).strip()
        token = f"e{index}"
        token_match = re.search(r"(?:element_token|token)[=:]\s*['\"]?([\w.-]+)", rest)
        if token_match:
            token = token_match.group(1)
        quoted = re.search(r"['\"]([^'\"]*)['\"]", rest)
        label = quoted.group(1) if quoted else ""
        role_part = rest[: quoted.start()] if quoted else rest
        role = role_part.strip().split("  ")[0].strip()
        value_match = re.search(r"value[=:]\s*['\"]([^'\"]*)['\"]", rest)
        parsed.append(
            {
                "element_index": index,
                "element_token": token,
                "role": role,
                "label": label,
                "value": value_match.group(1) if value_match else None,
                "actions": [],
            }
        )
    return parsed


def _parse_doctor(output: str) -> list[DoctorCheck]:
    checks: list[DoctorCheck] = []
    pattern = re.compile(r"^\[(ok|warn|fail)\s*\]\s*([^:]+):?\s*(.*)$")
    for line in output.splitlines():
        match = pattern.match(line.strip())
        if match:
            checks.append(
                DoctorCheck(
                    status=match.group(1),
                    name=match.group(2).strip(),
                    detail=match.group(3).strip(),
                )
            )
    return checks
