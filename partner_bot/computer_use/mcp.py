"""Minimal MCP stdio client.

MCP's stdio transport is newline-delimited JSON-RPC 2.0. This client implements
only the methods Partner Bot needs: ``initialize``, ``tools/list`` and
``tools/call``. It deliberately owns no tool semantics; that lives in
``driver.py``.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import os
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable

from .errors import DriverUnavailable, McpError, McpTimeout

PROTOCOL_VERSION = "2024-11-05"
_MAX_MESSAGE_BYTES = 16 * 1024 * 1024


@dataclass(frozen=True, slots=True)
class ToolResult:
    tool: str
    data: Any = None
    text: str = ""
    images: tuple[str, ...] = ()
    raw: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_response(cls, tool: str, response: dict[str, Any]) -> ToolResult:
        content = response.get("content") or []
        texts: list[str] = []
        images: list[str] = []
        for block in content:
            if not isinstance(block, dict):
                continue
            kind = block.get("type")
            if kind == "text":
                texts.append(str(block.get("text", "")))
            elif kind == "image":
                data = block.get("data")
                if data:
                    images.append(str(data))

        text = "\n".join(t for t in texts if t)
        data = response.get("structuredContent", response.get("structured_content"))
        if data is None and texts:
            candidate = texts[0].strip()
            if candidate.startswith("{") or candidate.startswith("["):
                try:
                    data = json.loads(candidate)
                except json.JSONDecodeError:
                    data = None
        return cls(tool=tool, data=data, text=text, images=tuple(images), raw=response)


class McpToolError(McpError):
    """A tool returned ``isError: true`` or an MCP error response."""

    def __init__(self, tool: str, message: str, data: Any = None) -> None:
        self.tool = tool
        self.message = message
        self.data = data
        super().__init__(f"{tool}: {message}")


class McpStdioClient:
    def __init__(
        self,
        argv: list[str] | tuple[str, ...],
        *,
        env: dict[str, str] | None = None,
        cwd: str | None = None,
        request_timeout: float = 30.0,
        start_timeout: float = 30.0,
        stderr_sink: Callable[[str], None] | None = None,
        stderr_limit: int = 100,
    ) -> None:
        self.argv = list(argv)
        self.env = env
        self.cwd = cwd
        self.request_timeout = request_timeout
        self.start_timeout = start_timeout
        self.stderr_sink = stderr_sink
        self._stderr_tail: deque[str] = deque(maxlen=stderr_limit)
        self._proc: asyncio.subprocess.Process | None = None
        self._reader_task: asyncio.Task[None] | None = None
        self._stderr_task: asyncio.Task[None] | None = None
        self._pending: dict[int, asyncio.Future[Any]] = {}
        self._next_id = 0
        self._write_lock = asyncio.Lock()
        self._started = False
        self.server_info: dict[str, Any] = {}
        self.protocol_version: str = ""

    @property
    def stderr_tail(self) -> str:
        return "\n".join(self._stderr_tail)

    @property
    def pid(self) -> int | None:
        return self._proc.pid if self._proc is not None else None

    async def start(self) -> None:
        if self._started:
            return
        try:
            self._proc = await asyncio.create_subprocess_exec(
                *self.argv,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env=self.env,
                cwd=self.cwd,
                limit=_MAX_MESSAGE_BYTES,
            )
        except FileNotFoundError as exc:
            raise DriverUnavailable(
                f"driver command not found: {self.argv[0]!r}"
            ) from exc
        except OSError as exc:
            raise DriverUnavailable(f"could not start driver: {exc}") from exc

        self._reader_task = asyncio.create_task(
            self._read_stdout(), name="cua-driver-mcp-reader"
        )
        self._stderr_task = asyncio.create_task(
            self._read_stderr(), name="cua-driver-mcp-stderr"
        )
        self._started = True
        try:
            result = await self.request(
                "initialize",
                {
                    "protocolVersion": PROTOCOL_VERSION,
                    "capabilities": {},
                    "clientInfo": {"name": "partner-bot", "version": "0.1.0"},
                },
                timeout=self.start_timeout,
            )
            self.server_info = result if isinstance(result, dict) else {}
            self.protocol_version = str(
                self.server_info.get("protocolVersion", PROTOCOL_VERSION)
            )
            await self.notify("notifications/initialized", {})
        except BaseException:
            await self.close()
            raise

    async def request(
        self,
        method: str,
        params: dict[str, Any] | None = None,
        *,
        timeout: float | None = None,
    ) -> Any:
        self._ensure_running()
        self._next_id += 1
        request_id = self._next_id
        future: asyncio.Future[Any] = asyncio.get_running_loop().create_future()
        self._pending[request_id] = future
        message = {
            "jsonrpc": "2.0",
            "id": request_id,
            "method": method,
            "params": params or {},
        }
        try:
            await self._write(message)
        except BaseException:
            self._pending.pop(request_id, None)
            raise

        deadline = self.request_timeout if timeout is None else timeout
        try:
            return await asyncio.wait_for(future, timeout=deadline)
        except asyncio.TimeoutError as exc:
            self._pending.pop(request_id, None)
            raise McpTimeout(
                f"{method} timed out after {deadline:.1f}s"
            ) from exc

    async def notify(self, method: str, params: dict[str, Any] | None = None) -> None:
        self._ensure_running()
        await self._write(
            {"jsonrpc": "2.0", "method": method, "params": params or {}}
        )

    async def list_tools(self) -> list[dict[str, Any]]:
        result = await self.request("tools/list", {})
        tools = result.get("tools", []) if isinstance(result, dict) else []
        return [t for t in tools if isinstance(t, dict)]

    async def call_tool(
        self,
        name: str,
        arguments: dict[str, Any] | None = None,
        *,
        timeout: float | None = None,
    ) -> ToolResult:
        result = await self.request(
            "tools/call",
            {"name": name, "arguments": arguments or {}},
            timeout=timeout,
        )
        if not isinstance(result, dict):
            raise McpToolError(name, "tool returned a non-object result")
        if result.get("isError") or result.get("is_error"):
            raise McpToolError(name, _error_text(result), data=result)
        return ToolResult.from_response(name, result)

    async def close(self) -> None:
        self._started = False
        if self._proc is not None:
            with contextlib.suppress(ProcessLookupError):
                if self._proc.stdin is not None:
                    self._proc.stdin.close()
            with contextlib.suppress(asyncio.TimeoutError):
                await asyncio.wait_for(self._proc.wait(), timeout=2.0)
            if self._proc.returncode is None:
                with contextlib.suppress(ProcessLookupError):
                    self._proc.terminate()
                with contextlib.suppress(asyncio.TimeoutError):
                    await asyncio.wait_for(self._proc.wait(), timeout=2.0)
            if self._proc.returncode is None:
                with contextlib.suppress(ProcessLookupError):
                    self._proc.kill()
                with contextlib.suppress(asyncio.TimeoutError):
                    await asyncio.wait_for(self._proc.wait(), timeout=2.0)
        for task in (self._reader_task, self._stderr_task):
            if task is not None:
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await task
        self._fail_pending(DriverUnavailable("driver transport closed"))
        self._proc = None
        self._reader_task = None
        self._stderr_task = None

    def _ensure_running(self) -> None:
        if not self._started or self._proc is None:
            raise DriverUnavailable("driver transport is not running")
        if self._proc.returncode is not None:
            raise DriverUnavailable(
                "driver process exited with code "
                f"{self._proc.returncode}\n{self.stderr_tail}"
            )

    async def _write(self, message: dict[str, Any]) -> None:
        if self._proc is None or self._proc.stdin is None:
            raise DriverUnavailable("driver stdin is closed")
        payload = json.dumps(message, separators=(",", ":"), ensure_ascii=False)
        async with self._write_lock:
            try:
                self._proc.stdin.write(payload.encode("utf-8") + b"\n")
                await self._proc.stdin.drain()
            except (BrokenPipeError, ConnectionResetError) as exc:
                raise DriverUnavailable(
                    f"driver stdin closed: {exc}\n{self.stderr_tail}"
                ) from exc

    async def _read_stdout(self) -> None:
        assert self._proc is not None and self._proc.stdout is not None
        try:
            while True:
                line = await self._proc.stdout.readline()
                if not line:
                    break
                stripped = line.strip()
                if not stripped:
                    continue
                try:
                    message = json.loads(stripped)
                except json.JSONDecodeError:
                    # A non-JSON line on stdout is a driver bug, not a protocol
                    # message. Keep it for diagnostics instead of killing the
                    # session over a stray log line.
                    self._stderr_tail.append(
                        "stdout: " + stripped.decode("utf-8", "replace")[:500]
                    )
                    continue
                self._handle_message(message)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - transport must surface, not crash the loop
            self._fail_pending(DriverUnavailable(f"driver stdout failed: {exc}"))
        finally:
            code = self._proc.returncode if self._proc is not None else None
            if not self._started:
                self._fail_pending(DriverUnavailable("driver transport closed"))
            else:
                self._fail_pending(
                    DriverUnavailable(
                        f"driver process exited (code {code})\n{self.stderr_tail}"
                    )
                )

    async def _read_stderr(self) -> None:
        assert self._proc is not None and self._proc.stderr is not None
        try:
            while True:
                line = await self._proc.stderr.readline()
                if not line:
                    break
                text = line.decode("utf-8", "replace").rstrip()
                if not text:
                    continue
                self._stderr_tail.append(text)
                if self.stderr_sink is not None:
                    with contextlib.suppress(Exception):
                        self.stderr_sink(text)
        except asyncio.CancelledError:
            raise
        except Exception:
            return

    def _handle_message(self, message: Any) -> None:
        if not isinstance(message, dict):
            return
        if "id" in message and ("result" in message or "error" in message):
            request_id = message.get("id")
            future = self._pending.pop(request_id, None)
            if future is None or future.done():
                return
            if "error" in message:
                error = message.get("error") or {}
                future.set_exception(
                    McpToolError(
                        "mcp",
                        str(error.get("message", "MCP error")),
                        data=error,
                    )
                )
            else:
                future.set_result(message.get("result"))
            return
        # Server-initiated requests are not part of the surface Partner Bot
        # consumes. Ignore notifications silently; log requests for diagnosis.
        if "id" in message and "method" in message:
            self._stderr_tail.append(
                f"unhandled server request: {message.get('method')}"
            )

    def _fail_pending(self, exc: BaseException) -> None:
        for request_id, future in list(self._pending.items()):
            self._pending.pop(request_id, None)
            if not future.done():
                future.set_exception(exc)


def _error_text(response: dict[str, Any]) -> str:
    for block in response.get("content") or []:
        if isinstance(block, dict) and block.get("type") == "text":
            return str(block.get("text", "")) or "tool returned an error"
    structured = response.get("structuredContent") or response.get("structured_content")
    if structured:
        return json.dumps(structured, ensure_ascii=False)[:2000]
    return "tool returned an error"
