import unittest

from src.models.equipment import EQUIPMENT
from src.detection.process_rules import ProcessRules, RULES
from src.simulation.telemetry_modes import MODES, reference_state


class ProcessTests(unittest.TestCase):
    def test_nominal_switches(self):
        for mid, spec in enumerate(EQUIPMENT, 1):
            detector = ProcessRules()
            for step in range(1020):
                values, mode = reference_state(spec, mid, step)
                readings = {f: {1: v} for f, v in zip(spec.fields, values)}
                readings[MODES[spec.kind][0]] = {1: mode, 2: mode}
                self.assertFalse(list(detector.predict(spec, step * 100, readings)))

    def test_spike_and_persistent_change(self):
        spec = EQUIPMENT[4]
        detector = ProcessRules()
        fired = set()
        for step in range(100):
            values, mode = reference_state(spec, 5, step)
            readings = {f: {1: v} for f, v in zip(spec.fields, values)}
            readings["conveyor_mode"] = {1: mode}
            if step == 35 or step >= 60:
                readings["tracking_offset_mm"][1] = 20
            for field, event in detector.predict(spec, step * 100, readings):
                self.assertGreaterEqual(step, 60)
                self.assertEqual(field, "tracking_offset_mm")
                fired.add(event["method"])
        self.assertEqual(fired, set(RULES))
