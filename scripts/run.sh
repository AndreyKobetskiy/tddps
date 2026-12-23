#!/usr/bin/env bash
set -eu
python_bin=${PYTHON:-python3}
port=${TDDPS_MQTT_PORT:-1883}
"$python_bin" - "$port" <<'PY'
import socket
import sys
import time

for attempt in range(60):
    try:
        with socket.create_connection(("127.0.0.1", int(sys.argv[1])), timeout=.5):
            break
    except OSError:
        if attempt == 59:
            raise
        time.sleep(.25)
PY
pids=()
cleanup() {
    for pid in "${pids[@]}"; do kill "$pid" 2>/dev/null || true; done
    wait || true
}
trap cleanup EXIT
# Ctrl+C is the normal way to finish an interactive demo.
trap 'exit 0' INT
trap 'exit 143' TERM
"$python_bin" -m scripts.live_dashboard --simulate --port "${TDDPS_WEB_PORT:-8000}" &
pids+=("$!")
"$python_bin" -m scripts.mqtt_simulate --port "$port" "$@" &
pids+=("$!")
wait -n
