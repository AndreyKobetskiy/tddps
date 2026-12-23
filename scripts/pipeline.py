"""Independent MQTT analysis and display workers."""
import argparse
from collections import OrderedDict
import json
import logging
import math
import os
from pathlib import Path

import paho.mqtt.client as mqtt

from src.detection.pipeline import Analyzer, display_frames
from src.models.equipment import EQUIPMENT
from src.simulation.telemetry_modes import MODES
from src.transport.contract import publish_frame


HEADER = ("schema_version", "run_id", "dataset_id", "machine_id", "seq", "t")


class Detector:
    topics = ["raw/+"]

    def __init__(self):
        self.states = OrderedDict()

    def handle(self, client, prefix, data):
        mid = data["machine_id"]
        key = data["run_id"], mid
        seq = data["seq"]
        if key in self.states:
            last, analyzer = self.states[key]
            if seq <= last:
                return
            if seq != last + 1:
                logging.warning("Gap for %s after %s, resetting history", key, last)
                analyzer = Analyzer(mid)
        else:
            analyzer = Analyzer(mid)
        spec = EQUIPMENT[mid - 1]
        mode, categories, _ = MODES[spec.kind]
        readings = {}
        for field in (*spec.fields, mode):
            values = data["readings"][field]
            if not values or not isinstance(values, dict):
                raise ValueError(field)
            for value in values.values():
                if field == mode:
                    if value not in categories:
                        raise ValueError(field)
                elif type(value) not in (int, float) or not math.isfinite(value):
                    raise ValueError(field)
            readings[field] = {int(k): v for k, v in values.items()}
        result = {k: data[k] for k in HEADER}
        result["analysis"] = analyzer.predict(data["t"], readings)
        client.publish(f"processed/{mid}", json.dumps(result, allow_nan=False), qos=1)
        self.states[key] = seq, analyzer
        self.states.move_to_end(key)
        if len(self.states) > 120:
            self.states.popitem(last=False)


class Assembler:
    topics = ["truth/+", "processed/+"]

    def __init__(self):
        self.pending = OrderedDict()

    def handle(self, client, prefix, data):
        key = tuple(data[k] for k in HEADER)
        pair = self.pending.setdefault(key, {})
        pair[prefix] = data
        if len(pair) < 2:
            if len(self.pending) > 6000:
                logging.warning("Expired unmatched sample %s", self.pending.popitem(last=False)[0])
            return
        del self.pending[key]
        for frame in display_frames(data["machine_id"], data["t"],
                                    pair["processed"]["analysis"], pair["truth"]["truth"]):
            frame["point"].update(dataset_id=data["dataset_id"], seq=data["seq"])
            # Paho callbacks run on the network thread. Never wait for a PUBACK here.
            publish_frame(client, frame, run_id=data["run_id"], wait=False)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("role", choices=["detector", "assembler"])
    args = parser.parse_args()
    worker = Detector() if args.role == "detector" else Assembler()
    ready = Path(os.getenv("READY_FILE", "/tmp/pipeline-ready"))
    ready.unlink(missing_ok=True)

    def receive(client, userdata, msg):
        try:
            data = json.loads(msg.payload)
            mid = data["machine_id"]
            prefix, suffix = msg.topic.split("/")
            if (data["schema_version"] != 1 or type(mid) is not int
                    or not 1 <= mid <= len(EQUIPMENT) or str(mid) != suffix
                    or type(data["seq"]) is not int or type(data["t"]) is not int):
                raise ValueError("Invalid header")
            worker.handle(client, prefix, data)
        except (KeyError, ValueError, TypeError, ArithmeticError, AttributeError):
            logging.exception("Invalid message on %s", msg.topic)

    def connected(client, userdata, flags, reason, props):
        client.subscribe([(topic, 1) for topic in worker.topics])

    def subscribed(client, userdata, mid, reasons, props):
        if all(not r.is_failure for r in reasons):
            ready.touch()

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.on_connect = connected
    client.on_subscribe = subscribed
    client.on_disconnect = lambda *_: ready.unlink(missing_ok=True)
    client.on_message = receive
    client.connect_async(os.getenv("TDDPS_MQTT_HOST", "127.0.0.1"),
                         int(os.getenv("TDDPS_MQTT_PORT", "1883")))
    client.loop_forever(retry_first_connection=True)


if __name__ == "__main__":
    main()
