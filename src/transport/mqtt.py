"""MQTT subscriber bridge for live dashboard clients."""
import asyncio
from time import monotonic
from src.transport.contract import LIVE_TOPIC, decode_frame

import paho.mqtt.client as mqtt


class MQTTStream:
    def __init__(self, host="127.0.0.1", port=1883, machines=None):
        self.machines = machines or {}
        self.pending = {}
        self.latest = {}
        self.host = host
        self.port = port
        self.loop = None
        self.subscribers = set()
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,
                                  client_id="tddps-dashboard")
        self.client.on_connect = self._on_connect
        self.client.on_message = self._on_message

    def start(self):
        self.loop = asyncio.get_running_loop()
        self.client.connect(self.host, self.port, keepalive=30)
        self.client.loop_start()

    def stop(self):
        self.client.loop_stop()
        self.client.disconnect()
        self.loop = None

    def _on_connect(self, client, userdata, flags, reason_code, properties):
        if reason_code == 0:
            client.subscribe(LIVE_TOPIC, qos=1)

    def _on_message(self, _client, _userdata, message):
        try:
            frame = decode_frame(message.topic, message.payload)
        except (ValueError, RecursionError):
            return
        if frame and self.loop is not None:
            self.loop.call_soon_threadsafe(self._dispatch, *frame)

    def _dispatch(self, machine_id, field, point):
        machine = self.machines.get(machine_id)
        if machine and field in machine["fields"]:
            self._collect(machine_id, machine["fields"], field, point)
        for queue, wanted_machine, wanted_field in self.subscribers:
            if machine_id == wanted_machine and (wanted_field is None or field == wanted_field):
                if queue.full():
                    queue.get_nowait()
                queue.put_nowait(point if wanted_field else {"field": field, "point": point})

    def _collect(self, mid, fields, field, point):
        # Publish a coherent tick, never a mix of fields from two diagnoses.
        tick, batch = self.pending.get(mid, (None, {}))
        identity = point.get("run_id"), point["t"]
        if tick != identity:
            batch = {}
        batch[field] = point
        self.pending[mid] = identity, batch
        if len(batch) != len(fields):
            return
        alarms = []
        diagnosis = None
        for key, sample in batch.items():
            if sample.get("predictions") or any(e.get("pred") for e in sample["events"]):
                alarms.append(key)
            if sample.get("diagnosis"):
                diagnosis = sample["diagnosis"]
        self.latest[mid] = monotonic(), {"fields": alarms, "diagnosis": diagnosis}

    def overview(self):
        now = monotonic()
        return {mid: data for mid, (seen, data) in self.latest.items() if now - seen < 4}

    async def points(self, machine_id, field):
        queue = asyncio.Queue(maxsize=256)
        subscription = (queue, str(machine_id), field)
        self.subscribers.add(subscription)
        try:
            while True:
                yield await queue.get()
        finally:
            self.subscribers.discard(subscription)
