"""Repeatable, independent fault scheduling in 100 ms simulation ticks."""
import random

from src.simulation.accidents import DURATION, FAULTS


class RandomSchedule:
    def __init__(self, machines, seed, delay, interval):
        self.low, self.high = interval
        if delay < 0 or not 0 < self.low <= self.high:
            raise ValueError("Invalid fault timing")
        self.rng = random.Random(f"faults:{seed}")
        self.profiles = {
            m["id"]: [code for code, fault in FAULTS.items() if fault.kind == m["kind"]]
            for m in machines
        }
        self.counts = dict.fromkeys(self.profiles, 0)
        self.active = {}
        self.next_start = delay

    def advance(self, step):
        # Replay skipped starts when iter_ticks starts partway through a run.
        while self.next_start <= step:
            at = self.next_start
            free = [mid for mid in self.profiles
                    if mid not in self.active or self.active[mid][1] + DURATION <= at]
            if not free:
                self.next_start = min(start + DURATION for _, start in self.active.values())
                continue
            # Random order with balanced coverage, including at long intervals.
            fewest = min(self.counts[mid] for mid in free)
            mid = self.rng.choice([mid for mid in free if self.counts[mid] == fewest])
            self.active[mid] = self.rng.choice(self.profiles[mid]), at
            self.counts[mid] += 1
            self.next_start = at + self.rng.randint(self.low, self.high)
        for mid, (_, start) in list(self.active.items()):
            if step - start >= DURATION:
                del self.active[mid]
        return self.active


class ExperimentSchedule:
    """Ten consecutive blocks with two waves per block."""
    profiles = {
        "lathe": ("motor_overheating", "bearing_wear"),
        "pump": ("cavitation", "clogged_filter"),
        "compressor": ("compressor_overheating", "air_leak"),
        "furnace": ("heater_failure", "insulation_loss"),
        "conveyor": ("roller_jam", "belt_drift"),
        "chiller": ("refrigerant_leak", "fan_failure"),
    }
    blocks = 10
    block_steps = 2000
    steps = blocks * block_steps

    def __init__(self, machines):
        self.plan = [
            (block * self.block_steps + 100 + 20 * (m["id"] - 1) + 900 * wave,
             m["id"], self.profiles[m["kind"]][wave])
            for block in range(self.blocks)
            for wave in range(2)
            for m in machines
        ]

    def advance(self, step):
        return {mid: (code, start) for start, mid, code in self.plan
                if start <= step < start + DURATION}
