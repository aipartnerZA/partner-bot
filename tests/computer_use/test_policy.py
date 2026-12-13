from __future__ import annotations

import asyncio

import pytest

from partner_bot.computer_use.config import ComputerUseConfig
from partner_bot.computer_use.errors import (
    AppDenied,
    ForegroundApprovalRequired,
    PolicyError,
)
from partner_bot.computer_use.models import (
    ApprovalDecision,
    AppPolicy,
    Delivery,
)
from partner_bot.computer_use.policy import (
    ActionPolicy,
    AllowAllApproval,
    DenyAllApproval,
    InputLease,
    ScriptedApproval,
)


def authorize(policy: ActionPolicy, app: str = "editor", delivery=Delivery.ELEMENT):
    return policy.authorize(
        action="click",
        app_name=app,
        pid=1,
        window_id=2,
        delivery=delivery,
    )


def test_app_decisions():
    policy = ActionPolicy(
        ComputerUseConfig(
            default_app_policy="ask",
            denied_apps=("keepass",),
            allowed_apps=("editor",),
        )
    )
    assert policy.app_decision("editor") is AppPolicy.ALLOW
    assert policy.app_decision("keepassxc") is AppPolicy.DENY
    assert policy.app_decision("unknown") is AppPolicy.ASK


def test_denied_app_raises():
    policy = ActionPolicy(ComputerUseConfig(default_app_policy="allow", denied_apps=("bad",)))

    async def run():
        with pytest.raises(AppDenied):
            await authorize(policy, "bad-app")

    asyncio.run(run())


def test_ask_app_approved_and_remembered():
    approvals = ScriptedApproval([ApprovalDecision(True, remember=True)])
    policy = ActionPolicy(
        ComputerUseConfig(default_app_policy="ask"),
        approvals=approvals,
    )

    async def run():
        await authorize(policy, "editor")
        assert approvals.requests[0].kind.value == "app"
        assert policy.app_decision("editor") is AppPolicy.ALLOW
        await authorize(policy, "editor")
        assert len(approvals.requests) == 1

    asyncio.run(run())


def test_ask_app_denied():
    policy = ActionPolicy(
        ComputerUseConfig(default_app_policy="ask"),
        approvals=DenyAllApproval(),
    )

    async def run():
        with pytest.raises(AppDenied):
            await authorize(policy, "editor")

    asyncio.run(run())


def test_foreground_never_raises_before_dispatch():
    policy = ActionPolicy(
        ComputerUseConfig(default_app_policy="allow", allow_foreground="never")
    )

    async def run():
        with pytest.raises(ForegroundApprovalRequired):
            await authorize(policy, delivery=Delivery.FOREGROUND)

    asyncio.run(run())


def test_foreground_ask_denied_raises():
    approvals = ScriptedApproval([ApprovalDecision(False)])
    policy = ActionPolicy(
        ComputerUseConfig(default_app_policy="allow", allow_foreground="ask"),
        approvals=approvals,
    )

    async def run():
        with pytest.raises(ForegroundApprovalRequired):
            await authorize(policy, delivery=Delivery.FOREGROUND)
        assert approvals.requests[0].kind.value == "foreground"

    asyncio.run(run())


def test_foreground_rate_limit():
    approvals = AllowAllApproval()
    policy = ActionPolicy(
        ComputerUseConfig(
            default_app_policy="allow",
            allow_foreground="ask",
            foreground_rate_limit=1,
        ),
        approvals=approvals,
    )

    async def run():
        await authorize(policy, delivery=Delivery.FOREGROUND)
        with pytest.raises(PolicyError):
            await authorize(policy, delivery=Delivery.FOREGROUND)

    asyncio.run(run())


def test_input_lease_serializes():
    lease = InputLease()
    order: list[str] = []

    async def worker(name: str):
        async with lease.hold(name):
            order.append(name)
            await asyncio.sleep(0.02)

    async def run():
        await asyncio.gather(worker("first"), worker("second"))
        assert order == ["first", "second"]
        assert lease.owner is None

    asyncio.run(run())
