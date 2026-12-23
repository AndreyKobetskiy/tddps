import argparse
import json
import unittest
from unittest.mock import MagicMock, patch

from scripts.benchmark import analyze_machine, parse_size
from src.simulation.simulator import iter_measurements


class BenchmarkTests(unittest.TestCase):
    def test_size(self):
        self.assertEqual(parse_size("10GiB"), 10737418240)
        self.assertEqual(parse_size("10GB"), 10000000000)
        self.assertEqual(parse_size("100MiB"), 104857600)
        for value in ("-1MB", "0GiB", "10", "2MBX"):
            with self.assertRaises(argparse.ArgumentTypeError):
                parse_size(value)

    def analyze(self, rows, batch):
        db = MagicMock()
        cur = db.cursor.return_value.__enter__.return_value

        def execute(sql, args):
            self.assertIn("FROM raw.samples", sql)
            self.assertNotIn("truth", sql)
            data = rows[args[-2]:args[-1]]
            cur.__iter__.return_value = data
            cur.rowcount = len(data)

        cur.execute.side_effect = execute
        changes = []
        with patch("scripts.benchmark.psycopg2.connect", return_value=db), \
             patch("scripts.benchmark.metric") as metrics, \
             patch("scripts.benchmark.execute_values",
                   side_effect=lambda cursor, sql, data: changes.extend(data)):
            size = analyze_machine(("dataset", "run", 1, len(rows), batch))
        self.assertEqual(size, sum(len(payload.encode()) for _, _, payload in rows))
        self.assertEqual(sum(call.args[4] for call in metrics.call_args_list), len(rows))
        return [(row[2], row[3].adapted, row[4]) for row in changes]

    def test_state_survives_partial_batches(self):
        stream = iter_measurements(scenario="motor_overheating", delay=10,
                                   only_machine=1, error_rate=0)
        rows = []
        for seq in range(130):
            t, machines = next(stream)
            rows.append((seq, t, json.dumps(machines[0][1])))
        expected = self.analyze(rows, 130)
        self.assertIn("motor_overheating", [change[2] for change in expected])
        self.assertEqual(self.analyze(rows, 7), expected)
        rows[0] = (1, rows[0][1], rows[0][2])
        with self.assertRaisesRegex(ValueError, "Unexpected step"):
            self.analyze(rows, 7)
