"""Archive full MQTT telemetry frames and summarize equipment incidents in PostgreSQL."""
import logging
import math
import os
import signal
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from time import monotonic
from uuid import UUID

import paho.mqtt.client as mqtt
import psycopg2
from psycopg2.extras import Json, execute_values

from src.models.equipment import EQUIPMENT
from src.models.metadata import NAMES
from src.transport.contract import LIVE_TOPIC, decode_frame


MACHINES = {i: NAMES[spec.kind] for i, spec in enumerate(EQUIPMENT, 1)}
LEGACY_RUN = str(UUID(int=0))
READY = Path("/tmp/tddps-archive-ready")

INSERT_TELEMETRY = """
    INSERT INTO telemetry (run_id, machine_id, field, model_time_ms, received_at, point)
    VALUES %s ON CONFLICT DO NOTHING
"""

UPSERT_INCIDENTS = """
    INSERT INTO equipment_incidents AS previous
        (run_id, machine_id, started_model_ms, machine_name, fault_id, title,
         first_seen_at, last_model_ms, phase_label, diagnosis_model_ms, diagnosis_title)
    VALUES %s
    ON CONFLICT (run_id, machine_id, started_model_ms) DO UPDATE SET
        first_seen_at = LEAST(previous.first_seen_at, EXCLUDED.first_seen_at),
        last_model_ms = GREATEST(previous.last_model_ms, EXCLUDED.last_model_ms),
        phase_label = CASE WHEN EXCLUDED.last_model_ms > previous.last_model_ms
                           THEN EXCLUDED.phase_label ELSE previous.phase_label END,
        diagnosis_model_ms = LEAST(previous.diagnosis_model_ms, EXCLUDED.diagnosis_model_ms),
        diagnosis_title = CASE
            WHEN EXCLUDED.diagnosis_model_ms IS NOT NULL
                AND (previous.diagnosis_model_ms IS NULL
                     OR EXCLUDED.diagnosis_model_ms < previous.diagnosis_model_ms)
            THEN EXCLUDED.diagnosis_title ELSE previous.diagnosis_title END
    WHERE EXCLUDED.last_model_ms > previous.last_model_ms
       OR EXCLUDED.first_seen_at < previous.first_seen_at
       OR (EXCLUDED.diagnosis_model_ms IS NOT NULL
           AND (previous.diagnosis_model_ms IS NULL
                OR EXCLUDED.diagnosis_model_ms < previous.diagnosis_model_ms))
"""


@dataclass
class Incident:
    machine_name: str
    fault_id: str
    title: str
    first_seen_at: datetime
    last_model_ms: int
    phase_label: str
    diagnosis_model_ms: int | None = None
    diagnosis_title: str | None = None

    def update(self, received_at, model_time_ms, phase_label, diagnosis_title):
        self.first_seen_at = min(self.first_seen_at, received_at)
        if model_time_ms > self.last_model_ms:
            self.last_model_ms = model_time_ms
            self.phase_label = phase_label
        if diagnosis_title and (self.diagnosis_model_ms is None
                                or model_time_ms < self.diagnosis_model_ms):
            self.diagnosis_model_ms = model_time_ms
            self.diagnosis_title = diagnosis_title


def incident_data(point):
    incident = point.get("incident")
    if not isinstance(incident, dict):
        return None
    fault_id, title, phase = (incident.get(key) for key in ("id", "title", "label"))
    elapsed = incident.get("elapsed_s")
    if (not all(isinstance(value, str) and value for value in (fault_id, title, phase))
            or not isinstance(elapsed, (int, float)) or not 0 <= elapsed <= 2**31):
        return None
    return point["t"] - round(elapsed * 1000), fault_id, title, phase


def write_batch(connection, batch):
    telemetry = []
    incidents = {}
    for _, row in batch:
        run_id, machine_id, field, model_time_ms, received_at, point = row
        telemetry.append((run_id, machine_id, field, model_time_ms, received_at, Json(point)))
        data = incident_data(point)
        if data is None:
            continue
        started_ms, fault_id, title, phase = data
        key = run_id, machine_id, started_ms
        if key not in incidents:
            incidents[key] = Incident(MACHINES[machine_id], fault_id, title, received_at,
                                      model_time_ms, phase)
        diagnosis = point.get("diagnosis")
        diagnosis_title = diagnosis.get("title") if isinstance(diagnosis, dict) else None
        incidents[key].update(received_at, model_time_ms, phase,
                              diagnosis_title if isinstance(diagnosis_title, str) else None)

    with connection, connection.cursor() as cursor:
        execute_values(cursor, INSERT_TELEMETRY, telemetry, page_size=len(telemetry))
        if incidents:
            rows = [(*key, incident.machine_name, incident.fault_id, incident.title,
                     incident.first_seen_at, incident.last_model_ms, incident.phase_label,
                     incident.diagnosis_model_ms, incident.diagnosis_title)
                    for key, incident in incidents.items()]
            execute_values(cursor, UPSERT_INCIDENTS, rows, page_size=len(rows))


def record(connection, batch_size, flush_seconds):
    batch = []
    deadline = None
    stopping = False
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="tddps-archive",
                         clean_session=False, manual_ack=True)

    def stop(_signum, _frame):
        nonlocal stopping
        stopping = True

    def subscribe(client, _userdata, _flags, reason_code, _properties):
        if reason_code.is_failure:
            raise ConnectionError(f"MQTT connection refused: {reason_code}")
        client.subscribe(LIVE_TOPIC, qos=1)

    def ready(_client, _userdata, _mid, reason_codes, _properties):
        if not reason_codes or any(code.is_failure for code in reason_codes):
            raise ConnectionError(f"MQTT subscription failed: {reason_codes}")
        READY.touch()
        logging.info("Recording %s (batch %s frames or %s seconds)",
                     LIVE_TOPIC, batch_size, flush_seconds)

    def receive(client, _userdata, message):
        nonlocal deadline
        try:
            frame = decode_frame(message.topic, message.payload)
            if frame is None:
                raise ValueError("invalid dashboard frame")
            machine, field, point = frame
            machine_id = int(machine)
            if machine_id not in MACHINES or type(point["t"]) is not int:
                raise ValueError("unknown equipment or invalid timestamp")
            run_id = str(UUID(point["run_id"])) if "run_id" in point else LEGACY_RUN
        except (ValueError, TypeError, AttributeError, RecursionError) as error:
            logging.warning("Ignoring invalid frame on %s: %s", message.topic, error)
            client.ack(message.mid, message.qos)
            return
        if not batch:
            deadline = monotonic() + flush_seconds
        row = (run_id, machine_id, field, point["t"], datetime.now(timezone.utc), point)
        batch.append(((message.mid, message.qos), row))

    def flush():
        nonlocal deadline
        pending = batch[:batch_size]
        write_batch(connection, pending)
        for (mid, qos), _ in pending:
            result = client.ack(mid, qos)
            if result != mqtt.MQTT_ERR_SUCCESS:
                raise ConnectionError(mqtt.error_string(result))
        del batch[:len(pending)]
        if not batch:
            deadline = None

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    client.on_connect = subscribe
    client.on_subscribe = ready
    client.on_message = receive
    try:
        client.connect(os.getenv("TDDPS_MQTT_HOST", "127.0.0.1"),
                       int(os.getenv("TDDPS_MQTT_PORT", "1883")), keepalive=30)
        while not stopping:
            if len(batch) >= batch_size or (deadline is not None and monotonic() >= deadline):
                flush()
                continue
            timeout = 0.25 if deadline is None else min(0.25, max(0, deadline - monotonic()))
            result = client.loop(timeout=timeout)
            if result != mqtt.MQTT_ERR_SUCCESS:
                raise ConnectionError(mqtt.error_string(result))
        while batch:
            flush()
    finally:
        READY.unlink(missing_ok=True)
        client.disconnect()


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    READY.unlink(missing_ok=True)
    batch_size = int(os.getenv("TDDPS_ARCHIVE_BATCH_SIZE", "500"))
    flush_seconds = float(os.getenv("TDDPS_ARCHIVE_FLUSH_SECONDS", "1"))
    if batch_size < 1 or not math.isfinite(flush_seconds) or flush_seconds <= 0:
        raise ValueError("Batch size and flush interval must be positive")
    with closing(psycopg2.connect(connect_timeout=5, options="-c statement_timeout=5000")) as connection:
        record(connection, batch_size, flush_seconds)


if __name__ == "__main__":
    main()
