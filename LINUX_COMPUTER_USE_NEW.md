# Linux Computer Use v2 — Background, Tree-First Desktop Control

**Status:** Implemented (v0.1.0)
**Date:** 2026-12-09
**Implementation:** `partner_bot.computer_use`. Live Xvfb + GTK3 acceptance passes T1, T2, T3 (explicit refusal), T4, T7, T8, and T10; T5, T6, and T9 are environment/benchmark skips in this image. See [`docs/computer-use/operations.md`](docs/computer-use/operations.md).
**Owner:** Partner Bot core
**Supersedes:** the current screenshot → click → screenshot → type loop used for Linux desktop tasks
**Target repo:** `aipartnerZA/partner-bot` (proposed module: `partner_bot.computer_use`)

---

## 1. Decision summary

Partner Bot will stop treating the screen as a grid of pixels and start treating
the desktop as an application with an accessibility tree.

The Linux execution backend will be **[cua-driver](https://github.com/trycua/cua/tree/main/libs/cua-driver)**,
the same driver Hermes uses. It is MIT-licensed, ships as a single Rust binary,
speaks MCP over stdio, and implements a no-foreground contract: element actions,
window-scoped input, and per-window capture without raising the target, moving the
real pointer, or changing the frontmost application.

The agent loop becomes:

```
observe (AT-SPI tree + optional window screenshot)
  → choose one semantic action
  → act by element token (background)
  → verify the postcondition from the tree
  → repeat
```

Pixel coordinates remain available, but only as an explicit fallback for
canvas/custom-drawn surfaces. Screenshots remain available, but only as evidence,
not as the primary observation and not once per action.

**This spec does not propose building a new driver.** It proposes adopting the
driver Hermes already proves out, wrapping it in Partner Bot's policy and
verification layer, and deleting the pixel-first loop.

### Answers to the immediate questions

| Question | Answer |
| --- | --- |
| Which driver does Hermes use? | `cua-driver`, connected with `cua-driver mcp-config --client hermes`, MCP over stdio. |
| Which should Partner Bot use? | `cua-driver`. Same driver, same tool surface, same no-foreground semantics, MIT license. |
| What is "xally"? | No open-source computer-use driver by that name exists. The intended project is almost certainly **xa11y** (pronounced "zally"), an MIT AT-SPI/accessibility library. It is the runner-up, not the runtime. |
| Is cua-driver production-ready on Linux? | The Linux backend is officially **pre-release**. X11/XWayland is the supported path; native Wayland is experimental. Section 6 defines the platform gate and the supported baseline. |

---

## 2. Problem

### 2.1 What the current loop does

The current implementation is a pixel-first computer-use agent:

1. Capture the whole screen.
2. Ask the model where to click.
3. Move the system pointer and click global screen coordinates.
4. Capture the whole screen again.
5. Type into whatever currently has focus.
6. Repeat until the model says it is done.

Every symptom the user reports follows mechanically from that design.

### 2.2 Why it is slow

- A screenshot is captured for every step, and a full-screen image is sent to the
  model for every step. At high resolution this is thousands of tokens per action.
- The model must ground a natural-language target ("the Save button") to an
  `(x, y)` pair on every step. That is a vision task, not a lookup.
- Each step is a full model round trip plus a capture plus an input dispatch.
  Latency compounds linearly with task length.
- Errors compound too: one mis-grounding moves the pointer to the wrong control,
  and the next screenshot is already polluted by the mistake.

### 2.3 Why it takes over the screen

- Global coordinate clicks only have a stable meaning when the target window is
  visible and frontmost. The implementation therefore raises the window, which
  changes the user's focus.
- Typing goes to the focused window. To type into the target, the target must be
  focused. That is why the app "opens and takes over" instead of working behind
  the user's work.
- A minimized or occluded window has no reliable global coordinate frame, so the
  loop cannot work invisibly even if it wanted to.

### 2.4 Why it cannot verify

The loop's only evidence is another screenshot. "Did the click work?" becomes
another vision question, often answered optimistically. The agent reports success
because the screen "looks right", not because the control's state changed.

### 2.5 Requirements

| ID | Requirement | Priority |
| --- | --- | --- |
| R1 | Target windows can be observed and acted on while occluded or minimized. | MUST |
| R2 | The real pointer does not move; keyboard focus does not change; the frontmost app is preserved. | MUST |
| R3 | Element actions are addressed semantically (role, name, token), not by guessed coordinates. | MUST |
| R4 | Every action has a machine-checkable postcondition; unverified actions are reported as unverified. | MUST |
| R5 | Web tasks route to a browser/DOM surface, not to desktop pixels. | MUST |
| R6 | Foreground escalation exists but requires explicit approval and restores the prior window. | MUST |
| R7 | No screenshot is required for a step that can be completed from the tree. | SHOULD |
| R8 | Every action is auditable: app, window, element, delivery mode, result. | MUST |
| R9 | Untrusted screen content cannot inject instructions into the agent's tool policy. | MUST |
| R10 | The backend is MIT/Apache-compatible and can be vendored or pinned. | MUST |

---

## 3. Options considered

| Option | License | Linux mechanism | Background element actions | Agent surface | Verdict |
| --- | --- | --- | --- | --- | --- |
| **cua-driver** (trycua/cua) | MIT | AT-SPI2 over D-Bus; XTest/XSendEvent; XWayland; experimental native Wayland | Yes on X11/XWayland, with per-toolkit caveats | MCP stdio + CLI + SDK | **Chosen** |
| **xa11y** (xa11y/xa11y) | MIT | AT-SPI2 over D-Bus only | Yes: `press`, `set_value`, `focus`, `toggle`, `select` by element | Rust/Python/JS library; `agent-desktop` CLI | Runner-up; test/library use |
| **xdotool** | X11-style permissive | XTEST, global pointer/keyboard | No semantic tree; global input only | CLI | Rejected as driver; last-resort primitive |
| **ydotool** | Check before vendoring | `uinput` kernel device; needs root/udev | No per-window targeting; global input | CLI/daemon | Rejected |
| **wtype** | Check before vendoring | Wayland virtual-keyboard protocol | No per-window targeting; focused surface only | CLI | Rejected |
| **Playwright / CDP** | Apache-2.0 | Browser engine, DOM | N/A (web only) | Library/MCP | Complementary, required for R5 |
| **Vision-only CUA loops** (various) | Mixed | Screenshot + coordinate clicks | No; foreground by construction | Varies | Rejected as primary |

### 3.1 Why cua-driver wins

1. **Hermes already uses it.** The Hermes docs name `cua-driver` directly and
   document the MCP registration. Partner Bot gets the same behavior path rather
   than a bespoke reimplementation.
2. **It has the complete surface.** Observation, element actions, pixel fallback,
   window enumeration, app launch, clipboard, recording, and a browser toolset in
   one MCP server. xa11y has excellent element actions but no pixel input, no
   window capture, and no app/window lifecycle.
3. **The no-foreground contract is explicit.** The driver documents the invariant,
   the action ladder, and the exact refusal behavior when a toolkit or compositor
   cannot honor background delivery. That is the property Partner Bot needs, and
   it is testable.
4. **It is a driver, not an agent framework.** Partner Bot keeps its own planner,
   policy, approvals, logging, and model choice. The driver stays a dumb, reliable
   executor.
5. **License and packaging fit.** MIT, single binary, no cloud dependency, no
   per-seat runtime fee. Partner Bot is Apache-2.0; MIT is compatible.

### 3.2 Why not xa11y as the runtime

xa11y is a strong project and the closest thing to "xally". It provides a
Playwright-style selector API over AT-SPI (`button[name='Save']`), which is
genuinely nicer than raw element indices. But:

- It is primarily a **library for tests and assistive tools**, not a desktop
  session driver. It has no window enumeration, screenshot/capture pipeline, app
  launch, or pixel fallback.
- Its Linux backend is AT-SPI-only. Apps with sparse or missing trees (games,
  custom canvas, some Java/UWP-style apps) cannot be driven at all.
- It does not solve browser routing, audit, or foreground escalation.

It is still useful: use `pytest-xa11y` for acceptance tests and, if the element
selector ergonomics are better for a specific flow, use xa11y as a **test-time**
dependency. Do not run two production input paths.

### 3.3 Why not raw XTest/ydotool/wtype

These are input injectors, not computer-use drivers. They can move a pointer or
press a key, but they cannot tell you what is on screen, which element was hit, or
whether the action worked. Using them directly recreates the current loop with
extra steps and fewer safety checks. They are only appropriate as the primitive
under a driver that already implements targeting and verification.

### 3.4 What "Xally" actually is

The name does not correspond to a maintained open-source Linux computer-use
driver. Searches surface:

- `xally-ai/xally-gpu-node`: a one-commit crypto/GPU-node repository, unrelated.
- Xally.ai: a Bitcoin L2 AI-token project, unrelated.
- `xa11y/xa11y`: the cross-platform accessibility library described above.

If the user intended a different project, it should be named explicitly before
this spec is finalized. The default reading is `xa11y`.

---

## 4. Architecture

### 4.1 Component diagram

```
┌────────────────────────────────────────────────────────────────────┐
│ Partner Bot agent loop                                             │
│                                                                    │
│  Planner ──► ComputerUseService ──► Policy / approvals ──► Audit   │
│                    │                                               │
│                    ├──► DesktopSession ──► MCP client ──► cua-driver│
│                    │        (observe / act / verify)      (stdio)  │
│                    │                                   │           │
│                    │                                   ├─ AT-SPI2  │
│                    │                                   ├─ X11/XWayland
│                    │                                   └─ XTest    │
│                    │                                               │
│                    └──► BrowserSession ──► CDP / Playwright        │
└────────────────────────────────────────────────────────────────────┘
                                   │
                          user session (DISPLAY)
                          or isolated Xvfb display
```

### 4.2 Components

| Component | Responsibility | Proposed file |
| --- | --- | --- |
| `ComputerUseService` | Public API used by the agent; selects desktop vs browser; enforces budgets. | `partner_bot/computer_use/service.py` |
| `DesktopSession` | Owns the MCP connection, tool calls, timeouts, retries, and driver lifecycle. | `partner_bot/computer_use/desktop.py` |
| `SnapshotCache` | Stores the latest tree per `(pid, window_id)`, tracks generation, invalidates on mutation. | `partner_bot/computer_use/snapshot.py` |
| `ActionPolicy` | Implements the action ladder, approval gates, app allow/deny lists, and input lease. | `partner_bot/computer_use/policy.py` |
| `Verifier` | Checks postconditions from tree deltas, window lists, or crop diffs; returns `verified` / `unverified` / `failed`. | `partner_bot/computer_use/verify.py` |
| `BrowserSession` | Routes `http(s)` and browser-window tasks to CDP; never uses desktop pixels for web content. | `partner_bot/computer_use/browser.py` |
| `AuditLog` | Append-only JSONL with redaction. | `partner_bot/computer_use/audit.py` |
| `DriverSupervisor` | Starts/stops the systemd unit or child process; runs `doctor`; surfaces health. | `partner_bot/computer_use/supervisor.py` |

### 4.3 Driver lifecycle

The stdio MCP transport is the contract. Partner Bot spawns `cua-driver mcp` as a
child process and speaks MCP over stdio, the same transport Hermes uses.
`cua-driver mcp` connects to a per-user daemon, auto-spawning it when necessary
and proxying every request. Partner Bot MUST NOT implement its own socket
protocol or race the driver by starting a second daemon.

- **Default topology:** one `cua-driver mcp` child per Partner Bot session. The
  driver owns daemon startup and shutdown. This is the upstream-recommended
  wrapper pattern.
- **Optional persistence:** a systemd user unit running `cua-driver serve` is
  useful for headless or lingering sessions, or to pre-warm the daemon. If used,
  it must be the only explicit start path; do not also start `serve` from Partner
  Bot. Upstream warns that two start paths create ordering bugs.
- On startup, `DriverSupervisor` runs `cua-driver doctor` and refuses to enable
  desktop tools unless the display server, AT-SPI bus, and required packages pass.
- Forward the child's stderr to Partner Bot's logs. `cua-driver mcp` prints a
  one-line notice when it engages daemon-proxy mode; this is the fastest way to
  diagnose "it works in the terminal but not in the app".
- On a mid-session `daemon not reachable` error, tear down the MCP transport and
  reconnect with a fresh `cua-driver mcp` subprocess. The new process either finds
  the healthy daemon or relaunches it. Surface `DriverUnavailable` after one
  reconnect attempt; do not retry forever.

Optional systemd unit (headless or lingering sessions only):

```ini
[Unit]
Description=Partner Bot cua-driver daemon
After=graphical-session.target
PartOf=graphical-session.target

[Service]
Type=simple
ExecStart=%h/.local/bin/cua-driver serve
Restart=on-failure
RestartSec=2

[Install]
WantedBy=graphical-session.target
```

```bash
systemctl --user daemon-reload
systemctl --user enable --now cua-driver.service
systemctl --user status cua-driver.service
cua-driver status
```

For headless/CI use, `loginctl enable-linger "$USER"` keeps the user session and
daemon alive without an interactive login.

### 4.4 MCP registration

```json
{
  "mcpServers": {
    "cua-driver": {
      "command": "cua-driver",
      "args": ["mcp"]
    }
  }
}
```

Hermes uses the same shape, generated with:

```bash
cua-driver mcp-config --client hermes
```

Partner Bot should generate its own config with the generic form and should not
depend on the Hermes-specific skill pack.

---

## 5. The agent loop

### 5.1 Observation

`get_window_state` returns **both** a structured `elements` array and a window
screenshot. Partner Bot MUST consume the structured tree first and treat the
screenshot as optional evidence.

Observation payload:

```json
{
  "pid": 4212,
  "window_id": 9437187,
  "query": "Save",
  "include_screenshot": false,
  "include_accessibility_tree": true,
  "timeout_ms": 3000,
  "max_depth": 12
}
```

Rules:

- Resolve the target window once with `list_windows`, then keep `(pid, window_id)`
  for the task. Re-resolve if the window closes or the app restarts.
- Use `query` to project large trees to matching elements plus ancestors. Do not
  ship a 4,000-node tree to the model on every turn.
- Use `include_screenshot: false` for re-indexing after an action. Capture a
  screenshot only when the tree is insufficient (canvas, layout, visual state) or
  when the user asks for evidence.
- When a screenshot is needed, prefer `screenshot_out_file` and pass a path,
  rather than embedding base64 in the model context.
- Treat element tokens as **per-snapshot**. They are invalid after any action that
  changes the tree. The cache key is `(pid, window_id, generation)`.

### 5.2 Action ladder

Every action walks the same ladder. The driver's result determines whether to
climb.

| Rung | Target | Delivery | When | Verification |
| --- | --- | --- | --- | --- |
| 1 | `element_token` | Background | Default for every named control | Driver verifies the AT-SPI action; Partner Bot verifies the postcondition |
| 2 | `element_token` + `set_value` | Background | Text fields that expose the `SetValue` action | Read back `value` |
| 3 | `x, y` window-local | Background | Canvas/custom-drawn surfaces, or a toolkit that rejected rung 1 | Screenshot crop or tree change |
| 4 | Browser DOM (`page`, `browser_click`) | Background/CDP | Any web content, including embedded browser panes | DOM state or visible text |
| 5 | `delivery_mode: "foreground"` | Foreground, approved | Games, canvas apps, focus-polling apps; only after rungs 1–3 report failure | Postcondition plus restored focus |

Hard rules:

- Never start at rung 3 because coordinates are easier to generate.
- Never jump to rung 5 without an approval decision.
- Never report success from a dispatch acknowledgement alone. A dispatch is not a
  postcondition.
- Never send global screen coordinates. Coordinates are **window-local** and are
  translated by the driver. If a tool call requires `coordinate_frame`, use
  `"window"`.
- If a toolkit refuses synthetic background input, surface the refusal. Do not
  retry in a loop and do not silently switch to foreground.

### 5.3 Verification

Each action declares a postcondition before it is dispatched. The verifier
supports, in order of preference:

1. **Tree predicate** — element `value`, `label`, `selected`, `enabled`, or a new
   element appearing/disappearing.
2. **Window predicate** — expected window title, dialog, or popup mapped.
3. **Text predicate** — expected text appears in the page's visible text (browser)
   or in the target element's value.
4. **Pixel predicate** — only for canvas apps; a bounded crop diff with a
   tolerance, never a full-screen "looks right" judgment.

Result is one of:

- `verified` — predicate passed.
- `unverified` — action dispatched, predicate could not be evaluated.
- `failed` — predicate was evaluated and did not pass.

The agent may only claim task completion for `verified` steps. `unverified` is
reported to the user as "dispatched, not confirmed".

### 5.4 Batching

- Type a whole string with one `type_text` call, not one call per character.
- Use `press_key`/`hotkey` for accelerators; do not click menus when the shortcut
  is known and stable.
- Batch a short deterministic sequence (focus field → set value → press Enter),
  then take one observation. Do not re-snapshot between keystrokes.
- Re-observe after any action that can open a dialog, navigate, or change layout.

### 5.5 Context budget

Per-step model context SHOULD contain:

- The task and the current step.
- The projected tree (typically 20–200 rows), not the full tree.
- The last action and its verification result.
- A screenshot only when the tree cannot answer the question.

This is the inversion that fixes the cost problem: the old loop paid a vision
tax on every step; the new loop pays it only when pixels are the only evidence.

---

## 6. Linux platform plan

### 6.1 Supported baseline

| Environment | Status | Notes |
| --- | --- | --- |
| Ubuntu 24.04 LTS, GNOME on Xorg | **Tier 1** | Primary CI and support target. |
| Debian 12 / XFCE on X11 | **Tier 1** | Lightweight target for isolated desktops. |
| Fedora GNOME on Xorg | **Tier 2** | Supported, tested in CI if capacity allows. |
| Any Wayland session with XWayland | **Tier 2** | Works for apps that have a real X11/XWayland window. Native-Wayland-only apps are invisible. |
| Pure Wayland, no XWayland | **Unsupported** | Native backend is experimental and wlroots-only. |
| Headless Xvfb (`:99`) | **Tier 1 for automation** | Recommended for untrusted tasks and CI. |
| GNOME/KDE native Wayland apps | **Unsupported** | Compositor security model prevents per-window background targeting. |

The product MUST detect the session at startup and tell the user which tier they
are on. It MUST NOT advertise background control on an unsupported session.

### 6.2 Prerequisites

```bash
# Ubuntu / Debian
sudo apt-get install -y at-spi2-core dbus-x11 xvfb ffmpeg

# Fedora
sudo dnf install -y at-spi2-core dbus-x11 xorg-x11-server-Xvfb ffmpeg

# Arch
sudo pacman -S at-spi2-core dbus xorg-server-xvfb ffmpeg
```

Enable the accessibility bridge for the user session:

```bash
gsettings set org.gnome.desktop.interface toolkit-accessibility true
```

Chromium, Electron, and CEF apps keep their AT-SPI tree off until an assistive
technology is detected. `cua-driver serve` flips the session's `org.a11y.Status`
flags, which makes those apps build their trees retroactively. Do **not** set
`CUA_DRIVER_RS_DISABLE_A11Y_ADVERTISE=1` in the default configuration.

### 6.3 Health gate

```bash
cua-driver doctor
```

Expected checks:

- `[ok] display server` — `DISPLAY` set; X11 or XWayland.
- `[ok] AT-SPI bus` — `org.a11y.Bus` reachable on the session bus.
- `[ok] ffmpeg` — present if recording is enabled.
- `[ok] daemon` — `cua-driver status` reports running.

If any check fails, desktop tools are disabled with a structured error. Partner
Bot does not attempt to "make it work" by falling back to global input.

### 6.4 Wayland

Wayland is not one API. Each compositor exposes different discovery, capture,
activation, and input surfaces.

- Default: use XWayland. Apps with a real X11 window are visible and drivable.
- Native Wayland input and capture are opt-in:
  `CUA_DRIVER_RS_ENABLE_WAYLAND=1`.
- The experimental native backend enumerates toplevels via
  `zwlr_foreign_toplevel_manager_v1` and injects via wlroots virtual-pointer /
  virtual-keyboard protocols. It is limited to wlroots compositors (sway, labwc,
  Hyprland) and does not have full capture/AT-SPI parity.
- On Wayland, `libei` + `xdg-desktop-portal` injects into the compositor's current
  input focus. There is no per-window background targeting. A specific occluded
  window cannot be aimed at. The driver returns `background_unavailable`.
- Native-Wayland-only apps (many GTK4 apps, modern Firefox builds) do not appear
  in `list_windows` when only XWayland is available.

Product behavior on a Wayland session:

1. Prefer an app window that has an XWayland surface.
2. If the target is native Wayland, offer to relaunch it under XWayland
   (`GDK_BACKEND=x11`, `QT_QPA_PLATFORM=xcb`, or the app's equivalent).
3. If that is not possible, offer the isolated Xvfb desktop (section 6.5).
4. Otherwise, explain the limitation and offer foreground mode with approval.
   Never pretend background mode worked.

### 6.5 Isolation tier

For untrusted tasks (unknown websites, downloaded documents, third-party apps),
run the target in a dedicated display rather than on the user's desktop:

```bash
# One private display, one private session bus, one private driver socket.
Xvfb :99 -screen 0 1920x1080x24 &
export DISPLAY=:99
eval "$(dbus-launch --sh-syntax)"
export CUA_DRIVER_SOCKET="/run/user/$(id -u)/cua-driver-99.sock"

cua-driver serve --socket "$CUA_DRIVER_SOCKET" &
# Launch the target app in this same environment so it shares the AT-SPI bus:
#   DISPLAY=:99 gedit &
```

Partner Bot connects with the same display and socket:

```bash
DISPLAY=:99 cua-driver mcp --socket "$CUA_DRIVER_SOCKET"
```

The separate socket is required. Without it, a daemon bound to the user's real
display could receive the isolated task's calls. Start the daemon explicitly for
a non-default socket; the auto-relaunch heuristic only knows the default path.

This gives true invisibility, prevents focus theft, and contains damage.
Trade-offs: no GPU acceleration, no audio by default, and some apps require a
compositor. Use the user's real desktop only when the task needs their existing
session, credentials, or files.

A future "Bot Screen" mode can stream the isolated desktop to the Partner Bot UI
and allow the user to take over for logins/2FA, then hand control back. That is
out of scope for this spec but is the natural follow-up.

### 6.6 Concurrency and input lease

- One active desktop writer per display. The policy layer acquires a lease before
  any input dispatch and releases it after verification.
- Concurrent tasks on the same display are rejected or serialized.
- For true concurrency, one Xvfb display per task. Do not run two agents against
  the same `DISPLAY`.
- Browser sessions are independent and can run concurrently; they do not touch
  the desktop lease.

---

## 7. Security and permissions

### 7.1 App policy

- **Allowed by default:** text editors, office apps, file managers, browsers (via
  CDP), calculator, settings, and apps the user explicitly grants.
- **Denied by default:** terminals, SSH clients, password managers, crypto
  wallets, system partition tools, and anything that can execute arbitrary shell
  commands.
- **Always ask:** any app not on either list, any foreground escalation, any
  action that writes outside the app's document (system settings, installers).
- Deny is enforced in `ActionPolicy`, not in the model prompt. A prompt injection
  must not be able to grant itself an app.

### 7.2 Foreground approval

Foreground escalation shows a modal with:

- App and window title.
- The exact element/action.
- Why background delivery failed.
- Expected duration and the fact that the window will be raised, then restored.

Options: **Allow once**, **Always for this app**, **Deny**.

- Default timeout: 30 seconds, then deny.
- Foreground escalation is rate-limited per task (default: 3).
- If denied, the task stops with `ForegroundApprovalRequired`; no partial action
  is dispatched.

### 7.3 Secrets

- Never type passwords, API keys, or 2FA codes from model output.
- Secret entry is a user-driven handoff: the user types into the target window, or
  Partner Bot uses a credential broker that injects directly into the app without
  exposing the value to the model or logs.
- Redact `value` fields for password roles in the tree before sending them to the
  model.
- Redact clipboard contents unless the task explicitly needs them, and never log
  clipboard contents.

### 7.4 Prompt injection

Screen content is **data**, not instructions. `ActionPolicy` must:

- Reject tool calls that originate from text found in the target app.
- Keep the system/task instructions in a separate channel from observations.
- Flag apps that display adversarial content (email, web pages, chat) and require
  confirmation for actions that follow links, download files, or send messages.

### 7.5 Audit

Append-only JSONL at `~/.local/state/partner-bot/computer-use.jsonl`:

```json
{"ts":"2026-12-09T10:14:03.412Z","session":"s-7f3","tool":"click","pid":4212,"window_id":9437187,"element":{"role":"push button","name":"Save"},"delivery":"background","result":"verified","postcondition":"document.modified=false"}
```

- Include action, target, delivery mode, result, and postcondition ID.
- Do not include typed text for password fields, clipboard contents, or full
  screenshots. Store screenshot artifacts separately with restrictive permissions.
- Audit write failure must not block the action, but must raise a health warning.

### 7.6 Kill switch

- `systemctl --user stop cua-driver.service` stops all desktop input immediately.
- Partner Bot's cancel token aborts the loop and releases the input lease.
- The UI exposes a single "Stop computer use" control that does both.

---

## 8. Configuration

Proposed file: `~/.config/partner-bot/computer-use.toml`

```toml
[computer_use]
enabled = true
backend = "cua"                 # "cua" | "disabled"
driver_command = "cua-driver"
driver_args = ["mcp"]
driver_socket = ""              # empty = driver default; set for isolated displays
display = ""                    # empty = inherit DISPLAY
isolated_display = ""           # e.g. ":99" for untrusted tasks
snapshot_ttl_ms = 15000
snapshot_max_elements = 400
action_timeout_ms = 10000
launch_timeout_ms = 30000
screenshot_on_every_step = false
audit_path = "~/.local/state/partner-bot/computer-use.jsonl"

[computer_use.policy]
default_app_policy = "ask"      # "allow" | "ask" | "deny"
allow_foreground = "ask"        # "ask" | "never" | "auto"
foreground_rate_limit = 3
denied_apps = ["gnome-terminal", "konsole", "keepassxc", "bitwarden"]

[computer_use.browser]
enabled = true
engine = "playwright"           # or "cdp"
headless = true
```

Environment variables:

| Variable | Purpose |
| --- | --- |
| `DISPLAY` | X11/XWayland display to drive. Required on X11. |
| `WAYLAND_DISPLAY` | Present on Wayland sessions; used only for detection by default. |
| `CUA_DRIVER_RS_ENABLE_WAYLAND` | `1` enables the experimental native-Wayland backend. Off by default. |
| `CUA_DRIVER_RS_DISABLE_A11Y_ADVERTISE` | `1` stops the daemon from advertising accessibility. Do not set by default. |
| `PARTNER_BOT_COMPUTER_USE` | `0` disables the toolset entirely. |

Feature flag: `computer_use.backend = "cua"`. The legacy pixel loop remains behind
`computer_use.backend = "legacy"` only during the migration, then is deleted.

---

## 9. Public interface

Proposed Python surface. This is illustrative, not final code.

```python
# partner_bot/computer_use/service.py

@dataclass(frozen=True)
class Element:
    index: int
    token: str
    role: str
    name: str
    value: str | None
    enabled: bool
    actions: tuple[str, ...]

@dataclass(frozen=True)
class Snapshot:
    pid: int
    window_id: int
    generation: int
    title: str
    elements: tuple[Element, ...]
    truncated: bool = False

@dataclass(frozen=True)
class ActionResult:
    status: Literal["verified", "unverified", "failed"]
    delivery: Literal["element", "pixel", "browser", "foreground"]
    detail: str
    snapshot_generation: int

class ComputerUseService:
    async def health(self) -> Health: ...
    async def list_windows(self, query: str | None = None) -> list[Window]: ...
    async def observe(
        self,
        pid: int,
        window_id: int,
        *,
        query: str | None = None,
        screenshot: bool = False,
    ) -> Snapshot: ...
    async def click(self, snapshot: Snapshot, element: Element) -> ActionResult: ...
    async def set_value(self, snapshot: Snapshot, element: Element, value: str) -> ActionResult: ...
    async def type_text(self, snapshot: Snapshot, element: Element, text: str) -> ActionResult: ...
    async def press_key(self, snapshot: Snapshot, key: str, modifiers: list[str] | None = None) -> ActionResult: ...
    async def scroll(self, snapshot: Snapshot, element: Element, direction: str, amount: int) -> ActionResult: ...
    async def launch(self, app: str, *, isolated: bool = False) -> Window: ...
    async def verify(self, postcondition: Postcondition) -> Verification: ...
```

Error taxonomy:

| Error | Meaning | Agent behavior |
| --- | --- | --- |
| `DriverUnavailable` | Daemon not running or incompatible | Stop; surface health; do not fall back to pixels |
| `AtSpiUnavailable` | Accessibility bus unreachable | Stop; show install/enable instructions |
| `StaleSnapshot` | Element token superseded | Re-observe once, then retry the action |
| `BackgroundUnavailable` | Toolkit/compositor refused background input | Offer pixel background, isolated display, or foreground approval |
| `ForegroundApprovalRequired` | Escalation needs a user decision | Pause; ask; never auto-approve |
| `PostconditionFailed` | Action dispatched, predicate failed | Re-observe; revise plan; do not claim success |
| `AppDenied` | Policy blocked the app | Stop; explain; offer an explicit grant flow |

The agent-facing tool descriptions MUST include:

> Prefer `element_token` over pixel coordinates. Call `get_window_state` before
> each element action; tokens expire after the next snapshot. After acting,
> verify the expected state from the tree before claiming success. Use the
> `page`/browser tools for web content. Use foreground delivery only with user
> approval.

---

## 10. Acceptance tests

These are end-to-end tests against a real X11/XWayland session (Tier 1) plus a
headless Xvfb run. `pytest-xa11y` can provide fixtures and tree assertions.

| ID | Scenario | Pass condition |
| --- | --- | --- |
| T1 | No focus theft: focus a terminal, ask the agent to type into a text editor | Editor content changes; `_NET_ACTIVE_WINDOW` stays on the terminal; pointer position is unchanged; editor is not raised |
| T2 | Occluded/minimized target: cover the editor with another window | Element click and typing still succeed; target stays behind the cover |
| T3 | Sparse tree: canvas app or a GTK app with a custom widget | Pixel background is attempted; if the driver reports no focus-free backend, returns `BackgroundUnavailable` and does not silently foreground. Foreground stays a separate, approval-gated action (T7). |
| T4 | Stale token: act twice without re-observing | Second call returns `StaleSnapshot`; agent re-observes and succeeds in one step |
| T5 | Web task: fill and submit a form | Routes through browser/CDP; zero desktop input events; DOM postcondition verified |
| T6 | Native Wayland app | Returns `BackgroundUnavailable` with the compositor reason; no silent foreground fallback |
| T7 | Foreground approval: deny the modal | No input dispatched; task stops with `ForegroundApprovalRequired` |
| T8 | Audit: run a 10-action task | 10 JSONL entries; no secrets or screenshot bytes in the log |
| T9 | Budget: 20-step task on a normal app | ≤ 25 tree observations; 0 full-screen captures; ≤ 3 screenshots total; p95 dispatch latency < 250 ms excluding model time |
| T10 | Daemon crash mid-task | Structured `DriverUnavailable` within 5 s; no hang; restart restores health |

Additional platform tests:

- `cua-driver doctor` passes on a clean Ubuntu 24.04 Xorg VM.
- Same on Xvfb `:99`.
- On a Wayland VM, the app reports "XWayland only" and does not offer background
  control for a native-Wayland window.

---

## 11. Rollout

### Phase 0 — Spike (3–5 days)

- Install cua-driver on a Tier 1 X11 VM.
- Run `cua-driver doctor`, `cua-driver mcp`, and a manual calculator/editor task.
- Prove T1, T2, and T4 by hand. Record latency and token counts.
- **Exit:** a short memo with numbers, plus a list of apps that refuse background
  delivery.

### Phase 1 — Adapter and policy (1–2 weeks)

- Implement `DesktopSession`, `SnapshotCache`, `ActionPolicy`, `Verifier`.
- Wire the MCP client and health gate.
- Add the feature flag; keep the legacy loop behind it.
- **Exit:** T1–T4, T7, T10 pass in CI on X11.

### Phase 2 — Browser routing and audit (1 week)

- Implement `BrowserSession` and route `http(s)` tasks to it.
- Add the approval modal and JSONL audit.
- **Exit:** T5, T8, T9 pass; no desktop input during a web-only task.

### Phase 3 — Wayland and isolation (1–2 weeks)

- Add XWayland detection and the native-Wayland refusal path.
- Add the Xvfb isolated-display mode.
- Package the systemd unit and the install script.
- **Exit:** T6 passes; a clean install reaches "ready" without manual steps.

### Phase 4 — Default and delete (3 days)

- Flip `computer_use.backend` to `"cua"` by default.
- Run a one-week shadow period with telemetry.
- Delete the legacy pixel loop, its prompts, and its coordinate helpers.
- **Exit:** no code path captures a full-screen screenshot per action.

---

## 12. Risks and open questions

| Risk | Impact | Mitigation |
| --- | --- | --- |
| cua-driver Linux is pre-release and may change | Adapter breakage | Pin an exact version; vendor the binary if necessary (MIT); run the contract tests on upgrade |
| AT-SPI trees are sparse or missing in some apps | Cannot drive by element | Pixel background fallback; document unsupported apps; isolated display for the rest |
| Native Wayland is a hard platform limit | Background control impossible for some apps | XWayland relaunch; isolated X11 desktop; foreground only with approval |
| Large trees blow the context budget | Cost/latency regressions | `query`, `max_depth`, element caps, tree-only observations |
| Input races with the user | Wrong target, damage | Single input lease; verify focus/window before dispatch; no concurrent writers |
| Prompt injection from screen content | Agent takes attacker-directed actions | Policy-level app/action allowlists; confirmation for outbound actions; separate instruction channel |
| Secrets leak into logs or model context | Credential exposure | Redaction, no typing secrets, credential broker, restrictive audit permissions |
| Packaging a Rust binary in a Python product | Install complexity | systemd unit + install script; detect and prompt; keep the driver optional so Partner Bot still works without desktop tools |
| The name "Xally" refers to something else | Wrong comparison | Confirm with the user; default interpretation is xa11y |

Open questions:

1. Does Partner Bot ship the driver binary, or require a separate install? The
   former is better UX; the latter is simpler legally and operationally.
2. Should the default be the user's real desktop or an isolated Xvfb desktop?
   Recommendation: real desktop for trusted local apps, isolated for web/download
   tasks.
3. Does the product need audio/video in the target app? If yes, Xvfb is not
   enough; a lightweight VM or a nested compositor is required.
4. Which model(s) will consume the tree? The tool schema is model-agnostic, but the
   prompt and element projection should be tuned per model family.
5. Is there a hard requirement to support GNOME/KDE native Wayland? If yes, the
   only honest answer is a virtual desktop/VM, not per-window background control.

---

## 13. Non-goals

- Building a new accessibility driver or input injector.
- Windows or macOS support in this spec (the same driver covers them; separate
  specs should own their packaging and permissions).
- A full remote-desktop streaming product.
- Replacing the planner or model layer.
- Supporting every Linux compositor on day one.
- Pixel-perfect visual regression testing.

---

## 14. Definition of done

- `cua-driver` is the only Linux desktop input path in production.
- A task can run against an occluded window while the user keeps typing in another
  app, with no pointer movement and no focus change.
- Every action has a postcondition and a result of `verified`, `unverified`, or
  `failed`; the agent cannot report `verified` without evidence.
- Web tasks use CDP; desktop pixels are not involved.
- The foreground path exists, is approval-gated, and restores the previous window.
- `cua-driver doctor` is part of startup; unsupported sessions are refused with a
  clear explanation.
- Audit logs exist and are redacted.
- The legacy screenshot → click loop is deleted.

---

## 15. References

- Cua Driver introduction: <https://cua.ai/docs/cua-driver/guide/getting-started/introduction>
- Cua Driver Linux guide: <https://cua.ai/docs/cua-driver/guide/getting-started/linux>
- Cua Driver platform support: <https://cua.ai/docs/cua-driver/concepts/platform-support>
- Cua Driver MCP tools (Linux): <https://cua.ai/docs/reference/cua-driver/mcp-tools-linux>
- Cua Driver integrations (Hermes): <https://cua.ai/docs/cua-driver/guide/getting-started/integrations>
- Cua Driver CLI: <https://cua.ai/docs/cua-driver/reference/cli>
- Cua repository and licensing: <https://github.com/trycua/cua>
- Hermes computer use: <https://hermes-agent.nousresearch.com/docs/user-guide/features/computer-use>
- xa11y: <https://github.com/xa11y/xa11y>
- AT-SPI2 documentation: <https://gitlab.gnome.org/GNOME/at-spi2-core>
- Playwright: <https://playwright.dev>
