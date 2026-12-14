#!/usr/bin/env bash
set -euo pipefail

# Universal Linux installer for THERM
# Usage:
#   ./install.sh                  # User-space install (app + menu + desktop shortcut)
#   ./install.sh --with-profiles  # Also installs system profile switcher + thermal guard (uses sudo)
#   ./install.sh --no-desktop     # Skip Desktop shortcut

WITH_PROFILES=0
CREATE_DESKTOP=1

for arg in "$@"; do
  case "$arg" in
    --with-profiles) WITH_PROFILES=1 ;;
    --no-desktop)    CREATE_DESKTOP=0 ;;
    -h|--help)
      echo "Usage: ./install.sh [--with-profiles] [--no-desktop]"
      exit 0
      ;;
    *)
      echo "Unknown option: $arg" >&2
      exit 2
      ;;
  esac
done

SRC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_HOME="${XDG_DATA_HOME:-$HOME/.local/share}/therm"
BIN_DIR="$HOME/.local/bin"
APPS_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
DESKTOP_DIR="$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")"

echo "==> Checking Python dependencies..."
MISSING=()
python3 -c "import PyQt6" 2>/dev/null || MISSING+=("PyQt6")
python3 -c "import psutil" 2>/dev/null || MISSING+=("psutil")

if [ ${#MISSING[@]} -gt 0 ]; then
  echo "Missing Python packages: ${MISSING[*]}"
  echo "Install them with your distro package manager or pip:"
  if command -v dnf >/dev/null 2>&1; then
    echo "  sudo dnf install python3-pyqt6 python3-psutil lm_sensors"
  elif command -v apt >/dev/null 2>&1; then
    echo "  sudo apt install python3-pyqt6 python3-psutil lm-sensors"
  elif command -v pacman >/dev/null 2>&1; then
    echo "  sudo pacman -S python-pyqt6 python-psutil lm_sensors"
  elif command -v zypper >/dev/null 2>&1; then
    echo "  sudo zypper install python3-qt6 python3-psutil sensors"
  else
    echo "  pip install --user PyQt6 psutil"
  fi
  exit 1
fi

echo "==> Installing THERM into $APP_HOME..."
mkdir -p "$APP_HOME" "$BIN_DIR" "$APPS_DIR"
rm -rf "$APP_HOME/therm" "$APP_HOME/assets"
cp -r "$SRC_DIR/therm" "$APP_HOME/therm"
cp -r "$SRC_DIR/assets" "$APP_HOME/assets"
cp "$SRC_DIR/main.py" "$APP_HOME/main.py"

cat > "$BIN_DIR/therm" <<EOF
#!/usr/bin/env bash
set -euo pipefail
exec /usr/bin/python3 "$APP_HOME/main.py" "\$@"
EOF
chmod +x "$BIN_DIR/therm"

DESKTOP_CONTENT="$(sed \
  -e "s|@EXEC_PATH@|$BIN_DIR/therm|g" \
  -e "s|@ICON_PATH@|$APP_HOME/assets/icon.svg|g" \
  "$SRC_DIR/system/therm.desktop.in")"

printf '%s\n' "$DESKTOP_CONTENT" > "$APPS_DIR/thermal-monitor.desktop"
chmod +x "$APPS_DIR/thermal-monitor.desktop"
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$APPS_DIR" 2>/dev/null || true

if [ "$CREATE_DESKTOP" -eq 1 ] && [ -d "$DESKTOP_DIR" ]; then
  SHORTCUT="$DESKTOP_DIR/THERM.desktop"
  printf '%s\n' "$DESKTOP_CONTENT" > "$SHORTCUT"
  chmod +x "$SHORTCUT"
  # Mark trusted on GNOME if gio is available
  command -v gio >/dev/null 2>&1 && gio set "$SHORTCUT" metadata::trusted true 2>/dev/null || true
  echo "==> Desktop shortcut created: $SHORTCUT"
fi

if [ "$WITH_PROFILES" -eq 1 ]; then
  echo "==> Installing system profile controller & thermal guard (requires sudo)..."
  sudo install -m 0755 "$SRC_DIR/system/therm-profile-ctl" /usr/local/bin/therm-profile-ctl
  sudo install -m 0644 "$SRC_DIR/system/local.therm.profile.policy" /usr/share/polkit-1/actions/local.therm.profile.policy
  sudo install -m 0755 "$SRC_DIR/system/therm-thermal-guard.py" /usr/local/bin/therm-thermal-guard.py
  sudo install -m 0644 "$SRC_DIR/system/therm-thermal-guard.service" /etc/systemd/system/therm-thermal-guard.service
  sudo systemctl daemon-reload
  sudo systemctl enable --now therm-thermal-guard.service
  echo "==> Profile switcher & thermal guard active!"
fi

echo ""
echo "Done! Launch with: $BIN_DIR/therm  (or click the desktop shortcut)"
