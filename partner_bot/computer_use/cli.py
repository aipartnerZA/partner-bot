"""Command-line interface for Partner Bot computer use.

``partner-bot-computer-use`` is deliberately small: diagnostics, direct tool
operations for debugging, and one deterministic live demo. It is not the agent.
"""

from __future__ import annotations

import argparse
import asyncio
import dataclasses
import json
import sys
from typing import Any

from .config import load
from .driver import CuaDriver
from .errors import ComputerUseError, DriverError, PolicyError
from .models import ActionResult, Snapshot
from .policy import AllowAllApproval
from .service import ComputerUseService
from .verify import value_is


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="partner-bot-computer-use",
        description="Background, tree-first Linux computer use via cua-driver.",
    )
    parser.add_argument("--config", default=None, help="path to computer-use TOML")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("doctor", help="run cua-driver doctor and print the parsed checks")

    windows = sub.add_parser("windows", help="list top-level windows")
    windows.add_argument("--query", default=None)

    apps = sub.add_parser("apps", help="list installed and running apps")

    observe = sub.add_parser("observe", help="read an app window's accessibility tree")
    observe.add_argument("--pid", type=int, required=True)
    observe.add_argument("--window-id", type=int, required=True)
    observe.add_argument("--query", default=None)
    observe.add_argument("--screenshot", action="store_true")
    observe.add_argument("--max-depth", type=int, default=None)

    click = sub.add_parser("click", help="click an element by token")
    click.add_argument("--pid", type=int, required=True)
    click.add_argument("--window-id", type=int, required=True)
    click.add_argument("--token", required=True)
    click.add_argument(
        "--delivery",
        choices=["element", "foreground"],
        default="element",
    )
    click.add_argument("--allow-all", action="store_true", help="approve policy prompts")

    type_cmd = sub.add_parser("type", help="type text into an element")
    type_cmd.add_argument("--pid", type=int, required=True)
    type_cmd.add_argument("--window-id", type=int, required=True)
    type_cmd.add_argument("--token", default=None)
    type_cmd.add_argument("text")
    type_cmd.add_argument("--allow-all", action="store_true")

    demo = sub.add_parser("demo", help="launch the bundled GTK3 demo and set a field")
    demo.add_argument(
        "--app",
        default="builtin",
        help="'builtin' (bundled GTK3 app) or an installed app name",
    )
    demo.add_argument("--text", default="hello from partner bot")
    demo.add_argument("--allow-all", action="store_true", default=True)
    demo.add_argument("--keep-open", action="store_true")

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return asyncio.run(_run(args))
    except KeyboardInterrupt:
        return 130
    except ComputerUseError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


async def _run(args: argparse.Namespace) -> int:
    cfg = load(args.config)

    if args.command == "doctor":
        driver = CuaDriver(cfg)
        report = await driver.doctor()
        _print(
            {
                "ok": report.ok,
                "version": report.version,
                "checks": [dataclasses.asdict(c) for c in report.checks],
                "output": report.output,
            }
        )
        return 0 if report.ok else 1

    if args.command == "windows":
        driver = CuaDriver(cfg)
        await driver.start()
        try:
            windows = await driver.list_windows(args.query)
            _print([dataclasses.asdict(w) for w in windows])
            return 0
        finally:
            await driver.close()

    if args.command == "apps":
        driver = CuaDriver(cfg)
        await driver.start()
        try:
            _print(await driver.list_apps())
            return 0
        finally:
            await driver.close()

    if args.command in ("observe", "click", "type"):
        service = ComputerUseService(
            cfg,
            approvals=AllowAllApproval() if getattr(args, "allow_all", False) else None,
        )
        await service.start()
        try:
            snapshot = await service.observe(
                args.pid,
                args.window_id,
                query=getattr(args, "query", None),
                screenshot=getattr(args, "screenshot", False),
                max_depth=getattr(args, "max_depth", None),
            )
            if args.command == "observe":
                _print(_snapshot_dict(snapshot))
                return 0
            if args.command == "click":
                element = snapshot.require(token=args.token)
                result = await service.click(
                    snapshot,
                    element,
                    delivery=_delivery(args.delivery),
                )
                _print(dataclasses.asdict(result))
                return 0 if result.status.value != "failed" else 2
            element = snapshot.require(token=args.token) if args.token else None
            result = await service.type_text(snapshot, args.text, element=element)
            _print(dataclasses.asdict(result))
            return 0 if result.status.value != "failed" else 2
        finally:
            await service.close()

    if args.command == "demo":
        return await _demo(args, cfg)

    raise PolicyError(f"unknown command {args.command!r}")


async def _demo(args: argparse.Namespace, cfg) -> int:
    service = ComputerUseService(
        cfg.with_overrides(default_app_policy="allow"),
        approvals=AllowAllApproval(),
    )
    window = None
    try:
        await service.start()
        if args.app == "builtin":
            await service.launch(
                sys.executable,
                arguments=["-m", "partner_bot.computer_use.demo_app"],
            )
            title = "Partner Bot Computer Use Demo"
        else:
            await service.launch(args.app)
            title = args.app
        window = await _wait_for_window(service, title)
        snapshot = await service.observe(window.pid, window.window_id)
        element = _find_text_element(snapshot)
        if element is None:
            _print(_snapshot_dict(snapshot))
            raise ComputerUseError(
                "demo app did not expose a text field in its AT-SPI tree"
            )
        result = None
        try:
            result = await service.set_value(
                snapshot,
                element,
                args.text,
                expect=value_is(token=element.token, expected=args.text),
            )
        except DriverError:
            result = await service.type_text(
                snapshot,
                args.text,
                element=element,
                expect=value_is(token=element.token, expected=args.text),
            )
        _print(
            {
                "window": dataclasses.asdict(window),
                "element": dataclasses.asdict(element),
                "result": dataclasses.asdict(result),
            }
        )
        return 0 if result.status.value == "verified" else 2
    finally:
        if window is not None and not args.keep_open:
            try:
                await service.driver.call("kill_app", {"pid": window.pid})
            except Exception:
                pass
        await service.close()


async def _wait_for_window(service: ComputerUseService, title: str, timeout: float = 10.0):
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    while loop.time() < deadline:
        windows = await service.list_windows(title)
        match = next((w for w in windows if title.lower() in w.title.lower()), None)
        if match is not None:
            return match
        await asyncio.sleep(0.2)
    raise ComputerUseError(f"window {title!r} did not appear within {timeout}s")


def _find_text_element(snapshot: Snapshot):
    for element in snapshot.elements:
        role = element.role.lower()
        actions = " ".join(element.actions).lower()
        if "entry" in role or "text" in role or "set-value" in actions or "set value" in actions:
            return element
    return None


def _delivery(value: str):
    from .models import Delivery

    return Delivery.ELEMENT if value == "element" else Delivery.FOREGROUND


def _snapshot_dict(snapshot: Snapshot) -> dict[str, Any]:
    return {
        "pid": snapshot.pid,
        "window_id": snapshot.window_id,
        "generation": snapshot.generation,
        "title": snapshot.title,
        "app_name": snapshot.app_name,
        "truncated": snapshot.truncated,
        "degraded": snapshot.degraded,
        "degraded_reason": snapshot.degraded_reason,
        "elements": [dataclasses.asdict(e) for e in snapshot.elements],
        "prompt": snapshot.prompt_lines(),
    }


def _print(value: Any) -> None:
    print(json.dumps(value, indent=2, default=str, ensure_ascii=False))


if __name__ == "__main__":
    raise SystemExit(main())
