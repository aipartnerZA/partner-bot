from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import pytest

from partner_bot.computer_use.errors import DriverUnavailable, McpTimeout
from partner_bot.computer_use.mcp import McpStdioClient, McpToolError

FAKE = Path(__file__).with_name("fake_mcp_server.py")


def client(timeout: float = 5.0) -> McpStdioClient:
    return McpStdioClient([sys.executable, str(FAKE)], request_timeout=timeout)


def test_handshake_and_tool_call():
    async def run():
        mcp = client()
        await mcp.start()
        try:
            tools = await mcp.list_tools()
            assert "get_window_state" in {t["name"] for t in tools}
            result = await mcp.call_tool("list_windows")
            assert result.data["windows"][0]["title"] == "Fake Editor"
            assert result.text
        finally:
            await mcp.close()

    asyncio.run(run())


def test_tool_error_is_typed():
    async def run():
        mcp = client()
        await mcp.start()
        try:
            with pytest.raises(McpToolError):
                await mcp.call_tool("unknown_tool")
        finally:
            await mcp.close()

    asyncio.run(run())


def test_crash_fails_pending_request():
    async def run():
        mcp = client()
        await mcp.start()
        try:
            with pytest.raises(DriverUnavailable):
                await mcp.call_tool("__crash__")
        finally:
            await mcp.close()

    asyncio.run(run())


def test_timeout_is_typed():
    async def run():
        mcp = client(timeout=0.15)
        await mcp.start()
        try:
            with pytest.raises(McpTimeout):
                await mcp.call_tool("__sleep__", {"seconds": 1.0})
        finally:
            await mcp.close()

    asyncio.run(run())
