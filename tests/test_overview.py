import unittest
from unittest.mock import patch

from src.transport.mqtt import MQTTStream


class OverviewTests(unittest.TestCase):
    def setUp(self):
        self.bridge = MQTTStream(machines={str(i): {"fields": {"x": {}, "y": {}}}
                                          for i in (1, 2)})

    def send(self, mid, field, t, **extra):
        self.bridge._dispatch(str(mid), field, {"t": t, "events": [], **extra})

    def test_ignore_truth_and_wait_for_complete_tick(self):
        self.send(1, "x", 1, incident={"title":"failure"}, events=[{"label": True}])
        self.assertEqual(self.bridge.overview(), {})
        self.send(1, "y", 1)
        self.assertEqual(self.bridge.overview()["1"], {"fields": [], "diagnosis": None})
        self.send(1, "x", 2, predictions=[{"method":"cusum"}])
        self.assertFalse(self.bridge.overview()["1"]["fields"])
        self.send(1, "y", 2)
        self.assertEqual(self.bridge.overview()["1"]["fields"], ["x"])

    @patch("src.transport.mqtt.monotonic")
    def test_independent_timeout_and_recovery(self, clock):
        for mid in (1,2):
            clock.return_value = mid*3
            for key in ("x","y"):
                self.send(mid,key,1,diagnosis={"title":str(mid)})
        self.assertEqual(self.bridge.overview()["1"]["diagnosis"]["title"], "1")
        clock.return_value = 7
        self.assertEqual(set(self.bridge.overview()), {"2"})
        for key in ("x","y"):
            self.send(2,key,2)
        self.assertIsNone(self.bridge.overview()["2"]["diagnosis"])
