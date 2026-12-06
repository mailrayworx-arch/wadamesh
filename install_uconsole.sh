#!/usr/bin/env bash
# WADAMESH uConsole Edition installer
# Target: Debian 13 ARM64 / CM5 / HackerGadgets AIO V2
# Requires an existing configured MeshCore-uConsole installation.

set -euo pipefail

APP_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
DATA_DIR="$HOME/.local/share/wadamesh"
DESKTOP_DIR="$HOME/.local/share/applications"
PYTHON="/opt/venvs/meshcore-uconsole/bin/python"

fail() {
    echo "ERROR: $*" >&2
    exit 1
}

step() {
    printf '\n=== %s ===\n' "$*"
}

step "Checking operating system"

[[ "$EUID" -ne 0 ]] || fail "Do not run this installer as root."

source /etc/os-release

[[ "${ID:-}" == "debian" ]] || fail "Debian required."
[[ "${VERSION_ID:-}" == "13" ]] || fail "Debian 13 required."
[[ "$(uname -m)" == "aarch64" ]] || fail "ARM64 required."

step "Checking source files"

for file in \
    web/CMakeLists.txt \
    web/fetch-deps.sh \
    start_wadamesh.sh \
    uconsole_backend.py \
    uconsole_radio_lock.py \
    uconsole_storage.py
do
    [[ -f "$APP_DIR/$file" ]] || fail "Missing file: $file"
done

step "Checking running applications"

if pgrep -x wadamesh-host >/dev/null; then
    fail "Close WADAMESH before installation."
fi

if pgrep -f '[u]console_backend.py' >/dev/null; then
    fail "Stop the WADAMESH backend first."
fi

step "Checking MeshCore environment"

[[ -x "$PYTHON" ]] || fail "MeshCore Python environment not found."

"$PYTHON" - <<'PY'
from importlib.metadata import version

required = {
    "meshcore-uconsole": "1.14.0",
    "openhop-core": "1.1.3",
}

for package, expected in required.items():
    installed = version(package)
    print(f"{package}: {installed}")

    if installed != expected:
        raise SystemExit(
            f"Unsupported version: {package}. "
            f"Expected {expected}, found {installed}."
        )

from meshcore_console.radio_cli import load_saved_runtime_config
from meshcore_console.meshcore.runtime import create_radio
from openhop_core.companion.companion_radio import CompanionRadio
from openhop_core.companion.frame_server.server import CompanionFrameServer

print("Backend imports OK")
PY

step "Checking hardware permissions"

for group in spi gpio; do
    if ! id -Gn | tr ' ' '\n' | grep -Fxq "$group"; then
        fail "Current user is not a member of group: $group"
    fi
done

[[ -r /dev/spidev1.0 && -w /dev/spidev1.0 ]] \
    || fail "SPI device unavailable."

[[ -r /dev/gpiochip0 && -w /dev/gpiochip0 ]] \
    || fail "GPIO device unavailable."

command -v aiov2_ctl >/dev/null \
    || fail "HackerGadgets AIO tools not found."

step "Checking build dependencies"

PACKAGES=(
    git
    cmake
    ninja-build
    build-essential
    pkg-config
    python3
    libsdl2-dev
    libgps-dev
    gpsd
    util-linux
    iproute2
)

MISSING=()

for package in "${PACKAGES[@]}"; do
    if [[ "$(dpkg-query -W -f='${Status}' "$package" 2>/dev/null || true)" \
        != "install ok installed" ]]; then
        MISSING+=("$package")
    fi
done

if (( ${#MISSING[@]} > 0 )); then
    echo "Missing packages: ${MISSING[*]}"
    read -r -p "Install missing packages? [y/N] " answer

    [[ "$answer" == "y" || "$answer" == "Y" ]] \
        || fail "Installation cancelled."

    sudo apt-get update
    sudo apt-get install "${MISSING[@]}"
else
    echo "All required system packages installed."
fi

step "Fetching upstream dependencies"

cd "$APP_DIR"
export PATH="/usr/bin:/bin:$PATH"

bash web/fetch-deps.sh

step "Building WADAMESH"

cmake -S web -B web/build-host \
    -G Ninja \
    -DCMAKE_BUILD_TYPE=RelWithDebInfo \
    -DWADA_GPSD=ON \
    -DWADA_AUDIO=ON

cmake --build web/build-host \
    --target wadamesh-host -j4

step "Checking executable"

BINARY="$APP_DIR/web/build-host/wadamesh-host"

[[ -x "$BINARY" ]] || fail "Executable not found."

LIBRARIES="$(ldd "$BINARY")"

if grep -q "not found" <<< "$LIBRARIES"; then
    fail "Missing runtime libraries."
fi

grep -q "libgps.so" <<< "$LIBRARIES" \
    || fail "GPSD support not linked."

step "Creating desktop launcher"

mkdir -p "$DATA_DIR" "$DESKTOP_DIR"
chmod +x "$APP_DIR/start_wadamesh.sh"

cat > "$DESKTOP_DIR/wadamesh.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Name=WADAMESH
Comment=MeshCore LoRa Messenger
Exec="$APP_DIR/start_wadamesh.sh"
Path=$APP_DIR
Icon=network-wireless
Terminal=false
Categories=Network;HamRadio;
StartupNotify=false
DESKTOP

chmod 644 "$DESKTOP_DIR/wadamesh.desktop"

step "Installation complete"

echo "WADAMESH uConsole Edition is ready."
echo "Start WADAMESH from your application menu."
echo "Do not run MeshCore-uConsole at the same time."
