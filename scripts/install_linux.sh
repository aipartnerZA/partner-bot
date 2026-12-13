#!/usr/bin/env bash
# Partner Bot Linux computer-use installer.
#
# Installs AT-SPI, D-Bus, Xvfb, and ffmpeg, then installs cua-driver and runs its
# doctor. Optionally installs the systemd user unit. Run as your normal user; the
# script uses sudo for package installation when it is not already root.
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WITH_SYSTEMD=0
if [[ "${1:-}" == "--systemd" ]]; then
  WITH_SYSTEMD=1
fi

SUDO=""
if [[ "$(id -u)" -ne 0 ]]; then
  SUDO="sudo"
fi

install_packages() {
  if command -v apt-get >/dev/null 2>&1; then
    $SUDO apt-get update
    $SUDO apt-get install -y at-spi2-core dbus-x11 xvfb ffmpeg
  elif command -v dnf >/dev/null 2>&1; then
    $SUDO dnf install -y at-spi2-core dbus-x11 xorg-x11-server-Xvfb ffmpeg
  elif command -v pacman >/dev/null 2>&1; then
    $SUDO pacman -S --needed --noconfirm at-spi2-core dbus xorg-server-xvfb ffmpeg
  else
    echo "warning: no supported package manager found; install at-spi2-core, dbus, xvfb, ffmpeg manually" >&2
  fi
}

install_packages

if ! command -v cua-driver >/dev/null 2>&1; then
  curl -fsSL https://cua.ai/driver/install.sh | bash
  export PATH="$HOME/.local/bin:$PATH"
fi

if ! command -v cua-driver >/dev/null 2>&1; then
  echo "error: cua-driver is still not on PATH; add \$HOME/.local/bin to PATH" >&2
  exit 1
fi

echo "== cua-driver version =="
cua-driver --version || true

echo "== cua-driver doctor =="
if ! cua-driver doctor; then
  echo "doctor reported a failure; fix the checks above before using desktop tools" >&2
fi

if [[ "$WITH_SYSTEMD" -eq 1 ]]; then
  UNIT_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
  mkdir -p "$UNIT_DIR"
  install -m 0644 "$ROOT/packaging/cua-driver.service" "$UNIT_DIR/cua-driver.service"
  systemctl --user daemon-reload
  systemctl --user enable --now cua-driver.service
  systemctl --user status --no-pager cua-driver.service || true
fi

cat <<'EOF'

Next:
  1. Ensure the graphical session has accessibility enabled (GNOME):
       gsettings set org.gnome.desktop.interface toolkit-accessibility true
  2. Confirm: cua-driver doctor
  3. Try:     partner-bot-computer-use doctor
              partner-bot-computer-use demo

Wayland: cua-driver defaults to XWayland. Native Wayland is experimental and cannot
provide per-window background input; use an X11 session or the isolated Xvfb mode.
EOF
