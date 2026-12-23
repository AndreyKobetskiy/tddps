"""Estimate lathe motor current from simultaneous load readings only."""
from math import isfinite
from statistics import median

from src.models.equipment import lathe_current


def valid(value):
    return type(value) in (float, int) and isfinite(value)


def attach_current_twin(kind, loads, point):
    if kind != "lathe":
        return
    samples = [value for value in loads.values() if valid(value)]
    if not samples:
        return
    load = median(samples)
    expected = lathe_current(load)
    point["twin"] = {
        "load_pct": load,
        "current_a": expected,
        "residuals_a": {
            observer: value - expected
            for observer, value in point["readings"].items() if valid(value)
        },
    }
