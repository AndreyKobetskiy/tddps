import json
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from scripts.mqtt_simulate import stream
from scripts.pipeline import Assembler, Detector, HEADER
from src.simulation.simulator import iter_measurements, iter_ticks


class PipelineTests(unittest.TestCase):
    def test_wire_round_trip_matches_local_experiment(self):
        options = dict(scenario="motor_overheating", start_step=350, error_rate=1)
        tick = next(iter_measurements(**options))
        with patch("scripts.mqtt_simulate.mqtt.Client") as client:
            stream(SimpleNamespace(host="", port=1883, interval=0), [tick], "dataset")
        detector, assembler = Detector(), Assembler()
        processed, display = Mock(), Mock()
        messages = client.return_value.publish.call_args_list
        self.assertEqual(len(messages), 12)
        for call in messages:
            topic, body = call.args
            if topic.startswith("raw/"):
                data = json.loads(body)
                self.assertEqual(set(data), {*HEADER, "readings"})
                detector.handle(processed, "raw", data)
                detector.handle(processed, "raw", data)
        self.assertEqual(processed.publish.call_count, 6)
        # Deliver analysis before labels, including an unrelated run at the same time.
        for call in processed.publish.call_args_list:
            assembler.handle(display, "processed", json.loads(call.args[1]))
        for call in messages:
            if call.args[0].startswith("truth/"):
                data = json.loads(call.args[1])
                assembler.handle(display, "truth", dict(data, run_id="other"))
        display.publish.assert_not_called()
        for call in messages:
            if call.args[0].startswith("truth/"):
                assembler.handle(display, "truth", json.loads(call.args[1]))
        actual = []
        for call in display.publish.call_args_list:
            if call.args[0].startswith("dashboard/"):
                frame = json.loads(call.args[1])
                for key in ("seq", "dataset_id", "run_id"):
                    frame["point"].pop(key)
                actual.append(frame)
        self.assertEqual(actual, json.loads(json.dumps(next(iter_ticks(**options))[1])))

    def test_history_is_scoped_to_run(self):
        worker, broker = Detector(), Mock()
        timestamp, machines = next(iter_measurements())
        raw = dict(machine_id=1, t=timestamp, seq=1, schema_version=1,
                   readings=machines[0][1], dataset_id=None, run_id="first")
        worker.handle(broker, "raw", raw)
        worker.handle(broker, "raw", dict(raw, seq=0))
        worker.handle(broker, "raw", dict(raw, run_id="second", seq=0))
        self.assertEqual(broker.publish.call_count, 2)
        self.assertIsNot(worker.states["first", 1][1], worker.states["second", 1][1])
