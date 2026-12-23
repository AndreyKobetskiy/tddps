"""Evaluate first diagnosis before trip. Only this scorer sees the fault labels."""
import csv
from itertools import islice
from multiprocessing import get_context
from statistics import median

from src.models.equipment import EQUIPMENT
from scripts.experiment import RESULTS, DELAYS, TRIP
from src.simulation.accidents import FAULTS
from src.simulation.simulator import iter_ticks


def evaluate(pair):
    seed, rate = pair
    rows = []
    control = iter_ticks(seed, error_rate=rate)
    for step, (_, frames) in enumerate(islice(control, max(DELAYS) + TRIP)):
        if step in DELAYS:
            first = {}
        if step < min(DELAYS):
            continue
        for frame in frames:
            diagnosis = frame["point"].get("diagnosis")
            if diagnosis:
                first.setdefault(frame["machine_id"], (diagnosis["id"], step))
        if (step + 1 - TRIP) in DELAYS:
            start = step + 1 - TRIP
            for mid in range(1, len(EQUIPMENT)+1):
                code, tick = first.get(mid, ("", None))
                rows.append([rate, seed, mid, start/10, "healthy", code,
                             (tick-start)/10 if code else ""])
    for name, fault in FAULTS.items():
        mid = next(i for i, spec in enumerate(EQUIPMENT, 1) if spec.kind == fault.kind)
        for start in DELAYS:
            stream = iter_ticks(seed, scenario=name, delay=start, error_rate=rate, only_machine=mid)
            code = elapsed = ""
            for step, (_, frames) in enumerate(islice(stream, start + TRIP)):
                diagnosis = frames[0]["point"].get("diagnosis")
                if diagnosis and step >= start:
                    code, elapsed = diagnosis["id"], (step-start)/10
                    break
            rows.append([rate, seed, mid, start/10, name, code, elapsed])
    return rows


def main():
    RESULTS.mkdir(exist_ok=True)
    with get_context("spawn").Pool(6) as pool:
        rows = sum(pool.map(evaluate, [(s,r) for s in (42,43,44) for r in (0,.07)]), [])
    with open(RESULTS / "diagnoses.csv", "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["error_rate","seed","machine","start_s","truth","first_diagnosis","delay_s"])
        writer.writerows(rows)
    with open(RESULTS / "diagnosis_summary.csv", "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["error_rate","truth","runs","correct","wrong","unknown","median_correct_s"])
        for rate in (0,.07):
            for name in [*FAULTS,"all","healthy"]:
                group = [r for r in rows if r[0]==rate and
                         (r[4]==name or (name=="all" and r[4]!="healthy"))]
                times = [r[6] for r in group if r[4]==r[5]]
                wrong = sum(bool(r[5]) and r[4]!=r[5] for r in group)
                writer.writerow([rate,name,len(group),len(times),wrong,
                                 len(group)-len(times)-wrong,round(median(times),2) if times else ""])


if __name__ == "__main__":
    main()
