from __future__ import annotations

import asyncio
import os
import stat

from partner_bot.computer_use.audit import AuditLog
from partner_bot.computer_use.models import Element


def test_record_and_redact(tmp_path):
    path = tmp_path / "audit.jsonl"
    log = AuditLog(path, session_id="s-test")

    async def run():
        await log.open()
        await log.record_action(
            action="set_value",
            pid=1,
            window_id=2,
            app_name="editor",
            delivery="element",
            status="verified",
            tool="set_value",
            element=Element(index=0, token="e0", role="password text", label="Password", value="hunter2"),
            detail="ok",
        )
        await log.record_action(
            action="click",
            pid=1,
            window_id=2,
            app_name="editor",
            delivery="element",
            status="verified",
            tool="click",
            element=Element(index=1, token="e1", role="button", label="Save", value="not-secret"),
        )
        await log.close()

    asyncio.run(run())
    lines = log.read_lines()
    assert len(lines) == 2
    assert lines[0]["element"]["value"] == "[redacted]"
    assert lines[1]["element"]["value"] == "not-secret"
    assert lines[0]["session"] == "s-test"
    text = path.read_text()
    assert "hunter2" not in text
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o600


def test_disabled_log_writes_nothing(tmp_path):
    path = tmp_path / "audit.jsonl"
    log = AuditLog(path, enabled=False)

    async def run():
        await log.record_action(
            action="click",
            pid=1,
            window_id=2,
            app_name="editor",
            delivery="element",
            status="verified",
        )
        await log.close()

    asyncio.run(run())
    assert not path.exists()
