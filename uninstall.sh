#!/usr/bin/env bash
set -euo pipefail

# Universal Linux uninstaller for THERM
APP_HOME="${XDG_DATA_HOME:-$HOME/.local/share}/therm"
BIN_FILE="$HOME/.local/bin/therm"
APPS_FILE="${XDG_DATA_HOME:-$HOME/.local/share}/applications/thermal-monitor.desktop"
DESKTOP_DIR="$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")"

echo "==> Removing user files..."
rm -rf "$APP_HOME" "$BIN_FILE" "$APPS_FILE" "$DESKTOP_DIR/THERM.desktop"
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "${XDG_DATA_HOME:-$HOME/.local/share}/applications" 2>/dev/null || true

if [ -f /usr/local/bin/therm-profile-ctl ] || [ -f /etc/systemd/system/therm-thermal-guard.service ]; then
  echo "==> Removing system profile services (requires sudo)..."
  sudo systemctl disable --now therm-thermal-guard.service 2>/dev/null || true
  sudo rm -f \
    /etc/systemd/system/therm-thermal-guard.service \
    /usr/local/bin/therm-thermal-guard.py \
    /usr/local/bin/therm-profile-ctl \
    /usr/share/polkit-1/actions/local.therm.profile.policy \
    /var/lib/therm-profile
  sudo systemctl daemon-reload
fi

echo "THERM uninstalled."
