# Partner Bot

An open-source bot that runs on your own Linux machine. It hosts autonomous coding agents across
several project workspaces and gives you one deliberately simple web UI: what ran, what changed,
what needs you.

> **Status: computer use is runnable; FileMonitor is still design-stage.** The Linux
> computer-use backend in `partner_bot.computer_use` is implemented and tested against
> `cua-driver` (MIT). FileMonitor remains specified in
> [`docs/specifications/file-monitor.md`](docs/specifications/file-monitor.md); see
> [`BUILD-PLAN.md`](BUILD-PLAN.md) for its plan and
> [`LINUX_COMPUTER_USE_NEW.md`](LINUX_COMPUTER_USE_NEW.md) for the computer-use design.

## Why

Running coding agents on a VPS is cheap. Knowing what they actually did to your files is not.
Partner Bot's first component, **FileMonitor**, is a shared filesystem-change signal: one kernel
watch set per directory no matter how many agents or panels subscribe, bounded memory, honest gap
reporting, and periodic reconciliation so "nothing changed" is a claim backed by evidence rather than
by an empty event queue.

It deliberately does **not** pretend to know things the kernel cannot tell it. Renames arrive as
delete+create. Queue overflow is not observable through the Python API it builds on. Those limits are
written down in the specification and are the reason reconciliation exists.

## What phase 1 delivers

- `partner_bot.file_monitor` — embeddable async component, no daemon, no broker.
- One `inotify` watch per directory, shared by every subscriber (measured: 241 directories → 241
  watches, one instance).
- Immutable events; per-subscriber bounded queues; explicit `GAP` events instead of silent loss.
- SQLite reconciliation manifest with inode-based rename inference.
- Four health states and measurable metrics, no estimates.

Not in phase 1: the web UI, the agent runtime, content diffing, and any claim of exactly-once
delivery.

## Requirements

- Linux (Ubuntu tested), Python 3.11+
- `inotify` watch headroom: check `sysctl fs.inotify.max_user_watches`. A stock Ubuntu box allows
  65 535 watches, which is roughly 65 535 directories.
- Computer use: `cua-driver` 0.73+, an X11 or XWayland session, and a reachable AT-SPI bus.
  Native Wayland is not supported for per-window background input; use XWayland or the isolated
  Xvfb mode.

## Install (once phase 1 lands)

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
pytest -q
```

## Computer use

`partner_bot.computer_use` drives Linux apps in the background through cua-driver's
MCP surface: AT-SPI element tokens, window-scoped input, explicit postconditions, and
a redacted audit log. It is the same driver Hermes uses.

```bash
# once per machine
bash scripts/install_linux.sh
cua-driver doctor

# health, then a live end-to-end demo
partner-bot-computer-use doctor
partner-bot-computer-use demo

# unit tests and the live Xvfb/GTK3 acceptance suite
pytest -q -m "not desktop"
bash scripts/run_desktop_acceptance.sh
```

See [`docs/computer-use/operations.md`](docs/computer-use/operations.md) for install,
supported sessions, isolated desktops, acceptance evidence, and troubleshooting.

## Layout

```
docs/specifications/file-monitor.md   FileMonitor architecture, researched and measured
docs/computer-use/operations.md       computer-use operations and acceptance evidence
BUILD-PLAN.md                         phase-1 FileMonitor plan, gates, progress ledger
LINUX_COMPUTER_USE_NEW.md            computer-use design authority
partner_bot/file_monitor/             the FileMonitor component (phase 1)
partner_bot/computer_use/             the Linux computer-use backend
tests/                                unit, acceptance, integration, failure
packaging/                            systemd user unit
scripts/                              installer and acceptance harness
examples/                             runnable API examples
```

## Licence

Apache-2.0. See [`LICENSE`](LICENSE).
