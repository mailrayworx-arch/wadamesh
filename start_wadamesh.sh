#!/bin/bash

set -e

# Restrict access to newly created application files
umask 077

APP_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
DATA_DIR="$HOME/.local/share/wadamesh"
LOG_DIR="$DATA_DIR/logs"
PYTHON="${WADA_UCONSOLE_PYTHON:-$DATA_DIR/venv/bin/python}"
HOST_BINARY="$APP_DIR/web/build-host/wadamesh-host"
export WADA_DATA_DIR="$DATA_DIR"
export WADA_UCONSOLE_STANDALONE=1

start_failed() {
    local message="$1"
    printf '%s\n' "$message" >&2
    if command -v notify-send >/dev/null && timeout 3 notify-send -u critical "WADAMESH" "$message"; then
        return
    fi
    if [ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ] && command -v zenity >/dev/null; then
        zenity --error --title="WADAMESH" --text="$message" 9>&- >/dev/null 2>&1 &
    fi
}

if ! mkdir -p "$LOG_DIR" || ! chmod 700 "$DATA_DIR" "$LOG_DIR"; then
    start_failed "Cannot prepare the WADAMESH data and log directories."
    exit 1
fi

# Protect existing log files.
for logfile in "$LOG_DIR/backend.log" "$LOG_DIR/gui.log"; do
    if [ -f "$logfile" ]; then
        chmod 600 "$logfile"
    fi
done

cd "$APP_DIR"

# Prevent duplicate launches.
if ! exec 9>"$DATA_DIR/launcher.lock"; then
    start_failed "Cannot open the WADAMESH launcher lock."
    exit 1
fi

if ! flock -n 9; then
    start_failed "WADAMESH is already running."
    exit 1
fi

BACKEND_PID=""

# Stop the backend cleanly on exit.
cleanup() {
    if [ -n "$BACKEND_PID" ]; then
        if kill -0 "$BACKEND_PID" 2>/dev/null; then
            echo "Stopping the backend..."
            kill -TERM "$BACKEND_PID" 2>/dev/null || true
            wait "$BACKEND_PID" 2>/dev/null || true
            echo "Backend stopped."
        fi
    fi
}

trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

# Check whether port 5000 is already in use.
if ss -H -ltn 'sport = :5000' | grep -q .; then
    start_failed "TCP port 5000 is already in use."
    exit 1
fi

if [ ! -x "$HOST_BINARY" ]; then
    start_failed "The native WADAMESH executable is missing. Run install_uconsole.sh."
    exit 1
fi

if [ ! -x "$PYTHON" ]; then
    message="The WADAMESH Python environment is missing. Run install_uconsole.sh."
    printf '%s\n' "$message" >> "$LOG_DIR/backend.log"
    start_failed "$message"
    exit 1
fi

# Use the existing WADAMESH preferences as the only saved radio configuration.
if ! radio_profile="$("$HOST_BINARY" --print-uconsole-radio-profile)" ||
   ! "$PYTHON" -B "$APP_DIR/uconsole_backend.py" --check-profile <<< "$radio_profile" \
       > "$LOG_DIR/backend.log" 2>&1; then
    echo "Radio setup required. Choose a valid profile in Settings > Radio & Mesh." >&2
    echo "If the profile is already configured, check the backend log and Python environment." >&2
    if ! "$HOST_BINARY" --configure-uconsole-radio > "$LOG_DIR/gui.log" 2>&1; then
        start_failed "Radio setup could not open. See $LOG_DIR/gui.log."
        exit 1
    fi
    exit 0
fi

# Start the backend.
echo "Starting the WADAMESH backend..."

"$PYTHON" -B -u "$APP_DIR/uconsole_backend.py" --standalone <<< "$radio_profile" \
    > "$LOG_DIR/backend.log" 2>&1 &

BACKEND_PID=$!

# Wait for the TCP server.
READY=0

for i in $(seq 1 30); do

    if ! kill -0 "$BACKEND_PID" 2>/dev/null; then
        start_failed "The WADAMESH backend could not start. See $LOG_DIR/backend.log."
        exit 1
    fi

    if ss -H -ltn 'sport = :5000' | grep -q .; then
        READY=1
        break
    fi

    sleep 1
done

if [ "$READY" -ne 1 ]; then
    start_failed "The WADAMESH backend did not become ready. See $LOG_DIR/backend.log."
    exit 1
fi

# Start the GUI.
echo "Starting the WADAMESH GUI..."

if ! "$HOST_BINARY" --tcp 127.0.0.1:5000 > "$LOG_DIR/gui.log" 2>&1; then
    start_failed "The WADAMESH GUI exited with an error. See $LOG_DIR/gui.log."
    exit 1
fi
