from __future__ import annotations

import pytest

from partner_bot.computer_use.config import (
    ComputerUseConfig,
    ConfigError,
    from_env,
    from_toml,
)


def test_defaults():
    cfg = ComputerUseConfig()
    assert cfg.enabled is True
    assert cfg.backend == "cua"
    assert cfg.driver_args == ("mcp",)
    assert cfg.default_app_policy == "ask"
    assert cfg.allow_foreground == "ask"
    assert cfg.snapshot_max_elements == 400
    assert cfg.foreground_rate_limit == 3


def test_env_overrides():
    cfg = from_env(
        env={
            "PARTNER_BOT_COMPUTER_USE": "0",
            "PARTNER_BOT_COMPUTER_USE_DRIVER": "custom-driver",
            "PARTNER_BOT_COMPUTER_USE_DRIVER_ARGS": "mcp --socket /tmp/s",
            "PARTNER_BOT_COMPUTER_USE_ALLOW_FOREGROUND": "never",
            "CUA_DRIVER_RS_ENABLE_WAYLAND": "1",
        }
    )
    assert cfg.enabled is False
    assert cfg.driver_command == "custom-driver"
    assert cfg.driver_args == ("mcp", "--socket", "/tmp/s")
    assert cfg.allow_foreground == "never"
    assert cfg.enable_wayland is True


def test_toml_nested_sections(tmp_path):
    path = tmp_path / "cu.toml"
    path.write_text(
        """
[computer_use]
enabled = true
driver_args = ["mcp"]
audit_path = "/tmp/audit.jsonl"

[computer_use.policy]
default_app_policy = "allow"
allow_foreground = "never"
denied_apps = ["keepass"]
foreground_rate_limit = 1

[computer_use.browser]
enabled = false
engine = "none"
headless = false
""",
        encoding="utf-8",
    )
    cfg = from_toml(path)
    assert cfg.default_app_policy == "allow"
    assert cfg.allow_foreground == "never"
    assert cfg.denied_apps == ("keepass",)
    assert cfg.foreground_rate_limit == 1
    assert cfg.browser_enabled is False
    assert cfg.browser_engine == "none"
    assert cfg.browser_headless is False


def test_invalid_policy_raises():
    with pytest.raises(ConfigError):
        ComputerUseConfig(default_app_policy="sometimes")
    with pytest.raises(ConfigError):
        ComputerUseConfig(allow_foreground="always")
    with pytest.raises(ConfigError):
        ComputerUseConfig(backend="magic")


def test_missing_toml_raises(tmp_path):
    with pytest.raises(ConfigError):
        from_toml(tmp_path / "missing.toml")
