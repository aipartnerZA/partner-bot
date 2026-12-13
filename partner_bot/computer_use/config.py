"""Configuration for the Linux computer-use backend.

Runtime is stdlib-only. ``tomllib`` is used when a config file exists; environment
variables override the file so operators can fix a machine without editing TOML.
"""

from __future__ import annotations

import os
import shlex
import tomllib
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from .errors import ConfigError

DEFAULT_AUDIT_PATH = "~/.local/state/partner-bot/computer-use.jsonl"


@dataclass(frozen=True, slots=True)
class ComputerUseConfig:
    enabled: bool = True
    backend: str = "cua"
    driver_command: str = "cua-driver"
    driver_args: tuple[str, ...] = ("mcp",)
    driver_socket: str | None = None
    display: str | None = None
    isolated_display: str | None = None
    enable_wayland: bool = False
    snapshot_ttl_ms: int = 15_000
    snapshot_max_elements: int = 400
    action_timeout_ms: int = 10_000
    launch_timeout_ms: int = 30_000
    screenshot_on_every_step: bool = False
    audit_path: str = DEFAULT_AUDIT_PATH
    default_app_policy: str = "ask"
    allow_foreground: str = "ask"
    foreground_rate_limit: int = 3
    denied_apps: tuple[str, ...] = (
        "gnome-terminal",
        "konsole",
        "xterm",
        "keepassxc",
        "bitwarden",
        "1password",
    )
    allowed_apps: tuple[str, ...] = ()
    browser_enabled: bool = True
    browser_engine: str = "playwright"
    browser_headless: bool = True
    browser_timeout_ms: int = 15_000
    session_id: str = ""

    def __post_init__(self) -> None:
        if not self.enabled:
            return
        if self.backend not in ("cua", "disabled"):
            raise ConfigError(f"unsupported backend {self.backend!r}")
        if self.default_app_policy not in ("allow", "ask", "deny"):
            raise ConfigError(
                f"default_app_policy must be allow|ask|deny, got {self.default_app_policy!r}"
            )
        if self.allow_foreground not in ("ask", "never", "auto"):
            raise ConfigError(
                f"allow_foreground must be ask|never|auto, got {self.allow_foreground!r}"
            )
        if self.snapshot_ttl_ms < 0 or self.action_timeout_ms <= 0:
            raise ConfigError("timeouts must be positive")
        if self.snapshot_max_elements <= 0:
            raise ConfigError("snapshot_max_elements must be positive")
        if self.foreground_rate_limit < 0:
            raise ConfigError("foreground_rate_limit must be >= 0")
        if self.browser_engine not in ("playwright", "cdp", "none"):
            raise ConfigError(
                f"browser_engine must be playwright|cdp|none, got {self.browser_engine!r}"
            )

    @property
    def audit_file(self) -> Path:
        return Path(os.path.expanduser(self.audit_path))

    def with_overrides(self, **kwargs: Any) -> ComputerUseConfig:
        return replace(self, **kwargs)

    def to_dict(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "backend": self.backend,
            "driver_command": self.driver_command,
            "driver_args": list(self.driver_args),
            "driver_socket": self.driver_socket,
            "display": self.display,
            "isolated_display": self.isolated_display,
            "enable_wayland": self.enable_wayland,
            "snapshot_ttl_ms": self.snapshot_ttl_ms,
            "snapshot_max_elements": self.snapshot_max_elements,
            "action_timeout_ms": self.action_timeout_ms,
            "launch_timeout_ms": self.launch_timeout_ms,
            "screenshot_on_every_step": self.screenshot_on_every_step,
            "audit_path": self.audit_path,
            "default_app_policy": self.default_app_policy,
            "allow_foreground": self.allow_foreground,
            "foreground_rate_limit": self.foreground_rate_limit,
            "denied_apps": list(self.denied_apps),
            "allowed_apps": list(self.allowed_apps),
            "browser_enabled": self.browser_enabled,
            "browser_engine": self.browser_engine,
            "browser_headless": self.browser_headless,
            "browser_timeout_ms": self.browser_timeout_ms,
        }


def from_toml(path: str | Path) -> ComputerUseConfig:
    path = Path(os.path.expanduser(str(path)))
    try:
        with path.open("rb") as fh:
            raw = tomllib.load(fh)
    except FileNotFoundError as exc:
        raise ConfigError(f"config file not found: {path}") from exc
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"invalid TOML in {path}: {exc}") from exc

    section = raw.get("computer_use", raw)
    if not isinstance(section, dict):
        raise ConfigError("[computer_use] must be a table")

    policy = section.get("policy", {})
    browser = section.get("browser", {})
    if not isinstance(policy, dict) or not isinstance(browser, dict):
        raise ConfigError("[computer_use.policy] and [computer_use.browser] must be tables")

    kwargs: dict[str, Any] = {}
    mapping = {
        "enabled": bool,
        "backend": str,
        "driver_command": str,
        "driver_args": _tuple_str,
        "driver_socket": _opt_str,
        "display": _opt_str,
        "isolated_display": _opt_str,
        "enable_wayland": bool,
        "snapshot_ttl_ms": int,
        "snapshot_max_elements": int,
        "action_timeout_ms": int,
        "launch_timeout_ms": int,
        "screenshot_on_every_step": bool,
        "audit_path": str,
        "foreground_rate_limit": int,
        "denied_apps": _tuple_str,
        "allowed_apps": _tuple_str,
        "session_id": str,
    }
    for key, caster in mapping.items():
        if key in section:
            kwargs[key] = caster(section[key])

    if "default_app_policy" in policy:
        kwargs["default_app_policy"] = str(policy["default_app_policy"])
    if "allow_foreground" in policy:
        kwargs["allow_foreground"] = str(policy["allow_foreground"])
    if "foreground_rate_limit" in policy:
        kwargs["foreground_rate_limit"] = int(policy["foreground_rate_limit"])
    if "denied_apps" in policy:
        kwargs["denied_apps"] = _tuple_str(policy["denied_apps"])
    if "allowed_apps" in policy:
        kwargs["allowed_apps"] = _tuple_str(policy["allowed_apps"])

    if "enabled" in browser:
        kwargs["browser_enabled"] = bool(browser["enabled"])
    if "engine" in browser:
        kwargs["browser_engine"] = str(browser["engine"])
    if "headless" in browser:
        kwargs["browser_headless"] = bool(browser["headless"])
    if "timeout_ms" in browser:
        kwargs["browser_timeout_ms"] = int(browser["timeout_ms"])

    return ComputerUseConfig(**kwargs)


def from_env(
    base: ComputerUseConfig | None = None,
    env: dict[str, str] | None = None,
) -> ComputerUseConfig:
    env = dict(os.environ if env is None else env)
    cfg = base or ComputerUseConfig()
    kwargs: dict[str, Any] = {}

    if "PARTNER_BOT_COMPUTER_USE" in env:
        kwargs["enabled"] = env["PARTNER_BOT_COMPUTER_USE"].lower() not in (
            "0",
            "false",
            "no",
            "off",
        )
    if env.get("PARTNER_BOT_COMPUTER_USE_DRIVER"):
        kwargs["driver_command"] = env["PARTNER_BOT_COMPUTER_USE_DRIVER"]
    if env.get("PARTNER_BOT_COMPUTER_USE_DRIVER_ARGS"):
        try:
            kwargs["driver_args"] = tuple(
                shlex.split(env["PARTNER_BOT_COMPUTER_USE_DRIVER_ARGS"])
            )
        except ValueError as exc:
            raise ConfigError(f"invalid PARTNER_BOT_COMPUTER_USE_DRIVER_ARGS: {exc}") from exc
    if env.get("PARTNER_BOT_COMPUTER_USE_DRIVER_SOCKET"):
        kwargs["driver_socket"] = env["PARTNER_BOT_COMPUTER_USE_DRIVER_SOCKET"]
    if env.get("PARTNER_BOT_COMPUTER_USE_DISPLAY"):
        kwargs["display"] = env["PARTNER_BOT_COMPUTER_USE_DISPLAY"]
    if env.get("PARTNER_BOT_COMPUTER_USE_ISOLATED_DISPLAY"):
        kwargs["isolated_display"] = env["PARTNER_BOT_COMPUTER_USE_ISOLATED_DISPLAY"]
    if env.get("PARTNER_BOT_COMPUTER_USE_ALLOW_FOREGROUND"):
        kwargs["allow_foreground"] = env["PARTNER_BOT_COMPUTER_USE_ALLOW_FOREGROUND"]
    if env.get("PARTNER_BOT_COMPUTER_USE_AUDIT_PATH"):
        kwargs["audit_path"] = env["PARTNER_BOT_COMPUTER_USE_AUDIT_PATH"]
    if env.get("PARTNER_BOT_COMPUTER_USE_BROWSER"):
        kwargs["browser_enabled"] = env["PARTNER_BOT_COMPUTER_USE_BROWSER"].lower() not in (
            "0",
            "false",
            "no",
            "off",
        )
    if env.get("CUA_DRIVER_RS_ENABLE_WAYLAND"):
        kwargs["enable_wayland"] = env["CUA_DRIVER_RS_ENABLE_WAYLAND"].lower() in (
            "1",
            "true",
            "yes",
            "on",
        )
    if env.get("PARTNER_BOT_COMPUTER_USE_SESSION_ID"):
        kwargs["session_id"] = env["PARTNER_BOT_COMPUTER_USE_SESSION_ID"]

    return replace(cfg, **kwargs) if kwargs else cfg


def load(
    path: str | Path | None = None,
    *,
    env: dict[str, str] | None = None,
) -> ComputerUseConfig:
    """Load file config (if given) and apply environment overrides."""

    env = dict(os.environ if env is None else env)
    cfg_path = path or env.get("PARTNER_BOT_COMPUTER_USE_CONFIG")
    cfg = from_toml(cfg_path) if cfg_path else ComputerUseConfig()
    return from_env(cfg, env)


def _tuple_str(value: Any) -> tuple[str, ...]:
    if value is None:
        return ()
    if isinstance(value, str):
        return (value,)
    if isinstance(value, (list, tuple)):
        return tuple(str(v) for v in value)
    raise ConfigError(f"expected a string or list of strings, got {type(value).__name__}")


def _opt_str(value: Any) -> str | None:
    if value is None or value == "":
        return None
    return str(value)
