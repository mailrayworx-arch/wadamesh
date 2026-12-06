
#!/bin/bash

set -e

# Restrict access to newly created application files
umask 077

APP_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
DATA_DIR="$HOME/.local/share/wadamesh"
LOG_DIR="$DATA_DIR/logs"
PYTHON="/opt/venvs/meshcore-uconsole/bin/python"

mkdir -p "$LOG_DIR"

# Protect application data and existing log files
chmod 700 "$DATA_DIR" "$LOG_DIR"

for logfile in "$LOG_DIR/backend.log" "$LOG_DIR/gui.log"; do
    if [ -f "$logfile" ]; then
        chmod 600 "$logfile"
    fi
done

cd "$APP_DIR"

# Doppelstart verhindern
exec 9>"$DATA_DIR/launcher.lock"

if ! flock -n 9; then
    echo "WADAMESH laeuft bereits."
    exit 1
fi

BACKEND_PID=""

# Backend beim Beenden sauber herunterfahren
cleanup() {
    if [ -n "$BACKEND_PID" ]; then
        if kill -0 "$BACKEND_PID" 2>/dev/null; then
            echo "Backend wird beendet..."
            kill -TERM "$BACKEND_PID" 2>/dev/null || true
            wait "$BACKEND_PID" 2>/dev/null || true
            echo "Backend beendet."
        fi
    fi
}

trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

# Pruefen, ob Port 5000 bereits belegt ist
if ss -H -ltn 'sport = :5000' | grep -q .; then
    echo "Port 5000 ist bereits belegt."
    exit 1
fi

# Backend starten
echo "Starte WADAMESH Backend..."

"$PYTHON" -u "$APP_DIR/uconsole_backend.py" \
    > "$LOG_DIR/backend.log" 2>&1 &

BACKEND_PID=$!

# Auf TCP-Server warten
READY=0

for i in $(seq 1 30); do

    if ! kill -0 "$BACKEND_PID" 2>/dev/null; then
        echo "Backend konnte nicht gestartet werden."
        exit 1
    fi

    if ss -H -ltn 'sport = :5000' | grep -q .; then
        READY=1
        break
    fi

    sleep 1
done

if [ "$READY" -ne 1 ]; then
    echo "Backend antwortet nicht."
    exit 1
fi

# WADAMESH starten
echo "Starte WADAMESH GUI..."

export WADA_DATA_DIR="$DATA_DIR"

"$APP_DIR/web/build-host/wadamesh-host" \
    --tcp 127.0.0.1:5000 \
    > "$LOG_DIR/gui.log" 2>&1
