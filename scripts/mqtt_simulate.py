"""Generate live telemetry, store a dataset in PostgreSQL or replay it over MQTT."""
import argparse
import json
import math
import os
import time
from collections import deque
from contextlib import closing
from itertools import islice
from decimal import Decimal, InvalidOperation
from uuid import UUID, uuid4

import paho.mqtt.client as mqtt

from src.simulation.accidents import FAULTS
from src.simulation.simulator import EPOCH_MS, iter_measurements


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
    pace = parser.add_mutually_exclusive_group()
    pace.add_argument("--interval", type=float, default=0.1,
                        help="Пауза между шагами симуляции в секундах")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--host", default=os.getenv("TDDPS_MQTT_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=1883)
    parser.add_argument("--scenario", choices=[*FAULTS, "random"], help="Сценарий аварии")
    parser.add_argument("--accident-interval", nargs="+", type=seconds_to_ticks, metavar="SEC",
                        help="Для random: секунды между стартами, одно число или минимум максимум (15 45)")
    parser.add_argument("--delay", type=int, default=10, help="Секунды до аварии")
    parser.add_argument("--repeat", action="store_true", help="Повторять после восстановления")
    parser.add_argument("--clean", action="store_true", help="Отключить случайные ошибки датчиков")
    parser.add_argument("--list-scenarios", action="store_true")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--generate", type=int, metavar="STEPS")
    modes.add_argument("--replay", type=UUID, metavar="DATASET")
    modes.add_argument("--list-datasets", action="store_true")
    parser.add_argument("--batch-size", type=int, default=100)
    pace.add_argument("--speed", type=float, help="Множитель скорости модельного времени")
    parser.add_argument("--limit-steps", type=int, help="Воспроизвести первые N шагов")
    args = parser.parse_args()
    if args.limit_steps is not None and (not args.replay or args.limit_steps < 1):
        parser.error("--limit-steps требует --replay и положительного числа шагов")
    if args.batch_size < 1 or (args.generate is not None and args.generate < 1):
        parser.error("Размер пакета и число шагов должны быть положительными")
    if args.speed is not None:
        if not 0 < args.speed < float("inf"):
            parser.error("Скорость должна быть положительной")
        args.interval = .1 / args.speed
    if args.replay and (args.scenario or args.clean or args.repeat or args.accident_interval):
        parser.error("Сценарий и ошибки уже зафиксированы в датасете")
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
    if not math.isfinite(args.interval) or args.interval < 0 or not 1 <= args.port <= 65535:
        parser.error("Интервал должен быть неотрицательным, порт — положительным")

    parameters = dict(seed=args.seed, scenario=args.scenario, delay=args.delay * 10,
                      repeat=args.repeat, error_rate=0 if args.clean else .07,
                      accident_interval=(interval[0], interval[-1]))
    if args.generate or args.replay or args.list_datasets:
        import psycopg2
        from src.simulation.datasets import generate, replay

        with closing(psycopg2.connect("")) as db:
            if args.generate:
                print(generate(db, args.generate, parameters, args.batch_size))
            elif args.list_datasets:
                with db.cursor() as cursor:
                    cursor.execute("SELECT * FROM raw.datasets ORDER BY created_at DESC")
                    for row in cursor:
                        print(*row)
            else:
                source = replay(db, str(args.replay), args.batch_size)
                stream(args, islice(source, args.limit_steps), str(args.replay))
    else:
        stream(args, iter_measurements(**parameters), None)


def stream(args, source, dataset):
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.connect(args.host, args.port, keepalive=30)
    client.loop_start()
    run_id = str(uuid4())
    print(f"run_id={run_id}", flush=True)
    # Keep a bounded window so broker round trips do not set the tick rate.
    window = deque()
    try:
        for seq, (timestamp, machines) in enumerate(source):
            started = time.monotonic()
            pending = []
            for mid, readings, truth in machines:
                incident = truth["incident"]
                if incident and incident["elapsed_s"] == 0:
                    elapsed = (timestamp - EPOCH_MS) / 1000
                    print(f"{elapsed:.1f} с · объект №{mid} · {incident['title']}", flush=True)
                header = dict(schema_version=1, run_id=run_id, dataset_id=dataset,
                              machine_id=mid, seq=seq, t=timestamp)
                for topic, field, payload in (("truth", "truth", truth), ("raw", "readings", readings)):
                    body = json.dumps({**header, field: payload}, allow_nan=False)
                    pending.append(client.publish(f"{topic}/{mid}", body, qos=1))
            window.append(pending)
            if len(window) >= 8:
                for info in window.popleft():
                    info.wait_for_publish()
            time.sleep(max(0, args.interval - (time.monotonic() - started)))
        for group in window:
            for info in group:
                info.wait_for_publish()
    except KeyboardInterrupt:
        print("Симуляция остановлена")
        return None
    finally:
        client.loop_stop()
        client.disconnect()
    return run_id


if __name__ == "__main__":
    main()
