"""Bounded PostgreSQL generation and per-machine sequential diagnosis."""
import argparse
import csv
import io
import json
import re
import resource
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from contextlib import closing, contextmanager
from multiprocessing import get_context
from uuid import UUID, uuid4

import psycopg2
from psycopg2.extras import Json, execute_values

from src.detection.pipeline import Analyzer
from src.models.equipment import EQUIPMENT
from src.simulation.simulator import iter_measurements


def parse_size(value):
    match = re.fullmatch(r"([1-9][0-9]*)(MiB|GiB|MB|GB)", value, re.I)
    if not match:
        raise argparse.ArgumentTypeError("Пример размера: 100MiB, 10GiB или 10GB")
    units = {"mib": 2**20, "gib": 2**30, "mb": 10**6, "gb": 10**9}
    return int(match[1]) * units[match[2].lower()]


@contextmanager
def run_record(db, dataset, phase, target, batch, workers):
    run = str(uuid4())
    with db, db.cursor() as cur:
        cur.execute("""INSERT INTO benchmark.runs
            (id,dataset_id,phase,target_bytes,batch_size,workers) VALUES (%s,%s,%s,%s,%s,%s)""",
                    (run, dataset, phase, target, batch, workers))
    print(f"{phase} dataset_id={dataset} run_id={run}", flush=True)
    error = None
    try:
        yield run
    except BaseException as exc:
        error = repr(exc)[:500]
        raise
    finally:
        with db, db.cursor() as cur:
            cur.execute("""UPDATE benchmark.runs SET finished=clock_timestamp(),status=%s,error=%s
                           WHERE id=%s RETURNING extract(epoch FROM finished-started)""",
                        ("failed" if error else "done", error, run))
            elapsed = float(cur.fetchone()[0])
            cur.execute("""SELECT sum(n),sum(size),sum(cpu),max(peak),sum(a),sum(d)
                FROM (SELECT sum(samples) n,sum(bytes) size,sum(cpu_s) cpu,max(peak_kib) peak,
                      sum(alarms) a,sum(diagnoses) d FROM benchmark.metrics
                      WHERE run_id=%s GROUP BY machine_id) t""", (run,))
            n, size, cpu, peak, alarms, diagnoses = cur.fetchone()
            if n:
                print(f"{phase} {n} samples, {size} bytes, {elapsed:.2f}s, "
                      f"{float(size)/2**20/elapsed:.2f} MiB/s, {float(n)/elapsed:.0f} samples/s, "
                      f"CPU {cpu:.2f}s, max task RSS {peak/1024:.1f} MiB, "
                      f"alarm samples={alarms}, diagnosis samples={diagnoses}", flush=True)


def metric(cur, run, mid, end, count, size, started, alarms=0, diagnoses=0):
    cur.execute("""INSERT INTO benchmark.metrics
        (run_id,machine_id,end_seq,samples,bytes,cpu_s,peak_kib,alarms,diagnoses)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (run, mid, end, count, size, time.process_time()-started,
                 resource.getrusage(resource.RUSAGE_SELF).ru_maxrss, alarms, diagnoses))


def generate(db, target, batch, seed):
    dataset = str(uuid4())
    params = dict(seed=seed, scenario="random", error_rate=0)
    source = iter_measurements(**params)
    with db, db.cursor() as cur:
        cur.execute("""INSERT INTO raw.datasets(dataset_id,steps,parameters,ready)
                       VALUES (%s,1,%s,false)""", (dataset, Json(params)))
    total = seq = 0
    with run_record(db, dataset, "generate", target, batch, 1) as run:
        while total < target:
            cpu = time.process_time()
            start = seq
            raw, truth = io.StringIO(), io.StringIO()
            measurements, labels = csv.writer(raw), csv.writer(truth)
            estimate = 0
            for _ in range(batch):
                timestamp, machines = next(source)
                for mid, readings, annotations in machines:
                    payload = json.dumps(readings, ensure_ascii=False, allow_nan=False)
                    estimate += len(payload.encode())
                    measurements.writerow((dataset, seq, mid, timestamp, payload))
                    labels.writerow((dataset, seq, mid, json.dumps(annotations, ensure_ascii=False)))
                seq += 1
                if total + estimate >= target:
                    break
            with db, db.cursor() as cur:
                for table, data in (("raw.samples", raw), ("truth.samples", truth)):
                    data.seek(0)
                    cur.copy_expert(f"COPY {table} FROM STDIN WITH (FORMAT CSV)", data)
                cur.execute("""SELECT sum(octet_length(readings::text)) FROM raw.samples
                    WHERE dataset_id=%s AND seq >= %s AND seq < %s""", (dataset, start, seq))
                size = int(cur.fetchone()[0])
                total += size
                metric(cur, run, 0, seq, (seq-start)*len(EQUIPMENT), size, cpu)
                cur.execute("""UPDATE raw.datasets SET steps=%s,payload_bytes=%s,ready=%s
                               WHERE dataset_id=%s""", (seq, total, total >= target, dataset))
            if total // (100*2**20) != (total-size) // (100*2**20):
                print(f"Generated {total/2**20:.1f} MiB of {target/2**20:.1f}", flush=True)
    return dataset


def analyze_machine(task):
    dataset, run, mid, steps, batch = task
    analyzer = Analyzer(mid)
    previous = ([], None)
    total = 0
    with closing(psycopg2.connect("")) as db:
        for start in range(0, steps, batch):
            cpu = time.process_time()
            end = min(steps, start+batch)
            with db, db.cursor() as cur:
                cur.execute("""SELECT seq,model_time_ms,readings::text FROM raw.samples
                    WHERE dataset_id=%s AND machine_id=%s AND seq >= %s AND seq < %s
                    ORDER BY seq""", (dataset, mid, start, end))
                if cur.rowcount != end-start:
                    raise ValueError(f"Missing samples: machine {mid}, batch {start}")
                size = alarms = diagnoses = 0
                changes = []
                for expected, (seq, timestamp, payload) in enumerate(cur, start):
                    if seq != expected:
                        raise ValueError(f"Unexpected step {seq}, expected {expected}")
                    size += len(payload.encode())
                    readings = {field: {int(k): v for k, v in values.items()}
                                for field, values in json.loads(payload).items()}
                    result = analyzer.predict(timestamp, readings)
                    signals = sorted((field, event["method"], event["observer"])
                                     for field, point in result.items()
                                     for event in point.get("predictions", ()))
                    diagnosis = next(iter(result.values())).get("diagnosis", {}).get("id")
                    alarms += bool(signals)
                    diagnoses += bool(diagnosis)
                    if (signals, diagnosis) != previous:
                        changes.append((run, mid, seq, Json(signals), diagnosis))
                        previous = signals, diagnosis
                if changes:
                    execute_values(cur, "INSERT INTO benchmark.events VALUES %s", changes)
                metric(cur, run, mid, end, end-start, size, cpu, alarms, diagnoses)
                total += size
    return total


def analyze(db, dataset, batch, workers):
    with db, db.cursor() as cur:
        cur.execute("SELECT steps,payload_bytes FROM raw.datasets WHERE dataset_id=%s AND ready",
                    (dataset,))
        row = cur.fetchone()
        if not row:
            raise ValueError("Датасет не найден или ещё не готов")
        steps, target = row
        if target is None:
            cur.execute("SELECT sum(octet_length(readings::text)) FROM raw.samples WHERE dataset_id=%s",
                        (dataset,))
            target = int(cur.fetchone()[0])
    with run_record(db, dataset, "batch", target, batch, workers) as run:
        tasks = [(dataset, run, mid, steps, batch) for mid in range(1, len(EQUIPMENT)+1)]
        with ProcessPoolExecutor(workers, mp_context=get_context("spawn")) as pool:
            pending = {pool.submit(analyze_machine, task): task[2] for task in tasks}
            processed = 0
            for future in as_completed(pending):
                size = future.result()
                processed += size
                print(f"Machine {pending[future]}: {steps} samples, {size} bytes", flush=True)
            if processed != target:
                raise ValueError("Обработанный объём отличается от исходного")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["generate", "batch", "benchmark"])
    parser.add_argument("--size", type=parse_size, default="100MiB")
    parser.add_argument("--dataset", type=UUID)
    parser.add_argument("--batch-size", type=int, default=500)
    parser.add_argument("--workers", type=int, choices=range(1, len(EQUIPMENT)+1), default=6)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    if not 1 <= args.batch_size <= 10000:
        parser.error("--batch-size: 1..10000")
    if args.action == "batch" and not args.dataset:
        parser.error("Укажите --dataset")
    with closing(psycopg2.connect("")) as db:
        dataset = str(args.dataset)
        if args.action != "batch":
            dataset = generate(db, args.size, args.batch_size, args.seed)
        if args.action != "generate":
            analyze(db, dataset, args.batch_size, args.workers)


if __name__ == "__main__":
    main()
