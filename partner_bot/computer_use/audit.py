"""Append-only JSONL audit log.

Audit records never contain typed text, clipboard contents, or screenshots. Password
values are redacted before they reach this module; this module also redacts by role
as a second line of defence.
"""

from __future__ import annotations

import asyncio
import json
import os
import time
from pathlib import Path

from .models import AuditRecord, Element

_REDACTED = "[redacted]"
_SECRET_ROLES = ("password", "passwd", "secret", "token", "api key")


class AuditLog:
    def __init__(
        self,
        path: str | os.PathLike[str],
        *,
        enabled: bool = True,
        session_id: str = "",
    ) -> None:
        self.path = Path(os.path.expanduser(str(path)))
        self.enabled = enabled
        self.session_id = session_id
        self._lock = asyncio.Lock()
        self._fd: int | None = None
        self.last_error: str | None = None

    async def open(self) -> None:
        if not self.enabled or self._fd is not None:
            return
        try:
            parent = self.path.parent
            parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            try:
                os.chmod(parent, 0o700)
            except OSError:
                pass
            self._fd = os.open(
                self.path,
                os.O_APPEND | os.O_CREAT | os.O_WRONLY,
                0o600,
            )
        except OSError as exc:
            # Audit failure is a health warning, never an action blocker.
            self.last_error = f"could not open audit log: {exc}"
            self._fd = None

    async def close(self) -> None:
        if self._fd is not None:
            os.close(self._fd)
            self._fd = None

    async def record(self, record: AuditRecord) -> None:
        if not self.enabled:
            return
        if self._fd is None:
            await self.open()
        payload = {
            "ts": _iso_now(),
            "session": record.session_id or self.session_id,
            "action": record.action,
            "pid": record.pid,
            "window_id": record.window_id,
            "app": record.app_name,
            "element": {
                "role": record.element_role,
                "name": record.element_name,
                "value": _redact_value(record.element_role, record.element_value),
            },
            "delivery": record.delivery,
            "status": record.status,
            "tool": record.tool,
            "detail": record.detail,
            "postcondition": record.postcondition,
        }
        line = json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n"
        async with self._lock:
            if self._fd is None:
                return
            try:
                os.write(self._fd, line.encode("utf-8"))
            except OSError as exc:
                self.last_error = f"could not write audit log: {exc}"

    async def record_action(
        self,
        *,
        action: str,
        pid: int,
        window_id: int,
        app_name: str,
        delivery: str,
        status: str,
        tool: str = "",
        element: Element | None = None,
        detail: str = "",
        postcondition: str | None = None,
    ) -> None:
        await self.record(
            AuditRecord(
                action=action,
                pid=pid,
                window_id=window_id,
                app_name=app_name,
                delivery=delivery,
                status=status,
                tool=tool,
                element_role=element.role if element else "",
                element_name=element.label if element else "",
                element_value=element.value if element else None,
                detail=detail,
                postcondition=postcondition,
                session_id=self.session_id,
            )
        )

    def read_lines(self) -> list[dict]:
        if not self.path.exists():
            return []
        lines = self.path.read_text(encoding="utf-8").splitlines()
        return [json.loads(line) for line in lines if line.strip()]


def _redact_value(role: str, value: str | None) -> str | None:
    if value is None:
        return None
    low = (role or "").lower()
    if any(word in low for word in _SECRET_ROLES):
        return _REDACTED
    return value


def _iso_now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime()) + (
        f".{int((time.time() % 1) * 1000):03d}Z"
    )
