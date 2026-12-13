"""Data contracts for Linux computer use.

These models are intentionally independent of the driver. The driver adapter maps
cua-driver's structured content into them; the service, policy, verifier, audit,
and CLI only ever see these types.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class ActionStatus(StrEnum):
    VERIFIED = "verified"
    UNVERIFIED = "unverified"
    FAILED = "failed"


class Delivery(StrEnum):
    ELEMENT = "element"
    PIXEL = "pixel"
    BROWSER = "browser"
    FOREGROUND = "foreground"


class HealthStatus(StrEnum):
    READY = "ready"
    DEGRADED = "degraded"
    UNSUPPORTED = "unsupported"
    UNAVAILABLE = "unavailable"


class SessionKind(StrEnum):
    X11 = "x11"
    XWAYLAND = "xwayland"
    WAYLAND = "wayland"
    HEADLESS = "headless"
    UNKNOWN = "unknown"


class AppPolicy(StrEnum):
    ALLOW = "allow"
    ASK = "ask"
    DENY = "deny"


class ApprovalKind(StrEnum):
    APP = "app"
    FOREGROUND = "foreground"


@dataclass(frozen=True, slots=True)
class Frame:
    x: float
    y: float
    width: float
    height: float

    @classmethod
    def parse(cls, raw: Any) -> Frame | None:
        if raw is None:
            return None
        if isinstance(raw, dict):
            try:
                return cls(
                    x=float(raw.get("x", 0)),
                    y=float(raw.get("y", 0)),
                    width=float(raw.get("w", raw.get("width", 0))),
                    height=float(raw.get("h", raw.get("height", 0))),
                )
            except (TypeError, ValueError):
                return None
        if isinstance(raw, (list, tuple)) and len(raw) >= 4:
            try:
                return cls(*(float(v) for v in raw[:4]))
            except (TypeError, ValueError):
                return None
        return None

    def as_list(self) -> list[float]:
        return [self.x, self.y, self.width, self.height]


@dataclass(frozen=True, slots=True)
class Window:
    pid: int
    window_id: int
    title: str = ""
    app_name: str = ""
    bounds: Frame | None = None
    active: bool = False

    @classmethod
    def from_driver(cls, raw: dict[str, Any]) -> Window:
        pid = _int(raw.get("pid") or raw.get("process_id") or 0)
        window_id = _int(
            raw.get("window_id") or raw.get("windowId") or raw.get("id") or 0
        )
        return cls(
            pid=pid,
            window_id=window_id,
            title=str(
                raw.get("window_title") or raw.get("title") or raw.get("name") or ""
            ),
            app_name=str(
                raw.get("app_name") or raw.get("application") or raw.get("app") or ""
            ),
            bounds=Frame.parse(raw.get("bounds") or raw.get("frame")),
            active=bool(raw.get("active") or raw.get("is_active") or False),
        )


@dataclass(frozen=True, slots=True)
class Element:
    index: int
    token: str
    role: str = ""
    label: str = ""
    value: str | None = None
    enabled: bool = True
    selected: bool = False
    actions: tuple[str, ...] = ()
    frame: Frame | None = None

    @property
    def name(self) -> str:
        return self.label

    @classmethod
    def from_driver(cls, raw: dict[str, Any], fallback_index: int = 0) -> Element:
        actions = raw.get("actions") or raw.get("action_names") or ()
        if isinstance(actions, str):
            actions = (actions,)
        return cls(
            index=_int(raw.get("element_index", raw.get("index", fallback_index))),
            token=str(
                raw.get("element_token")
                or raw.get("token")
                or raw.get("element_id")
                or f"e{fallback_index}"
            ),
            role=str(raw.get("role") or raw.get("role_name") or ""),
            label=str(
                raw.get("label") or raw.get("name") or raw.get("text") or ""
            ),
            value=None if raw.get("value") is None else str(raw.get("value")),
            enabled=bool(raw.get("enabled", True)),
            selected=bool(raw.get("selected", False)),
            actions=tuple(str(a) for a in actions),
            frame=Frame.parse(raw.get("frame") or raw.get("bounds")),
        )

    def prompt_line(self, max_text: int = 120) -> str:
        bits = [f"[{self.index}] {self.role or '?'} {self.label!r}"]
        if self.value:
            bits.append(f"value={self.value[:max_text]!r}")
        if self.actions:
            bits.append("actions=" + ",".join(self.actions))
        if not self.enabled:
            bits.append("disabled")
            bits[-1] = "(disabled)"
        return " ".join(bits)


@dataclass(frozen=True, slots=True)
class Snapshot:
    pid: int
    window_id: int
    generation: int
    title: str = ""
    app_name: str = ""
    elements: tuple[Element, ...] = ()
    truncated: bool = False
    screenshot_path: str | None = None
    created_at: float = field(default_factory=time.monotonic)
    degraded: bool = False
    degraded_reason: str = ""

    def find(
        self,
        *,
        token: str | None = None,
        role: str | None = None,
        name: str | None = None,
    ) -> Element | None:
        role_l = role.lower() if role else None
        name_l = name.lower() if name else None
        for element in self.elements:
            if token is not None and element.token != token:
                continue
            if role_l is not None and element.role.lower() != role_l:
                continue
            if name_l is not None and name_l not in element.label.lower():
                continue
            return element
        return None

    def require(self, *, token: str | None = None, role: str | None = None, name: str | None = None) -> Element:
        element = self.find(token=token, role=role, name=name)
        if element is None:
            target = token or f"{role!r}/{name!r}"
            raise LookupError(f"element {target} not found in snapshot {self.generation}")
        return element

    def prompt_lines(self, limit: int = 200) -> list[str]:
        return [e.prompt_line() for e in self.elements[:limit]]


@dataclass(frozen=True, slots=True)
class Verification:
    status: ActionStatus
    detail: str = ""


@dataclass(frozen=True, slots=True)
class ActionResult:
    status: ActionStatus
    delivery: Delivery
    detail: str = ""
    generation: int = 0
    tool: str = ""
    postcondition: str | None = None

    @property
    def verified(self) -> bool:
        return self.status is ActionStatus.VERIFIED


@dataclass(frozen=True, slots=True)
class DoctorCheck:
    status: str
    name: str
    detail: str = ""


@dataclass(frozen=True, slots=True)
class DoctorReport:
    ok: bool
    output: str
    checks: tuple[DoctorCheck, ...] = ()
    version: str = ""

    def has_status(self, status: str) -> bool:
        return any(c.status == status for c in self.checks)


@dataclass(frozen=True, slots=True)
class SessionInfo:
    kind: SessionKind
    display: str | None = None
    wayland_display: str | None = None
    supported: bool = False
    reason: str = ""

    @property
    def is_wayland(self) -> bool:
        return self.kind is SessionKind.WAYLAND

    @property
    def is_x11(self) -> bool:
        return self.kind in (SessionKind.X11, SessionKind.XWAYLAND)


@dataclass(frozen=True, slots=True)
class Health:
    status: HealthStatus
    session: SessionInfo
    reasons: tuple[str, ...] = ()
    checks: tuple[DoctorCheck, ...] = ()
    driver_version: str = ""

    @property
    def ready(self) -> bool:
        return self.status is HealthStatus.READY


@dataclass(frozen=True, slots=True)
class ApprovalRequest:
    kind: ApprovalKind
    action: str
    app_name: str
    pid: int
    window_id: int
    reason: str = ""
    element: Element | None = None
    delivery: Delivery = Delivery.ELEMENT


@dataclass(frozen=True, slots=True)
class ApprovalDecision:
    approved: bool
    remember: bool = False
    reason: str = ""


@dataclass(frozen=True, slots=True)
class AuditRecord:
    action: str
    pid: int
    window_id: int
    app_name: str
    delivery: str
    status: str
    tool: str = ""
    element_role: str = ""
    element_name: str = ""
    element_value: str | None = None
    detail: str = ""
    postcondition: str | None = None
    session_id: str = ""


def _int(value: Any) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0
