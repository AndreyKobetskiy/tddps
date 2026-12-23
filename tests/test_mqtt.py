import asyncio
import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from src.transport.contract import flatten_point, publish_frame
from src.transport.mqtt import MQTTStream
from src.simulation.simulator import iter_ticks
from src.transport.stream import iter_frames


class Compatibility(unittest.IsolatedAsyncioTestCase):
    async def test_both_consumers(self):
        _, frames = next(iter_ticks(42))
        dashboard = Path(__file__).resolve().parents[1] / "config/grafana/provisioning/dashboards/telemetry.json"
        topics = set()
        def collect(obj):
            if "topic" in obj:
                topics.add(obj["topic"])
            if obj.get("type") == "timeseries":
                first = obj["transformations"][0]
                self.assertEqual(first["id"], "filterByValue")
                self.assertEqual(first["options"]["type"], "exclude")
                self.assertEqual(first["options"]["filters"], [
                    {"fieldName": "Time", "config": {"id": "isNull", "options": {}}},
                ])
                transforms = {t["id"]: t["options"] for t in obj["transformations"]}
                excluded = transforms["organize"]["excludeByName"]
                self.assertTrue(excluded.get("time"))
                self.assertTrue(excluded.get("anomaly"))
                rule = next(r for r in obj["fieldConfig"]["overrides"]
                            if r["matcher"]["id"] == "byRegexp")
                self.assertRegex("Аномалия · 12", rule["matcher"]["options"])
                self.assertNotRegex("obs_12", rule["matcher"]["options"])
                props = {v["id"]: v["value"] for v in rule["properties"]}
                self.assertEqual(props["custom.drawStyle"], "points")
                self.assertEqual(props["color"]["fixedColor"], "#FF3030")
                self.assertFalse(excluded.get("Time"))
            return obj
        config = json.loads(dashboard.read_text(encoding="utf-8"), object_hook=collect)
        self.assertEqual(config["time"], {"from": "now-1m", "to": "now"})
        self.assertTrue(topics)
        self.assertLessEqual(topics, {f"telemetry/{f['machine_id']}/{f['field']}" for f in frames})

        replay = iter_frames({"machines": [{"id": 1, "events": [],
            "segments": [{"t": [123], "series": {"speed_rpm": {
                "ref": [10], "obs": {"1": [0], "2": [None]}}}}]}]})
        bridge = MQTTStream()
        bridge.loop = asyncio.get_running_loop()
        for frame in (frames[0], next(replay)):
            client = Mock()
            publish_frame(client, frame)
            grafana, live = client.publish.call_args_list
            self.assertEqual(grafana.args[0], "telemetry/1/speed_rpm")
            flat = json.loads(grafana.args[1])
            point = frame["point"]
            self.assertEqual(flat["time"], point["t"])
            self.assertEqual(flat["ref"], point["ref"])
            self.assertNotIn("anomaly", flat)
            self.assertEqual({k: v for k, v in flat.items() if k.startswith("anomaly_")},
                             {f"anomaly_{e['observer']}": e["value"] for e in point["events"]})
            self.assertEqual({k: v for k, v in flat.items() if k.startswith("obs_")},
                             {f"obs_{k}": v for k, v in point["readings"].items() if v is not None})
            stream = bridge.points(1, "speed_rpm")
            task = asyncio.create_task(anext(stream))
            await asyncio.sleep(0)
            for topic, body in [(live.args[0], b"bad"), (live.args[0], "{}"),
                                ("dashboard/2/speed_rpm", live.args[1]), live.args]:
                bridge._on_message(None, None, SimpleNamespace(topic=topic, payload=body))
            self.assertEqual(await asyncio.wait_for(task, 1), json.loads(json.dumps(point)))
            await stream.aclose()
            self.assertFalse(bridge.subscribers)

    def test_simultaneous_markers(self):
        point = {"t": 123, "ref": 12, "readings": {"1": 0, "2": -3.5, "3": None},
                 "events": [{"observer": 1, "value": 0}, {"observer": 2, "value": -3.5},
                            {"observer": 3, "value": None}]}
        self.assertEqual(flatten_point(point), {
            "time": 123, "ref": 12, "obs_1": 0, "obs_2": -3.5,
            "anomaly_1": 0, "anomaly_2": -3.5,
        })

    def test_run_id_is_available_in_full_frame_only(self):
        _, frames = next(iter_ticks(42))
        frame = frames[0]
        client = Mock()
        run_id = "097abef4-3729-4b40-9d97-e89a82f2e555"
        publish_frame(client, frame, run_id=run_id)
        grafana, live = (json.loads(call.args[1]) for call in client.publish.call_args_list)
        self.assertEqual(live["point"]["run_id"], run_id)
        self.assertNotIn("run_id", grafana)
        self.assertNotIn("run_id", frame["point"])

    def test_resubscribe(self):
        bridge = MQTTStream()
        client = Mock()
        for _ in range(2):
            bridge._on_connect(client, None, None, 0, None)
        self.assertEqual(client.subscribe.call_count, 2)
        client.subscribe.assert_called_with("dashboard/+/+", qos=1)
