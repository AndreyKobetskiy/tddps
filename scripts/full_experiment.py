"""Generate once, replay twice over MQTT and evaluate committed dashboard frames."""
import argparse
from contextlib import closing
import os
import time

import psycopg2

from scripts.mqtt_simulate import stream
from src.simulation.datasets import generate, replay
from src.simulation.schedule import ExperimentSchedule
from src.simulation.simulator import catalog


def wait_archive(db, run, expected):
    deadline = time.monotonic() + 120
    while True:
        with db, db.cursor() as cur:
            cur.execute("SELECT count(*) FROM telemetry WHERE run_id=%s", (run,))
            count, = cur.fetchone()
        if count == expected:
            print(f"Архив: {count} кадров")
            return
        if count > expected or time.monotonic() >= deadline:
            raise SystemExit(f"Неполный или некорректный архив {run}: {count}/{expected}")
        time.sleep(1)


def compare(db, first, second):
    with db, db.cursor() as cur:
        cur.execute("""
            SELECT count(*) FROM
              (SELECT * FROM telemetry WHERE run_id=%s) a
              FULL JOIN (SELECT * FROM telemetry WHERE run_id=%s) b
              USING (machine_id, field, model_time_ms)
            WHERE (a.point - 'run_id') IS DISTINCT FROM (b.point - 'run_id')
        """, (first, second))
        return cur.fetchone()[0]


def report(db, run, schedule):
    with db, db.cursor() as cur:
        cur.execute("""
            SELECT machine_id, (point->>'seq')::int AS step,
                   bool_or(point ? 'predictions'), max(point->'diagnosis'->>'id'),
                   max(point->'incident'->>'id')
            FROM telemetry WHERE run_id=%s
            GROUP BY machine_id, step ORDER BY step
        """, (run,))
        ticks = {(mid, step): (alarm, diagnosis, truth)
                 for mid, step, alarm, diagnosis, truth in cur}
    detected = correct = 0
    print("Блок  Сценарий                    Сигнал, с   Диагноз, с   Первый диагноз до остановки")
    for start, mid, code in schedule.plan:
        first_alarm = first_diagnosis = label = None
        for age in range(300):
            alarm, diagnosis, truth = ticks[mid, start + age]
            if truth != code:
                raise SystemExit(f"Неверная разметка объекта {mid}, шаг {start + age}")
            if alarm and first_alarm is None:
                first_alarm = age / 10
            if diagnosis and label is None:
                first_diagnosis, label = age / 10, diagnosis
        detected += first_alarm is not None
        correct += label == code
        block = start // schedule.block_steps + 1
        print(f"{block:>4}  {code:26} {str(first_alarm if first_alarm is not None else '—'):>10} "
              f"{str(first_diagnosis if label else '—'):>12}   {label or '—'}")
    normal = [(alarm, diagnosis) for alarm, diagnosis, truth in ticks.values() if not truth]
    print(f"Обнаружено: {detected}/{len(schedule.plan)}. Верный первый диагноз: {correct}/{len(schedule.plan)}.")
    print(f"Шаги объектов вне аварий: {len(normal)}, с сигналом: "
          f"{sum(a for a, _ in normal)}, с диагнозом: {sum(bool(d) for _, d in normal)}.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--speed", type=float, default=4)
    args = parser.parse_args()
    if not 0 < args.speed < float("inf"):
        parser.error("Скорость должна быть положительной")
    args.host = os.getenv("TDDPS_MQTT_HOST", "mqtt")
    args.port = 1883
    machines = catalog()
    schedule = ExperimentSchedule(machines)
    expected = schedule.steps * sum(len(m["fields"]) for m in machines)
    with closing(psycopg2.connect("")) as db:
        dataset = generate(db, schedule.steps, dict(seed=42, scenario="full_experiment",
                                                   error_rate=0), 100)
        print(f"dataset_id={dataset} · {schedule.steps} шагов · {len(schedule.plan)} аварий")
        runs = []
        for index in (1, 2):
            print(f"Прогон {index}/2 · скорость ×{args.speed:g}")
            args.interval = .1 / args.speed
            run = stream(args, replay(db, dataset, 100), dataset)
            if not run:
                raise SystemExit(130)
            wait_archive(db, run, expected)
            runs.append(run)
        differences = compare(db, *runs)
        print(f"Расхождений между прогонами: {differences}")
        if differences:
            raise SystemExit("Результаты не совпали")
        report(db, runs[0], schedule)


if __name__ == "__main__":
    main()
