import unittest
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory

from src.transport.contract import flatten_point
from src.dashboard.data import build_dataset
from src.simulation.simulator import iter_ticks
from src.transport.stream import iter_frames
from src.detection.twin import attach_current_twin
from src.simulation.telemetry_modes import generate


class LatheTwin(unittest.TestCase):
    def test_measurements_only(self):
        point = {"t": 123, "ref": 1000, "readings": {"1": 9, "2": None}}
        attach_current_twin("lathe", {1: 49, 2: 50, 3: 99}, point)
        self.assertEqual(point["twin"], {
            "load_pct": 50, "current_a": 8.5, "residuals_a": {"1": .5}})
        self.assertEqual(flatten_point(point)["twin_current_a"], 8.5)

    def test_missing_and_zero(self):
        point = {"readings": {}}
        attach_current_twin("lathe", {1: None, 2: float("nan")}, point)
        self.assertNotIn("twin", point)
        attach_current_twin("lathe", {1: 0}, point)
        self.assertEqual(point["twin"]["current_a"], 2.5)

    def test_sources(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "data"
            generate(root, 5, 42)
            dataset = build_dataset(root, 1, 1, set(), set(), None, True)
        ticks = iter_ticks()
        for frames in (iter_frames(dataset), (f for _ in range(5) for f in next(ticks)[1])):
            loads, estimates = {}, {}
            for frame in frames:
                point = frame["point"]
                if frame["field"] == "load_pct":
                    loads[point["t"]] = median(point["readings"].values())
                if frame["field"] == "current_a":
                    estimates[point["t"]] = point["twin"]["load_pct"]
                else:
                    self.assertNotIn("twin", point)
            self.assertEqual(len(estimates), 5)
            self.assertEqual(estimates, loads)
