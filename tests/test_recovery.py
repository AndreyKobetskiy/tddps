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

    def test_restart_still_detects_overheating(self):
        from src.detection.pipeline import Analyzer

        analyzer = Analyzer(1)
        spec = EQUIPMENT[0]
        mode, categories, _ = MODES[spec.kind]
        for step in range(20):
            level = .1 if step < 5 else .8
            readings = {field: {1: base + gain * level}
                        for field, base, gain in zip(spec.fields, spec.base, spec.response)}
            readings[mode] = {1: categories[0 if step < 5 else 2]}
            readings["load_pct"][1] = 0 if step < 5 else 80
            readings["current_a"][1] = 2.5 + .12 * readings["load_pct"][1]
            if step >= 5:
                readings["motor_temp_c"][1] = 105
                readings["case_temp_c"][1] = 76
            result = analyzer.predict(step * 100, readings)
        self.assertEqual(result["motor_temp_c"]["diagnosis"]["id"], "motor_overheating")

    def test_repeated_restart_with_circulation_or_unchanged_mode(self):
        from scripts.recovery_experiment import evaluate

        for name in ("fan_failure", "roller_jam", "clogged_filter"):
            with self.subTest(name=name):
                cycles = evaluate((name, 43))
                self.assertEqual(len(cycles), 3)
                for row in cycles:
                    self.assertEqual(row[3:6], [1, 0, 0], row)
