#!/usr/bin/env bash
# Run the real-desktop acceptance suite.
# Each test fixture creates its own Xvfb display and private D-Bus session, so no
# outer xvfb-run/dbus-run-session wrapper is needed (and nesting them is fragile).
set -euo pipefail
cd "$(dirname "$0")/.."

export PARTNER_BOT_ACCEPTANCE=1
exec python3 -m pytest -q -m desktop tests/acceptance "$@"
