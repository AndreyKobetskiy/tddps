"""Replay a telemetry dataset into the local MQTT broker."""
import argparse
import time
from pathlib import Path
from uuid import uuid4

import paho.mqtt.client as mqtt

from src.dashboard.data import build_dataset
from src.transport.stream import iter_frames
from src.transport.contract import publish_frame


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--interval", type=float, default=0.1,
                        help="Пауза между измерениями в секундах")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=1883)
    args = parser.parse_args()
    if args.interval < 0 or args.port < 1:
        parser.error("Интервал должен быть неотрицательным, порт — положительным")

    dataset = build_dataset(args.dataset, 1, 1, set(), set(), None, True)
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="tddps-replay")
    client.connect(args.host, args.port, keepalive=30)
    client.loop_start()
    run_id = str(uuid4())
    try:
        last_timestamp = None
        for frame in iter_frames(dataset):
            publish_frame(client, frame, run_id=run_id)
            timestamp = frame["point"]["t"]
            if last_timestamp is not None and timestamp != last_timestamp and args.interval:
                time.sleep(args.interval)
            last_timestamp = timestamp
        print("Воспроизведение завершено")
    finally:
        client.loop_stop()
        client.disconnect()


if __name__ == "__main__":
    main()
