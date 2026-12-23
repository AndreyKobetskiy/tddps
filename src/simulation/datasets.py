"""Transactional batch generation and bounded, ordered PostgreSQL playback."""
from itertools import islice
from uuid import uuid4

from psycopg2.extras import Json, execute_values

from src.models.equipment import EQUIPMENT
from src.simulation.simulator import iter_measurements


def generate(db, steps, parameters, batch_size):
    dataset = str(uuid4())
    source = iter_measurements(**parameters)
    with db, db.cursor() as cursor:
        cursor.execute("INSERT INTO raw.datasets (dataset_id, steps, parameters) VALUES (%s,%s,%s)",
                       (dataset, steps, Json(parameters)))
        for start in range(0, steps, batch_size):
            raw, truth = [], []
            for seq, (timestamp, machines) in enumerate(
                    islice(source, min(batch_size, steps - start)), start):
                for mid, readings, annotations in machines:
                    key = (dataset, seq, mid)
                    raw.append((*key, timestamp, Json(readings)))
                    truth.append((*key, Json(annotations)))
            execute_values(cursor, "INSERT INTO raw.samples VALUES %s", raw, page_size=len(raw))
            execute_values(cursor, "INSERT INTO truth.samples VALUES %s", truth, page_size=len(truth))
    return dataset


def replay(db, dataset, batch_size):
    with db.cursor() as cursor:
        cursor.execute("SELECT steps FROM raw.datasets WHERE dataset_id=%s AND ready", (dataset,))
        row = cursor.fetchone()
        if not row:
            raise ValueError(f"Датасет {dataset} не найден или не готов")
        steps, = row
    for start in range(0, steps, batch_size):
        end = min(steps, start + batch_size)
        with db, db.cursor() as cursor:
            cursor.execute("""
                SELECT seq, machine_id, model_time_ms, readings, annotations
                FROM raw.samples JOIN truth.samples USING (dataset_id, seq, machine_id)
                WHERE dataset_id=%s AND seq >= %s AND seq < %s ORDER BY seq, machine_id
            """, (dataset, start, end))
            rows = iter(cursor.fetchall())
        for seq in range(start, end):
            machines = []
            for mid in range(1, len(EQUIPMENT) + 1):
                row = next(rows, None)
                if not row or row[:2] != (seq, mid):
                    raise ValueError(f"Неполный шаг {seq}, объект {mid}")
                machines.append((mid, row[3], row[4]))
            yield row[2], machines
