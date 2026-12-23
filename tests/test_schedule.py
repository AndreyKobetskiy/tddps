import unittest
from itertools import islice

from src.simulation.accidents import DURATION, FAULTS
from src.simulation.schedule import RandomSchedule
from src.simulation.simulator import catalog, iter_ticks


class ScheduleTests(unittest.TestCase):
    def test_coverage_replay_and_spacing(self):
        def starts(seed):
            schedule = RandomSchedule(catalog(), seed, 17, (150, 450))
            result = []
            for step in range(10000):
                for mid, (name, at) in schedule.advance(step).items():
                    if step == at:
                        self.assertEqual(FAULTS[name].kind, catalog()[mid-1]["kind"])
                        result.append((step, mid, name))
            return result
        events = starts(42)
        self.assertEqual(events, starts(42))
        self.assertNotEqual(events, starts(43))
        self.assertEqual(events[0][0], 17)
        self.assertEqual(len({mid for _,mid,_ in events[:6]}), 6)
        for a, b in zip(events, events[1:]):
            self.assertTrue(150 <= b[0]-a[0] <= 450)

    def test_saturation_does_not_interrupt_faults(self):
        plan = RandomSchedule(catalog(), 42, 0, (1, 1))
        full = plan.advance(5).copy()
        self.assertEqual(len(full), 6)
        self.assertEqual(plan.advance(DURATION-1), full)
        after = plan.advance(DURATION)
        self.assertEqual(sum(after[k] != full[k] for k in full), 1)
        self.assertEqual(after, RandomSchedule(catalog(), 42, 0, (1, 1)).advance(DURATION))

    def test_live_frames_with_six_concurrent_faults(self):
        for step, (_, frames) in enumerate(islice(iter_ticks(
                scenario="random", delay=1, accident_interval=(2,2), error_rate=0), 12)):
            active = {f["machine_id"] for f in frames if "incident" in f["point"]}
            self.assertEqual(len(active), (step+1)//2)
