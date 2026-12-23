import unittest

from src.models.equipment import EQUIPMENT
from src.simulation.accidents import FAULTS, STOP
from src.simulation.simulator import iter_ticks


def sample(step, scenario="motor_overheating", **options):
    _, frames = next(iter_ticks(start_step=step, scenario=scenario, error_rate=0, **options))
    return {(frame["machine_id"], frame["field"]): frame["point"] for frame in frames}


class AccidentTests(unittest.TestCase):
    def test_profiles(self):
        for name, fault in FAULTS.items():
            with self.subTest(name=name):
                mid = next(i for i, spec in enumerate(EQUIPMENT, 1) if spec.kind == fault.kind)
                critical = sample(350, name)
                baseline = sample(350, None)
                for key, point in critical.items():
                    if key[0] != mid:
                        self.assertEqual(point, baseline[key])
                    else:
                        self.assertEqual(point["incident"]["phase"], "critical")
                        self.assertFalse(point["events"])
                for field in fault.targets:
                    self.assertNotEqual(critical[mid, field]["ref"], baseline[mid, field]["ref"])
                stopped = sample(400, name)
                for field in STOP[fault.kind].split():
                    self.assertEqual(stopped[mid, field]["ref"], 0)
                self.assertEqual(sample(850, name), sample(850, None))

    def test_overheat(self):
        field = (1, "motor_temp_c")
        self.assertEqual(sample(99), sample(99, None))
        temperatures = [sample(step)[field]["ref"] for step in (100, 200, 300, 400, 450, 600)]
        self.assertEqual(temperatures[:4], sorted(temperatures[:4]))
        self.assertEqual(temperatures[3], 105)
        self.assertGreater(temperatures[3], temperatures[4])
        self.assertGreater(temperatures[4], temperatures[5])
        self.assertEqual(sample(950, repeat=True)[field]["incident"]["elapsed_s"], 0)
