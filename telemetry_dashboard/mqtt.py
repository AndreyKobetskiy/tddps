"""MQTT subscriber bridge for live dashboard clients."""
import asyncio
import json

import paho.mqtt.client as mqtt


class MQTTStream:
    def __init__(self, host="127.0.0.1", port=1883):
        self.host = host
        self.port = port
        self.loop = None
        self.subscribers = set()
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,
                                  client_id="tddps-dashboard")
        self.client.on_message = self._on_message

    def start(self):
        self.loop = asyncio.get_running_loop()
        self.client.connect(self.host, self.port, keepalive=30)
        self.client.subscribe("telemetry/#", qos=1)
        self.client.loop_start()

    def stop(self):
        self.client.loop_stop()
        self.client.disconnect()
        self.loop = None

    def _on_message(self, _client, _userdata, message):
        payload = json.loads(message.payload)
        machine_id, field = str(payload.get("machine_id", "")), payload.get("field")
        if self.loop is not None:
            for queue, wanted_machine, wanted_field in tuple(self.subscribers):
                if machine_id == wanted_machine and field == wanted_field:
                    self.loop.call_soon_threadsafe(queue.put_nowait, payload["point"])

    async def points(self, machine_id, field):
        queue = asyncio.Queue()
        subscription = (queue, str(machine_id), field)
        self.subscribers.add(subscription)
        try:
            while True:
                yield await queue.get()
        finally:
            self.subscribers.discard(subscription)
