from itertools import islice
import unittest

from src.simulation.accidents import DURATION, FAULTS
from src.simulation.schedule import ExperimentSchedule
from src.simulation.simulator import catalog, iter_ticks


class FullExperimentTests(unittest.TestCase):
    def test_plan_covers_every_profile_ten_times_with_recovery(self):
        machines = catalog()
        schedule = ExperimentSchedule(machines)
        self.assertEqual(schedule.steps, 20_000)
        self.assertEqual(len(schedule.plan), 120)
        for block in range(10):
            profiles = [code for start, _, code in schedule.plan if start // 2000 == block]
            self.assertCountEqual(profiles, FAULTS.keys())
        for start, mid, code in schedule.plan:
            self.assertEqual(machines[mid - 1]["kind"], FAULTS[code].kind)
            self.assertLess(start + DURATION, schedule.steps)
            self.assertNotIn(mid, schedule.advance(start - 1))
            self.assertEqual(schedule.advance(start)[mid], (code, start))
            self.assertEqual(schedule.advance(start + DURATION - 1)[mid], (code, start))
            self.assertNotIn(mid, schedule.advance(start + DURATION))

    def test_original_block_first_diagnoses_before_trip(self):
        schedule = ExperimentSchedule(catalog())
        ticks = iter_ticks(seed=42, scenario="full_experiment", error_rate=0)
        first = {}
        for step, (_, frames) in enumerate(islice(ticks, schedule.block_steps)):
            active = schedule.advance(step)
            for frame in frames:
                mid, point = frame["machine_id"], frame["point"]
                if mid not in active:
                    self.assertNotIn("incident", point)
                    self.assertNotIn("predictions", point, (mid, step, frame["field"]))
                    self.assertNotIn("diagnosis", point, (mid, step))
                    continue
                code, start = active[mid]
                self.assertEqual(point["incident"]["id"], code)
                if step - start < 300 and point.get("diagnosis"):
                    first.setdefault(code, point["diagnosis"]["id"])
        self.assertEqual(first, {code: code for code in FAULTS})
