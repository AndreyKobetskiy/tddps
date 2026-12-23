import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

from scripts.archive_telemetry import INSERT_TELEMETRY, UPSERT_INCIDENTS, write_batch


class ArchiveTests(unittest.TestCase):
    @patch("scripts.archive_telemetry.execute_values")
    def test_incident_is_rolled_up_once_per_run_with_late_frames(self, execute_values):
        received = datetime(2026, 6, 1, tzinfo=timezone.utc)

        def frame(mid, run, elapsed, phase, diagnosis=None, field="motor_temp_c"):
            point = {
                "t": 100_000 + elapsed * 1000,
                "incident": {"id": "motor_overheating", "title": "Overheating",
                             "elapsed_s": elapsed, "label": phase},
                "diagnosis": {"title": diagnosis} if diagnosis else None,
            }
            return ((mid, 1), (run, 1, field, point["t"], received + timedelta(seconds=mid), point))

        run_a = "8861f7fe-4af9-465f-88cf-feefad365d30"
        run_b = "914960d3-7301-4c32-ad96-5771e65c8d36"
        batch = [frame(1, run_a, 20, "Critical", "Later"),
                 frame(2, run_a, 12, "Warning", "First"),
                 frame(3, run_a, 12, "Warning", "First", "case_temp_c"),
                 frame(4, run_b, 0, "Degrading")]
        connection = MagicMock()
        write_batch(connection, batch)

        telemetry, incident = execute_values.call_args_list
        self.assertEqual(telemetry.args[1], INSERT_TELEMETRY)
        self.assertEqual(len(telemetry.args[2]), 4)
        self.assertEqual(incident.args[1], UPSERT_INCIDENTS)
        first, second = incident.args[2]
        self.assertEqual(first[:3], (run_a, 1, 100_000))
        self.assertEqual(first[-5:], (received + timedelta(seconds=1), 120_000,
                                     "Critical", 112_000, "First"))
        self.assertEqual(second[:3], (run_b, 1, 100_000))
        self.assertEqual(second[-3:], ("Degrading", None, None))
        connection.__exit__.assert_called_once_with(None, None, None)
