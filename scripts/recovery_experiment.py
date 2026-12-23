"""Score uninterrupted runs. Only this evaluator knows the incident schedule."""
import csv
import sys
from itertools import islice
from multiprocessing import get_context

from src.models.equipment import EQUIPMENT
from src.simulation.accidents import FAULTS, DURATION, PHASES
from src.simulation.simulator import iter_ticks

DELAY = 100
PERIOD = DELAY + DURATION
TRIP = next(age for age, phase, _ in PHASES if phase == "tripped")
CYCLES = 3


def evaluate(args):
    name, seed = args
    mid = next(i for i, spec in enumerate(EQUIPMENT, 1) if spec.kind == FAULTS[name].kind)
    stream = iter_ticks(seed, scenario=name, delay=DELAY, repeat=True, error_rate=0, only_machine=mid)
    rows = []
    was_active = False
    for step, (_, frames) in enumerate(islice(stream, CYCLES * PERIOD + DELAY)):
        cycle, offset = divmod(step, PERIOD)
        points = [frame["point"] for frame in frames if frame["field"] in EQUIPMENT[mid-1].fields]
        methods = {p["method"] for point in points for p in point.get("predictions", [])}
        active = bool(methods or any(p.get("diagnosis") for p in points))
        if offset == DELAY:
            detected = False
        if DELAY <= offset < DELAY + TRIP:
            detected |= active
        if cycle and offset < DELAY:
            if offset == 0:
                last = -1
                ticks = episodes = 0
                sources = set()
            if active:
                last = offset
                ticks += 1
                episodes += int(not was_active)
                sources.update(methods)
            if offset == DELAY-1:
                # Require at least two seconds continuously clear through the end.
                recovery = (last+1)/10 if last+1 <= DELAY-20 else ""
                rows.append([name,seed,cycle,int(detected),recovery,ticks,episodes," ".join(sorted(sources))])
        was_active = active
    return rows


if __name__ == "__main__":
    writer = csv.writer(sys.stdout)
    writer.writerow(["scenario","seed","cycle","pretrip_alarm","stable_s","false_ticks","new_episodes","methods"])
    with get_context("spawn").Pool(6) as pool:
        for rows in pool.map(evaluate, [(n,s) for n in FAULTS for s in (42,43,44)]):
            writer.writerows(rows)
