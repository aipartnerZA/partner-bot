"""Partner Bot Linux computer use.

Public entry point::

    from partner_bot.computer_use import ComputerUseService, load

The service is not an agent. It observes, authorizes, dispatches, verifies, and
audits. A planner decides what to do next.
"""

from .browser import BrowserAction, BrowserResult, NullBrowser, PlaywrightBrowser
from .config import ComputerUseConfig, from_env, from_toml, load
from .driver import CuaDriver
from .errors import (
    AppDenied,
    AtSpiUnavailable,
    BackgroundUnavailable,
    BrowserUnavailable,
    ComputerUseError,
    ConfigError,
    DriverError,
    DriverToolError,
    DriverUnavailable,
    ForegroundApprovalRequired,
    McpError,
    McpTimeout,
    PolicyError,
    PostconditionFailed,
    StaleSnapshot,
    UnsupportedSession,
)
from .models import (
    ActionStatus,
    ActionResult,
    ApprovalDecision,
    ApprovalKind,
    ApprovalRequest,
    AppPolicy,
    AuditRecord,
    Delivery,
    DoctorCheck,
    DoctorReport,
    Element,
    Frame,
    Health,
    HealthStatus,
    SessionInfo,
    SessionKind,
    Snapshot,
    Verification,
    Window,
)
from .policy import ActionPolicy, AllowAllApproval, DenyAllApproval, InputLease, ScriptedApproval
from .service import ComputerUseService, Step
from .snapshot import SnapshotCache
from .supervisor import DriverSupervisor, IsolatedDesktop, IsolatedDesktopInfo, detect_session
from .verify import Postcondition, Verifier, absent, present, text_present, title_contains, value_is

__all__ = [
    "ActionPolicy",
    "ActionStatus",
    "ActionResult",
    "AllowAllApproval",
    "AppDenied",
    "ApprovalDecision",
    "ApprovalKind",
    "ApprovalRequest",
    "AppPolicy",
    "AtSpiUnavailable",
    "AuditRecord",
    "BackgroundUnavailable",
    "BrowserAction",
    "BrowserResult",
    "BrowserUnavailable",
    "ComputerUseConfig",
    "ComputerUseError",
    "ComputerUseService",
    "ConfigError",
    "CuaDriver",
    "Delivery",
    "DenyAllApproval",
    "DoctorCheck",
    "DoctorReport",
    "DriverError",
    "DriverSupervisor",
    "DriverToolError",
    "DriverUnavailable",
    "Element",
    "ForegroundApprovalRequired",
    "Frame",
    "Health",
    "HealthStatus",
    "InputLease",
    "IsolatedDesktop",
    "IsolatedDesktopInfo",
    "McpError",
    "McpTimeout",
    "NullBrowser",
    "PlaywrightBrowser",
    "PolicyError",
    "Postcondition",
    "PostconditionFailed",
    "ScriptedApproval",
    "SessionInfo",
    "SessionKind",
    "Snapshot",
    "SnapshotCache",
    "StaleSnapshot",
    "Step",
    "UnsupportedSession",
    "Verification",
    "Verifier",
    "Window",
    "absent",
    "detect_session",
    "from_env",
    "from_toml",
    "load",
    "present",
    "text_present",
    "title_contains",
    "value_is",
]
