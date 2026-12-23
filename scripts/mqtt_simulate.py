"""Generate synthetic telemetry continuously and publish it to MQTT."""
import argparse
import time
from decimal import Decimal, InvalidOperation
from uuid import uuid4

import paho.mqtt.client as mqtt

from src.simulation.accidents import FAULTS
from src.simulation.simulator import EPOCH_MS, iter_ticks
from src.transport.contract import publish_frame


def seconds_to_ticks(text):
    try:
        ticks = Decimal(text) * 10
        if ticks.is_finite() and ticks >= 1 and ticks == ticks.to_integral_value():
            return int(ticks)
    except (InvalidOperation, OverflowError):
        pass
    raise argparse.ArgumentTypeError("Интервал должен быть положительным и кратным 0.1 с")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--interval", type=float, default=0.1,
                        help="Пауза между шагами симуляции в секундах")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=1883)
    parser.add_argument("--scenario", choices=[*FAULTS, "random"], help="Сценарий аварии")
    parser.add_argument("--accident-interval", nargs="+", type=seconds_to_ticks, metavar="SEC",
                        help="Для random: секунды между стартами, одно число или минимум максимум (15 45)")
    parser.add_argument("--delay", type=int, default=10, help="Секунды до аварии")
    parser.add_argument("--repeat", action="store_true", help="Повторять после восстановления")
    parser.add_argument("--clean", action="store_true", help="Отключить случайные ошибки датчиков")
    parser.add_argument("--list-scenarios", action="store_true")
    args = parser.parse_args()
    if args.list_scenarios:
        print(f"{'random':26} Все объекты · случайные аварии")
        for name, fault in FAULTS.items():
            print(f"{name:26} {fault.kind:12} {fault.title}")
        return
    interval = args.accident_interval or [150, 450]
    if args.accident_interval and args.scenario != "random":
        parser.error("--accident-interval доступен только с --scenario random")
    if len(interval) > 2 or interval[0] > interval[-1]:
        parser.error("Укажите один интервал или два числа в порядке минимум максимум")
    if args.delay < 0 or (args.repeat and not args.scenario):
        parser.error("Нужна неотрицательная задержка и сценарий для повтора")
    if args.interval < 0 or args.port < 1:
        parser.error("Интервал должен быть неотрицательным, порт — положительным")

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="tddps-simulator")
    client.connect(args.host, args.port, keepalive=30)
    client.loop_start()
    run_id = str(uuid4())
    try:
        for timestamp, frames in iter_ticks(
                args.seed, scenario=args.scenario, delay=args.delay * 10,
                repeat=args.repeat, error_rate=0 if args.clean else .07,
                accident_interval=(interval[0], interval[-1])):
            announced = set()
            for frame in frames:
                mid = frame["machine_id"]
                incident = frame["point"].get("incident")
                if incident and incident["elapsed_s"] == 0 and mid not in announced:
                    announced.add(mid)
                    elapsed = (timestamp - EPOCH_MS) / 1000
                    print(f"{elapsed:.1f} с · объект №{mid} · {incident['title']}", flush=True)
                publish_frame(client, frame, run_id=run_id)
            if args.interval:
                time.sleep(args.interval)
    except KeyboardInterrupt:
        print("Симуляция остановлена")
    finally:
        client.loop_stop()
        client.disconnect()


if __name__ == "__main__":
    main()
