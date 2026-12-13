# Linux computer use — operations

**Component:** `partner_bot.computer_use`
**Backend:** [cua-driver](https://github.com/trycua/cua) 0.73.7, MCP over stdio
**Design authority:** [`LINUX_COMPUTER_USE_NEW.md`](../../LINUX_COMPUTER_USE_NEW.md)
**Date:** 2026-12-09

---

## 1. What runs

Partner Bot spawns `cua-driver mcp` as a child process and speaks MCP over stdio.
The driver connects to a per-user daemon and executes window-scoped actions:

- `get_window_state` with `tree_format: "elements"` for the AT-SPI tree;
- `click`/`set_value`/`type_text`/`press_key`/`scroll` by element token;
- window-local pixel actions only when the app has no usable tree;
- `list_windows`/`launch_app`/`kill_app` for lifecycle.

Partner Bot owns the parts the driver does not: app policy, approvals, the
single-writer input lease, postconditions, audit, and browser routing.

The stdio transport is the contract. Do not manage the daemon socket directly in
application code; `cua-driver mcp` handles daemon startup and reconnection.

---

## 2. Install

```bash
sudo apt-get install -y at-spi2-core dbus-x11 xvfb ffmpeg libglib2.0-bin
bash scripts/install_linux.sh
```

The installer adds cua-driver if missing, runs `cua-driver doctor`, and optionally
registers the systemd user unit:

```bash
bash scripts/install_linux.sh --systemd
```

`libglib2.0-bin` provides `gdbus`, which cua-driver uses for the AT-SPI probe. It
is not always present on minimal images.

Enable the desktop accessibility bridge for the session:

```bash
gsettings set org.gnome.desktop.interface toolkit-accessibility true
```

Chromium/Electron apps keep their accessibility tree off until an assistive
technology is detected. `cua-driver serve` flips the session's `org.a11y.Status`
flags; do not set `CUA_DRIVER_RS_DISABLE_A11Y_ADVERTISE=1` in the default setup.

---

## 3. Supported baseline

| Session | Status | Notes |
| --- | --- | --- |
| X11 (Xorg) | Tier 1 | Primary target; window-scoped XTest input. |
| Wayland + XWayland | Tier 2 | Works for apps with a real X11/XWayland window. |
| Native Wayland only | Unsupported | No per-window background targeting. Use XWayland or an isolated X11 desktop. |
| Headless Xvfb | Tier 1 for automation | Recommended for untrusted tasks and CI. |

Check readiness:

```bash
cua-driver doctor
partner-bot-computer-use doctor
```

A missing AT-SPI bus is a hard stop, not a degraded convenience. The service will
refuse to start desktop tools rather than fall back to global pixel control.

---

## 4. Commands

```bash
# Health and discovery
partner-bot-computer-use doctor
partner-bot-computer-use windows --query "Editor"
partner-bot-computer-use apps

# Inspect a window
partner-bot-computer-use observe --pid 1234 --window-id 5678

# Direct action (debugging only; normally the planner calls the service)
partner-bot-computer-use click --pid 1234 --window-id 5678 --token 's1:3'
partner-bot-computer-use type --pid 1234 --window-id 5678 --token 's1:0' "hello"

# End-to-end GTK3 demo (launches zenity, sets a field, verifies it)
partner-bot-computer-use demo
```

The agent-facing service is `ComputerUseService`; its methods are `observe`,
`click`, `set_value`, `type_text`, `press_key`, `scroll`, `launch`, `web_task`, and
`execute_steps`. Every mutating call takes an optional `expect=Postcondition`.

---

## 5. Verification and audit

Verification results are one of:

- `verified` — the postcondition was read back from the new tree;
- `unverified` — dispatched, but the predicate could not be evaluated (for example
  the tree was truncated);
- `failed` — the predicate was evaluated and did not hold.

The audit log is JSONL at `~/.local/state/partner-bot/computer-use.jsonl`, mode
`0600`. Typed text is redacted from audit details and postcondition descriptions.
Password-role values are redacted independently. The log contains no screenshots
and no clipboard contents.

---

## 6. Acceptance evidence (2026-12-09)

Unit suite:

```text
python3 -m pytest -q -m "not desktop"
69 passed
```

Live Xvfb + GTK3 suite:

```text
PARTNER_BOT_ACCEPTANCE=1 python3 -m pytest -q -m desktop tests/acceptance
7 passed, 3 skipped
```

Passing live cases:

| Case | Result |
| --- | --- |
| T1 background `set_value` with focus and pointer preserved | pass |
| T2 occluded window still accepts background input | pass |
| T3 pixel background refusal is explicit | pass |
| T4 stale snapshot rejected before dispatch | pass |
| T7 foreground requires explicit approval | pass |
| T8 audit redacted | pass |
| T10 driver crash returns structured `DriverUnavailable` | pass |

Skipped in this image:

- **T5 browser** — the optional Playwright extra is not installed. Browser routing
  is covered by unit tests with a fake session.
- **T6 native Wayland** — no Wayland compositor is present. Session detection and
  the refusal path are covered by unit tests.
- **T9 latency/token budget** — this is a benchmark measurement, not a CI gate.

T3 is a real platform limit, not a test workaround: cua-driver refused a
background pixel click on a GTK drawing area because the surface had no
focus-free input backend. The service surfaced `BackgroundUnavailable`; it did not
raise the window. Foreground remains a separate, approval-gated action.

---

## 7. Isolated desktops

For untrusted tasks, use `IsolatedDesktop`. It starts:

1. a private Xvfb display (`-ac`, no host auth);
2. a private `dbus-daemon` with that display in its environment;
3. `org.a11y.Bus` activation and `AT_SPI_BUS_ADDRESS`;
4. a `cua-driver serve` daemon on a unique socket.

```python
from partner_bot.computer_use import IsolatedDesktop

iso = IsolatedDesktop(display=":99")
info = await iso.start()
# launch the target with info.env, then drive with a driver configured for
# info.socket and info.display
await iso.stop()
```

Each isolated desktop gets a unique socket so a crashed daemon cannot leave a
stale path that a later `cua-driver mcp` connects to. The fixture waits for
`cua-driver status --socket ...` before returning.

---

## 8. Troubleshooting

| Symptom | Cause | Fix |
| --- | --- | --- |
| `AT-SPI bus: org.a11y.Bus not reachable` | No session bus, or `gdbus` missing | Install `at-spi2-core`, `dbus-x11`, `libglib2.0-bin`; run inside a graphical session |
| `X11 connection: Authorization required` | X server has access control | Use `Xvfb ... -ac` for isolated tests, or run in the real user session |
| `no Cua Driver daemon listening on ...sock` | Stale socket or daemon not ready | Remove the stale socket; use a unique socket; wait for `cua-driver status --socket` |
| Only a `window` node in the tree | App registered with AT-SPI too late, or is GTK4/Electron without the a11y flag | Re-observe after a short wait; ensure the driver sets `org.a11y.Status`; prefer a GTK3 app for tests |
| `Background delivery is not available` | Toolkit/canvas has no focus-free input backend | Use foreground with approval, or an app with a real AT-SPI action |
| `StaleSnapshot` | Token from a superseded observation | Re-observe; never reuse a token across actions |

---

## 9. Legacy loop status

This repository had no computer-use implementation before this work, so there was
no legacy screenshot → click loop to delete. The only desktop input path now is
`partner_bot.computer_use` → `cua-driver`; the new code never captures a full-screen
screenshot per action and never uses global screen coordinates.
