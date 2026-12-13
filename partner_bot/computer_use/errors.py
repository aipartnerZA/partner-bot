"""Error taxonomy for Partner Bot computer use.

The taxonomy is deliberately small and stable. Every failure the agent can act on
is a distinct type; everything else is ``DriverToolError`` with the driver text.
"""

from __future__ import annotations


class ComputerUseError(Exception):
    """Base class for every computer-use failure."""


class ConfigError(ComputerUseError):
    """The TOML/environment configuration is invalid."""


class PolicyError(ComputerUseError):
    """The action policy refused the call before anything was dispatched."""


class AppDenied(PolicyError):
    """The target application is denied by policy."""

    def __init__(self, app_name: str, reason: str = "app is denied by policy") -> None:
        self.app_name = app_name
        self.reason = reason
        super().__init__(f"{app_name}: {reason}")


class ForegroundApprovalRequired(PolicyError):
    """Foreground delivery needs a user decision."""

    def __init__(self, request) -> None:  # request: ApprovalRequest
        self.request = request
        super().__init__(
            f"foreground approval required for {request.app_name} "
            f"({request.action})"
        )


class DriverError(ComputerUseError):
    """Base class for driver/transport failures."""


class DriverUnavailable(DriverError):
    """The driver binary, daemon, or MCP transport is unavailable."""


class UnsupportedSession(DriverError):
    """The current display session cannot provide the required guarantees."""


class DriverToolError(DriverError):
    """The driver returned a tool error that does not map to a narrower type."""

    def __init__(self, tool: str, message: str) -> None:
        self.tool = tool
        self.message = message
        super().__init__(f"{tool}: {message}")


class McpError(DriverError):
    """A JSON-RPC/MCP protocol failure."""


class McpTimeout(McpError):
    """The MCP request did not complete within its deadline."""


class AtSpiUnavailable(DriverError):
    """The AT-SPI accessibility bus is not reachable."""


class StaleSnapshot(DriverError):
    """An element token belongs to a superseded snapshot."""

    def __init__(self, token: str, generation: int | None = None) -> None:
        self.token = token
        self.generation = generation
        super().__init__(
            f"element token {token!r} is stale"
            + (f" (snapshot generation {generation})" if generation is not None else "")
        )


class BackgroundUnavailable(DriverError):
    """The toolkit or compositor refused background delivery."""

    def __init__(self, tool: str, message: str) -> None:
        self.tool = tool
        self.message = message
        super().__init__(f"{tool}: background delivery unavailable: {message}")


class BrowserUnavailable(ComputerUseError):
    """No browser engine is installed or the browser failed to start."""


class PostconditionFailed(ComputerUseError):
    """An action was dispatched but its postcondition did not hold."""

    def __init__(self, detail: str) -> None:
        self.detail = detail
        super().__init__(detail)


def classify_driver_error(tool: str, message: str) -> DriverError:
    """Map a driver tool error to the narrowest taxonomy type we can justify.

    The driver's wording is part of its public error surface, but this function
    intentionally accepts substrings rather than exact strings so a minor release
    does not turn a useful error into an opaque one.
    """

    text = (message or "").strip()
    low = text.lower()

    if "stale" in low or "superseded" in low or "snapshot" in low and "expired" in low:
        return StaleSnapshot(token=_extract_token(text) or "<unknown>")
    if (
        "background_unavailable" in low
        or "background unavailable" in low
        or "background delivery is not available" in low
        or "no focus-free input backend" in low
        or "does not support background" in low
        or "refused background" in low
        or "rejected synthetic background" in low
    ):
        return BackgroundUnavailable(tool=tool, message=text)
    if "at-spi" in low and ("not reachable" in low or "unavailable" in low or "failed" in low):
        return AtSpiUnavailable(text)
    if (
        "daemon not reachable" in low
        or "daemon is not running" in low
        or "not running" in low and "daemon" in low
        or "connection closed" in low
    ):
        return DriverUnavailable(text)
    return DriverToolError(tool=tool, message=text)


def _extract_token(text: str) -> str | None:
    """Pull a token out of messages such as ``token 'e12' is stale``."""

    for quote in ("'", '"'):
        start = text.find(quote)
        if start == -1:
            continue
        end = text.find(quote, start + 1)
        if end > start + 1:
            candidate = text[start + 1 : end]
            if candidate:
                return candidate
    return None
