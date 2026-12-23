#!/usr/bin/env bash
# Requires free loopback ports 21883 and 18080.
set -eu
tmp=$(mktemp -d)
pids=()
cleanup() {
    for pid in "${pids[@]}"; do kill "$pid" 2>/dev/null || true; done
    wait || true
    rm -f "$tmp/detector" "$tmp/assembler" "$tmp/flat" "$tmp/live"
    rmdir "$tmp"
}
trap cleanup EXIT
mosquitto -p 21883 &
broker=$!
pids+=("$broker")
sleep 0.5
kill -0 "$broker"
for role in detector assembler; do
    READY_FILE="$tmp/$role" TDDPS_MQTT_PORT=21883 "${PYTHON:-python3}" -m scripts.pipeline "$role" &
    pids+=("$!")
    for i in {1..50}; do test -f "$tmp/$role" && break; sleep .1; done
    test -f "$tmp/$role"
done
TDDPS_MQTT_PORT=21883 "${PYTHON:-python3}" -m scripts.live_dashboard --simulate --port 18080 &
server=$!
pids+=("$server")
curl -fsS --retry 5 --retry-connrefused http://127.0.0.1:18080/api/catalog >/dev/null
kill -0 "$server"
mosquitto_sub -p 21883 -h 127.0.0.1 -t telemetry/1/speed_rpm -C 1 -W 6 > "$tmp/flat" &
sub=$!
pids+=("$sub")
curl -fsSN --max-time 6 'http://127.0.0.1:18080/api/stream?machine_id=1&field=speed_rpm' > "$tmp/live" &
pids+=("$!")
sleep 0.5
"${PYTHON:-python3}" -m scripts.mqtt_simulate --port 21883 --scenario motor_overheating --delay 0 --interval 0.2 &
pids+=("$!")
wait "$sub"
for i in {1..50}; do
    grep -q '^data: ' "$tmp/live" && break
    sleep 0.1
done
"${PYTHON:-python3}" - "$tmp" <<'PY'
import json, sys
from pathlib import Path
root = Path(sys.argv[1])
flat = json.loads((root / "flat").read_text())
point = json.loads((root / "live").read_text().splitlines()[0].removeprefix("data: "))
assert point["t"] == flat["time"] and point["ref"] == flat["ref"]
assert point["readings"]["1"] == flat["obs_1"]
assert point["incident"]["phase"] == "degrading", point
assert point["events"] and "anomaly" not in flat, point
for event in point["events"]:
    oid = event["observer"]
    assert flat[f"anomaly_{oid}"] == flat[f"obs_{oid}"] == event["value"]
print("MQTT and SSE match", point["t"])
PY
