"""Paired pre-trip comparison. Run with python -m scripts.experiment > experiments/comparison_clean.csv."""
import argparse
import csv
import sys
from itertools import islice
from pathlib import Path
from multiprocessing import get_context
from src.detection.process_rules import RULES

from src.models.equipment import EQUIPMENT
from src.simulation.accidents import FAULTS, PHASES
from src.simulation.simulator import iter_ticks
from src.simulation.telemetry_modes import reference_state

RESULTS = Path(__file__).resolve().parents[1] / "experiments"
TRIP = dict((phase, age) for age, phase, _ in PHASES)["tripped"]
METHODS = ("peer_median", "load_residual", "mode_mismatch")


def alarms(seed, scenario, delay, length, error_rate, mid=None):
    stream = iter_ticks(seed, scenario=scenario, delay=delay, error_rate=error_rate, only_machine=mid)
    for step, (_, frames) in enumerate(islice(stream, length)):
        for frame in frames:
            for pred in frame["point"].get("predictions", []):
                yield step, frame["machine_id"], pred["method"]


GROUPS = {method: (method,) for method in METHODS + RULES}
GROUPS.update(existing=METHODS, new=RULES, combined=METHODS + RULES)
DELAYS = (100, 400, 700)


def evaluate(args):
    seed, rate = args
    control = set(alarms(seed, None, 0, max(DELAYS) + TRIP, rate))
    rows = []
    for name, fault in FAULTS.items():
        mid = next(i for i, spec in enumerate(EQUIPMENT, 1) if spec.kind == fault.kind)
        for delay in DELAYS:
            _, mode = reference_state(EQUIPMENT[mid-1], mid, delay)
            trial = set(alarms(seed, name, delay, delay + TRIP, rate, mid))
            baseline = {event for event in control if event[1] == mid and event[0] < delay + TRIP}
            assert {e for e in trial if e[0] < delay} == {e for e in baseline if e[0] < delay}
            for method, rules in GROUPS.items():
                def times(events):
                    return sorted({t-delay for t, _, rule in events if rule in rules and t >= delay})
                hits = times(trial)
                extra = times(trial - baseline)
                rows.append([name, seed, delay/10, mode, method, len(hits),
                             hits[0]/10 if hits else "", (TRIP-hits[0])/10 if hits else "",
                             len(times(baseline)), rate, len(extra), extra[0]/10 if extra else ""])
    return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--noisy", action="store_true", help="Inject 7% sensor errors")
    rate = .07 if parser.parse_args().noisy else 0
    writer = csv.writer(sys.stdout)
    writer.writerow(["scenario", "seed", "start_s", "mode", "method",
                     "alarm_ticks", "first_s", "lead_s", "control_alarm_ticks", "error_rate",
                     "extra_ticks", "first_extra_s"])
    with get_context("spawn").Pool(3) as pool:
        for rows in pool.map(evaluate, [(seed, rate) for seed in (42, 43, 44)]):
            writer.writerows(rows)


if __name__ == "__main__":
    main()
