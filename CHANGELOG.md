# Changelog

## 0.1.0 — 2026-12-09

### Computer use

- Added `partner_bot.computer_use`: a background, tree-first Linux desktop backend
  built on `cua-driver` (MIT), the same MCP driver Hermes uses.
- Element-token actions with window-scoped input; no cursor warp or focus change
  on the supported X11/XWayland path.
- Snapshot cache with generation-based stale-token detection and a bounded element
  budget.
- Explicit action ladder: element background, `set_value`, pixel background,
  browser/CDP, then approval-gated foreground.
- Postconditions and verification: `verified`, `unverified`, `failed`; an action
  is never reported as verified from a dispatch acknowledgement.
- App allow/deny policy, foreground approval gate, rate limiting, single-writer
  input lease, and redacted JSONL audit.
- Optional Playwright browser routing for web tasks.
- Isolated Xvfb + private D-Bus + private driver socket mode.
- `partner-bot-computer-use` CLI (`doctor`, `windows`, `apps`, `observe`, `click`,
  `type`, `demo`).
- Linux installer, optional systemd user unit, and desktop acceptance harness.

### Known limits

- The cua-driver Linux backend is pre-release; X11/XWayland is the supported path.
- Native Wayland has no per-window background input; the product refuses rather
  than silently escalating.
- FileMonitor (phase 1) is still specification-only.
