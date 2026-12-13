"""Policy and approvals.

The policy layer is the only place that decides whether an app or a delivery mode
is allowed. Prompt text cannot grant itself an app; a denied app stays denied even
if the model asks nicely.
"""

from __future__ import annotations

import asyncio
import contextlib
import time
from collections import deque
from typing import AsyncIterator, Protocol

from .config import ComputerUseConfig
from .errors import AppDenied, ForegroundApprovalRequired, PolicyError
from .models import (
    ApprovalDecision,
    ApprovalKind,
    ApprovalRequest,
    AppPolicy,
    Delivery,
    Element,
)


class ApprovalProvider(Protocol):
    async def request(self, request: ApprovalRequest) -> ApprovalDecision: ...


class DenyAllApproval:
    async def request(self, request: ApprovalRequest) -> ApprovalDecision:
        return ApprovalDecision(False, reason="approval provider denied all requests")


class AllowAllApproval:
    async def request(self, request: ApprovalRequest) -> ApprovalDecision:
        return ApprovalDecision(True, remember=False)


class ScriptedApproval:
    """Deterministic provider for tests and scripted demos."""

    def __init__(self, decisions: list[ApprovalDecision] | None = None) -> None:
        self.decisions = list(decisions or [])
        self.requests: list[ApprovalRequest] = []

    async def request(self, request: ApprovalRequest) -> ApprovalDecision:
        self.requests.append(request)
        if self.decisions:
            return self.decisions.pop(0)
        return ApprovalDecision(False, reason="no scripted decision")


class InputLease:
    """One desktop writer at a time.

    The lease is advisory inside this process. It is not a kernel lock; two
    Partner Bot processes on the same display still need the isolated-display
    mode or an external supervisor.
    """

    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self._owner: str | None = None
        self._waiters = 0

    @property
    def owner(self) -> str | None:
        return self._owner

    @property
    def busy(self) -> bool:
        return self._lock.locked()

    @contextlib.asynccontextmanager
    async def hold(self, owner: str, *, timeout: float = 5.0) -> AsyncIterator[None]:
        self._waiters += 1
        try:
            await asyncio.wait_for(self._lock.acquire(), timeout=timeout)
        except asyncio.TimeoutError as exc:
            raise PolicyError(
                f"desktop input lease is busy with {self._owner!r}; "
                "serialize the task or use an isolated display"
            ) from exc
        finally:
            self._waiters -= 1
        self._owner = owner
        try:
            yield
        finally:
            self._owner = None
            self._lock.release()


class ActionPolicy:
    def __init__(
        self,
        config: ComputerUseConfig,
        *,
        approvals: ApprovalProvider | None = None,
        clock=time.monotonic,
    ) -> None:
        self.config = config
        self.approvals = approvals or DenyAllApproval()
        self._clock = clock
        self._approved_apps: set[str] = set()
        self._foreground_times: deque[float] = deque()
        self.lease = InputLease()

    def app_decision(self, app_name: str) -> AppPolicy:
        app = (app_name or "").strip().lower()
        if not app:
            return _policy(self.config.default_app_policy)
        if any(pattern.lower() in app for pattern in self.config.denied_apps if pattern):
            return AppPolicy.DENY
        if any(pattern.lower() in app for pattern in self.config.allowed_apps if pattern):
            return AppPolicy.ALLOW
        if app in self._approved_apps:
            return AppPolicy.ALLOW
        return _policy(self.config.default_app_policy)

    async def authorize(
        self,
        *,
        action: str,
        app_name: str,
        pid: int,
        window_id: int,
        delivery: Delivery,
        element: Element | None = None,
        reason: str = "",
    ) -> None:
        if not self.config.enabled:
            raise PolicyError("computer use is disabled")

        decision = self.app_decision(app_name)
        if decision is AppPolicy.DENY:
            raise AppDenied(app_name, "application is on the deny list")
        if decision is AppPolicy.ASK:
            approved = await self._ask(
                ApprovalRequest(
                    kind=ApprovalKind.APP,
                    action=action,
                    app_name=app_name,
                    pid=pid,
                    window_id=window_id,
                    reason=reason or "application is not on the allow list",
                    element=element,
                    delivery=delivery,
                )
            )
            if not approved:
                raise AppDenied(app_name, "user declined application access")
            self._approved_apps.add((app_name or "").lower())

        if delivery is Delivery.FOREGROUND:
            await self._authorize_foreground(
                action=action,
                app_name=app_name,
                pid=pid,
                window_id=window_id,
                element=element,
                reason=reason,
            )

    async def _authorize_foreground(
        self,
        *,
        action: str,
        app_name: str,
        pid: int,
        window_id: int,
        element: Element | None,
        reason: str,
    ) -> None:
        request = ApprovalRequest(
            kind=ApprovalKind.FOREGROUND,
            action=action,
            app_name=app_name,
            pid=pid,
            window_id=window_id,
            reason=reason or "background delivery did not land",
            element=element,
            delivery=Delivery.FOREGROUND,
        )
        mode = self.config.allow_foreground
        if mode == "never":
            raise ForegroundApprovalRequired(request)
        if mode == "ask":
            self._prune_foreground()
            if len(self._foreground_times) >= self.config.foreground_rate_limit:
                raise PolicyError(
                    "foreground escalation rate limit reached; "
                    "use an isolated display or wait"
                )
            if not await self._ask(request):
                raise ForegroundApprovalRequired(request)
            self._foreground_times.append(self._clock())
        # mode == "auto": allowed, but still audited by the service.

    async def _ask(self, request: ApprovalRequest) -> bool:
        try:
            decision = await self.approvals.request(request)
        except Exception as exc:  # noqa: BLE001 - an approval UI failure is a denial
            raise PolicyError(f"approval request failed: {exc}") from exc
        return bool(decision.approved)

    def _prune_foreground(self) -> None:
        cutoff = self._clock() - 60.0
        while self._foreground_times and self._foreground_times[0] < cutoff:
            self._foreground_times.popleft()

    def reset_session(self) -> None:
        self._approved_apps.clear()
        self._foreground_times.clear()


def _policy(value: str) -> AppPolicy:
    try:
        return AppPolicy(value)
    except ValueError as exc:
        raise PolicyError(f"invalid app policy {value!r}") from exc
