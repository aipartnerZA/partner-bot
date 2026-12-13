"""ComputerUseService: the public orchestration surface.

The service is deliberately not an agent. It exposes typed operations, enforces
policy, acquires the input lease, dispatches through the driver, verifies the
postcondition, and writes the audit line. A planner decides *what* to do; this
module decides *whether* and *how* it may happen.
"""

from __future__ import annotations

import asyncio
import uuid
from dataclasses import dataclass
from typing import Any, Awaitable, Callable

from .audit import AuditLog
from .browser import (
    BrowserAction,
    BrowserResult,
    BrowserSession,
    is_web_url,
    make_browser,
)
from .config import ComputerUseConfig, load
from .driver import CuaDriver
from .errors import (
    BrowserUnavailable,
    ComputerUseError,
    DriverError,
    PolicyError,
)
from .models import (
    ActionStatus,
    ActionResult,
    Delivery,
    Element,
    Health,
    HealthStatus,
    Snapshot,
    Verification,
)
from .policy import ActionPolicy, ApprovalProvider
from .snapshot import SnapshotCache
from .supervisor import DriverSupervisor
from .verify import Postcondition, Verifier


@dataclass(frozen=True, slots=True)
class Step:
    action: str
    role: str | None = None
    name: str | None = None
    token: str | None = None
    text: str | None = None
    key: str | None = None
    value: str | None = None
    delivery: Delivery = Delivery.ELEMENT
    expect: Postcondition | None = None
    seconds: float = 0.0


class ComputerUseService:
    def __init__(
        self,
        config: ComputerUseConfig | None = None,
        *,
        driver: CuaDriver | None = None,
        browser: BrowserSession | None = None,
        approvals: ApprovalProvider | None = None,
        audit: AuditLog | None = None,
        cache: SnapshotCache | None = None,
        verifier: Verifier | None = None,
        supervisor: DriverSupervisor | None = None,
    ) -> None:
        self.config = config or load()
        self.driver = driver or CuaDriver(self.config)
        self.browser = browser if browser is not None else make_browser(self.config)
        self.cache = cache or SnapshotCache(
            ttl_s=self.config.snapshot_ttl_ms / 1000,
            max_elements=self.config.snapshot_max_elements,
        )
        self.verifier = verifier or Verifier()
        self.audit = audit or AuditLog(
            self.config.audit_file,
            enabled=self.config.enabled,
            session_id=self.config.session_id or _session_id(),
        )
        self.policy = ActionPolicy(self.config, approvals=approvals)
        self.supervisor = supervisor or DriverSupervisor(self.config, self.driver)
        self._started = False
        self.health_snapshot: Health | None = None
        self.browser_error: str | None = None

    async def start(self) -> Health:
        if self._started:
            return self.health_snapshot or await self.health()
        if not self.config.enabled:
            self.health_snapshot = await self.health()
            self._started = True
            return self.health_snapshot

        health = await self.supervisor.ensure_ready()
        await self.driver.start()
        await self.audit.open()
        if self.config.browser_enabled and self.config.browser_engine != "none":
            try:
                await self.browser.start()
            except BrowserUnavailable as exc:
                self.browser_error = str(exc)
        self.health_snapshot = health
        self._started = True
        return health

    async def close(self) -> None:
        await self.driver.close()
        await self.browser.close()
        await self.audit.close()
        self.cache.clear()
        self._started = False

    async def health(self) -> Health:
        # Desktop readiness is independent of the optional browser capability;
        # browser failures are exposed through ``browser_error``.
        health = await self.supervisor.health()
        if self.audit.last_error and health.status is HealthStatus.READY:
            health = Health(
                HealthStatus.DEGRADED,
                health.session,
                reasons=health.reasons + (f"audit: {self.audit.last_error}",),
                checks=health.checks,
                driver_version=health.driver_version,
            )
        self.health_snapshot = health
        return health

    async def list_windows(self, query: str | None = None):
        self._require_started()
        return await self.driver.list_windows(query)

    async def list_apps(self):
        self._require_started()
        return await self.driver.list_apps()

    async def observe(
        self,
        pid: int,
        window_id: int,
        *,
        query: str | None = None,
        screenshot: bool | None = None,
        max_depth: int | None = None,
        timeout_ms: int = 3000,
        screenshot_out_file: str | None = None,
    ) -> Snapshot:
        self._require_started()
        snapshot = await self.driver.get_window_state(
            pid,
            window_id,
            query=query,
            screenshot=self.config.screenshot_on_every_step if screenshot is None else screenshot,
            max_depth=max_depth,
            timeout_ms=timeout_ms,
            screenshot_out_file=screenshot_out_file,
        )
        return self.cache.put(snapshot)

    async def click(
        self,
        snapshot: Snapshot,
        element: Element | None = None,
        *,
        expect: Postcondition | None = None,
        delivery: Delivery = Delivery.ELEMENT,
        count: int = 1,
        x: float | None = None,
        y: float | None = None,
        app_name: str | None = None,
    ) -> ActionResult:
        delivery = Delivery(delivery)
        if delivery is Delivery.PIXEL:
            # A pixel click is validated against a screenshot frame. Refresh the
            # observation with a capture rather than asking the caller to know
            # that the driver needs one.
            snapshot = await self.observe(
                snapshot.pid, snapshot.window_id, screenshot=True
            )
            target = element
        else:
            target = self._resolve(snapshot, element)
        if delivery is Delivery.ELEMENT and target is None:
            raise PolicyError("element delivery requires an element")
        return await self._perform(
            action="click",
            tool="click",
            snapshot=snapshot,
            element=target,
            delivery=delivery,
            expect=expect,
            app_name=app_name,
            call=lambda: self.driver.click(
                snapshot.pid,
                snapshot.window_id,
                element_token=target.token if target is not None and delivery is Delivery.ELEMENT else None,
                x=x if delivery is Delivery.PIXEL else None,
                y=y if delivery is Delivery.PIXEL else None,
                delivery_mode="foreground" if delivery is Delivery.FOREGROUND else "background",
                count=count,
            ),
        )

    async def set_value(
        self,
        snapshot: Snapshot,
        element: Element,
        value: str,
        *,
        expect: Postcondition | None = None,
        delivery: Delivery = Delivery.ELEMENT,
        app_name: str | None = None,
    ) -> ActionResult:
        target = self._resolve(snapshot, element)
        return await self._perform(
            action="set_value",
            tool="set_value",
            snapshot=snapshot,
            element=target,
            delivery=Delivery(delivery),
            expect=expect,
            app_name=app_name,
            call=lambda: self.driver.set_value(
                snapshot.pid,
                snapshot.window_id,
                target.token,
                value,
                delivery_mode="foreground" if Delivery(delivery) is Delivery.FOREGROUND else "background",
            ),
            secret_text=value,
        )

    async def type_text(
        self,
        snapshot: Snapshot,
        text: str,
        *,
        element: Element | None = None,
        expect: Postcondition | None = None,
        delivery: Delivery = Delivery.ELEMENT,
        app_name: str | None = None,
    ) -> ActionResult:
        target = self._resolve(snapshot, element) if element is not None else None
        return await self._perform(
            action="type_text",
            tool="type_text",
            snapshot=snapshot,
            element=target,
            delivery=Delivery(delivery),
            expect=expect,
            app_name=app_name,
            call=lambda: self.driver.type_text(
                snapshot.pid,
                snapshot.window_id,
                text=text,
                element_token=target.token if target is not None else None,
                delivery_mode="foreground" if Delivery(delivery) is Delivery.FOREGROUND else "background",
            ),
            secret_text=text,
        )

    async def press_key(
        self,
        snapshot: Snapshot,
        key: str,
        *,
        element: Element | None = None,
        modifiers: list[str] | None = None,
        expect: Postcondition | None = None,
        delivery: Delivery = Delivery.ELEMENT,
        app_name: str | None = None,
    ) -> ActionResult:
        target = self._resolve(snapshot, element) if element is not None else None
        return await self._perform(
            action="press_key",
            tool="press_key",
            snapshot=snapshot,
            element=target,
            delivery=Delivery(delivery),
            expect=expect,
            app_name=app_name,
            call=lambda: self.driver.press_key(
                snapshot.pid,
                snapshot.window_id,
                key,
                element_token=target.token if target is not None else None,
                modifiers=modifiers,
                delivery_mode="foreground" if Delivery(delivery) is Delivery.FOREGROUND else "background",
            ),
        )

    async def scroll(
        self,
        snapshot: Snapshot,
        *,
        direction: str = "down",
        amount: int = 3,
        element: Element | None = None,
        expect: Postcondition | None = None,
        app_name: str | None = None,
    ) -> ActionResult:
        target = self._resolve(snapshot, element) if element is not None else None
        return await self._perform(
            action="scroll",
            tool="scroll",
            snapshot=snapshot,
            element=target,
            delivery=Delivery.ELEMENT if target is not None else Delivery.PIXEL,
            expect=expect,
            app_name=app_name,
            call=lambda: self.driver.scroll(
                snapshot.pid,
                snapshot.window_id,
                direction=direction,
                amount=amount,
                element_token=target.token if target is not None else None,
            ),
        )

    async def launch(
        self,
        app: str,
        *,
        arguments: list[str] | None = None,
        urls: list[str] | None = None,
        app_name: str | None = None,
    ) -> list:
        self._require_started()
        await self.policy.authorize(
            action="launch_app",
            app_name=app_name or app,
            pid=0,
            window_id=0,
            delivery=Delivery.ELEMENT,
            reason="application launch",
        )
        await self.driver.launch_app(app, arguments=arguments, urls=urls)
        windows = await self.driver.list_windows()
        matches = [w for w in windows if app.lower() in (w.app_name or "").lower()]
        return matches or windows

    async def verify(
        self,
        snapshot: Snapshot,
        postcondition: Postcondition,
    ) -> Verification:
        return self.verifier.verify(postcondition, snapshot)

    async def web_task(
        self,
        url: str,
        actions: list[BrowserAction] | None = None,
    ) -> BrowserResult:
        self._require_started()
        if not is_web_url(url):
            raise BrowserUnavailable(f"not an HTTP(S) URL: {url!r}")
        try:
            result = await self.browser.run(url, actions or [])
        except BrowserUnavailable as exc:
            self.browser_error = str(exc)
            await self.audit.record_action(
                action="web_task",
                pid=0,
                window_id=0,
                app_name="browser",
                delivery=Delivery.BROWSER.value,
                status="failed",
                tool="browser",
                detail=str(exc),
            )
            raise
        await self.audit.record_action(
            action="web_task",
            pid=0,
            window_id=0,
            app_name="browser",
            delivery=Delivery.BROWSER.value,
            status=result.status.value,
            tool="browser",
            detail=result.detail,
        )
        return result

    async def execute_steps(
        self,
        pid: int,
        window_id: int,
        steps: list[Step],
        *,
        app_name: str | None = None,
    ) -> list[ActionResult]:
        self._require_started()
        snapshot = await self.observe(pid, window_id)
        results: list[ActionResult] = []
        for step in steps:
            if step.action == "wait":
                await asyncio.sleep(max(0.0, step.seconds))
                continue
            if step.action == "observe":
                snapshot = await self.observe(pid, window_id)
                continue

            element = None
            if step.token:
                element = snapshot.require(token=step.token)
            elif step.role or step.name:
                element = snapshot.require(role=step.role, name=step.name)

            if step.action == "click":
                result = await self.click(
                    snapshot, element, expect=step.expect, delivery=step.delivery,
                    app_name=app_name,
                )
            elif step.action == "set_value":
                if element is None or step.value is None:
                    raise PolicyError("set_value requires an element and a value")
                result = await self.set_value(
                    snapshot, element, step.value, expect=step.expect,
                    delivery=step.delivery, app_name=app_name,
                )
            elif step.action == "type_text":
                if step.text is None:
                    raise PolicyError("type_text requires text")
                result = await self.type_text(
                    snapshot, step.text, element=element, expect=step.expect,
                    delivery=step.delivery, app_name=app_name,
                )
            elif step.action == "press_key":
                if step.key is None:
                    raise PolicyError("press_key requires a key")
                result = await self.press_key(
                    snapshot, step.key, element=element, expect=step.expect,
                    delivery=step.delivery, app_name=app_name,
                )
            elif step.action == "scroll":
                result = await self.scroll(
                    snapshot, direction=step.text or "down", element=element,
                    expect=step.expect, app_name=app_name,
                )
            else:
                raise PolicyError(f"unknown step action {step.action!r}")

            results.append(result)
            snapshot = self.cache.get(pid, window_id) or await self.observe(pid, window_id)
        return results

    async def _perform(
        self,
        *,
        action: str,
        tool: str,
        snapshot: Snapshot,
        element: Element | None,
        delivery: Delivery,
        expect: Postcondition | None,
        app_name: str | None,
        call: Callable[[], Awaitable[Any]],
        secret_text: str | None = None,
    ) -> ActionResult:
        self._require_started()
        app = app_name or snapshot.app_name or ""
        await self.policy.authorize(
            action=action,
            app_name=app,
            pid=snapshot.pid,
            window_id=snapshot.window_id,
            delivery=delivery,
            element=element,
        )
        try:
            async with self.policy.lease.hold(f"{snapshot.pid}:{snapshot.window_id}"):
                await call()
        except ComputerUseError as exc:
            await self.audit.record_action(
                action=action,
                pid=snapshot.pid,
                window_id=snapshot.window_id,
                app_name=app,
                delivery=delivery.value,
                status="failed",
                tool=tool,
                element=element,
                detail=str(exc),
            )
            raise

        self.cache.invalidate(snapshot.pid, snapshot.window_id)
        generation = snapshot.generation
        status = ActionStatus.UNVERIFIED
        detail = "dispatched; no postcondition supplied"
        postcondition = None
        if expect is not None:
            postcondition = expect.describe()
            try:
                new_snapshot = await self.observe(snapshot.pid, snapshot.window_id)
                verification = self.verifier.verify(expect, new_snapshot)
                status = verification.status
                detail = verification.detail
                generation = new_snapshot.generation
            except DriverError as exc:
                status = ActionStatus.UNVERIFIED
                detail = f"dispatched, verification failed: {exc}"

        await self.audit.record_action(
            action=action,
            pid=snapshot.pid,
            window_id=snapshot.window_id,
            app_name=app,
            delivery=delivery.value,
            status=status.value,
            tool=tool,
            element=element,
            detail=_redact(detail, secret_text),
            postcondition=_redact(postcondition, secret_text),
        )
        return ActionResult(
            status=status,
            delivery=delivery,
            detail=detail,
            generation=generation,
            tool=tool,
            postcondition=postcondition,
        )

    def _resolve(self, snapshot: Snapshot, element: Element | None) -> Element:
        current = self.cache.get(snapshot.pid, snapshot.window_id)
        if current is not None and current.generation != snapshot.generation:
            from .errors import StaleSnapshot

            raise StaleSnapshot(
                token=element.token if element else "<snapshot>",
                generation=current.generation,
            )
        if element is None:
            raise PolicyError("an element is required")
        return self.cache.require_token(snapshot, element.token, current=current)

    def _require_started(self) -> None:
        if not self._started:
            raise PolicyError("ComputerUseService is not started")


def _session_id() -> str:
    return "s-" + uuid.uuid4().hex[:8]


def _redact(text: str | None, secret: str | None) -> str | None:
    if not text or not secret:
        return text
    return text.replace(secret, "[redacted]")
