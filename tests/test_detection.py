import unittest
from unittest.mock import patch

from src.simulation.simulator import iter_ticks
from src.simulation.telemetry_modes import MODES, detect_events


class OnlineRules(unittest.TestCase):
    def test_detector_input_excludes_truth(self):
        with patch("src.detection.detection.detect_events", wraps=detect_events) as rules:
            next(iter_ticks(scenario="motor_overheating", start_step=350, error_rate=1))
        self.assertEqual(rules.call_count, 6)
        for call in rules.call_args_list:
            spec, batches, histories = call.args
            for rows in batches.values():
                for row in rows:
                    self.assertEqual(set(row), {"observer_id", *spec.fields, MODES[spec.kind][0]})

    def test_alarm_without_sensor_labels(self):
        _, frames = next(iter_ticks(scenario="motor_overheating", start_step=350, error_rate=0))
        current = next(f["point"] for f in frames if f["field"] == "current_a")
        self.assertFalse(current["events"])
        self.assertEqual({p["method"] for p in current["predictions"]}, {"load_residual"})

    def test_no_history_leak_between_runs(self):
        def run():
            return next(iter_ticks(scenario="bearing_wear", start_step=330))
        self.assertEqual(run(), run())
