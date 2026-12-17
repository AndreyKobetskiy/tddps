"""Generate synthetic telemetry continuously and publish it to MQTT."""
import argparse
import json
import time

import paho.mqtt.client as mqtt

from telemetry_dashboard.simulator import iter_ticks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--interval", type=float, default=0.1,
                        help="Пауза между шагами симуляции в секундах")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=1883)
    args = parser.parse_args()
    if args.interval < 0 or args.port < 1:
        parser.error("Интервал должен быть неотрицательным, порт — положительным")

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="tddps-simulator")
    client.connect(args.host, args.port, keepalive=30)
    client.loop_start()
    try:
        for _timestamp, frames in iter_ticks(args.seed):
            for frame in frames:
                topic = f"telemetry/{frame['machine_id']}/{frame['field']}"
                info = client.publish(topic, json.dumps(frame, separators=(",", ":")), qos=1)
                info.wait_for_publish()
            if args.interval:
                time.sleep(args.interval)
    except KeyboardInterrupt:
        print("Симуляция остановлена")
    finally:
        client.loop_stop()
        client.disconnect()


if __name__ == "__main__":
    main()
