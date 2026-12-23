import unittest
from src.detection.detection import OnlineCurrentHistory
from src.detection.process_rules import ProcessRules
from src.models.equipment import EQUIPMENT
from src.simulation.telemetry_modes import reference_state, MODES


class RecoveryTests(unittest.TestCase):
    def test_independent_recovery_and_retrigger(self):
        rules = ProcessRules()
        spec = EQUIPMENT[4]
        for step in range(340):
            values, mode = reference_state(spec, 5, step)
            readings = {f: {1: v} for f, v in zip(spec.fields, values)}
            readings[MODES[spec.kind][0]] = {1: mode, 2: mode}
            readings["belt_tension_n"][1] += 500
            if step < 200 or step >= 320:
                readings["tracking_offset_mm"][1] += 20
            alarms = set((field, event["method"]) for field, event in
                         rules.predict(spec, step*100, readings))
            if step > 10:
                self.assertIn(("belt_tension_n", "cusum"), alarms)
            if 204 <= step < 320:
                self.assertFalse(any(f == "tracking_offset_mm" for f, _ in alarms))
            if step >= 330:
                self.assertIn(("tracking_offset_mm", "cusum"), alarms)

    def test_current_after_long_shutdown(self):
        history = OnlineCurrentHistory()
        for i in range(750):
            self.assertGreater(history.score(i*100, -2.5), 5)
        self.assertLess(history.score(75000, .03), 5)
