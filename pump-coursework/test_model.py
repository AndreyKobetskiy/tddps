import json
import struct
import unittest
from pathlib import Path

from model import PumpLoop, reference_results
from scenario import CYCLE_SECONDS, demo_phase


class PumpModelTests(unittest.TestCase):
    def test_reference_curve_has_independent_speed_check(self):
        *fit, check = reference_results()
        for point in fit:
            self.assertAlmostEqual(point["error_pct"], 0.0)
        self.assertAlmostEqual(check["predicted_mmhg"], 173.4694, places=4)
        self.assertAlmostEqual(check["error_pct"], 2.0408, places=4)

    def test_flow_decays_over_time_after_throttling(self):
        loop = PumpLoop(opening=.8)
        loop.advance(3500, .8, 15)
        before = loop.snapshot()
        loop.advance(3500, .35, .05)
        after = loop.snapshot()
        loop.advance(3500, .35, 10)
        settled = loop.snapshot()
        self.assertGreater(before["flow_lpm"], after["flow_lpm"])
        self.assertGreater(after["flow_lpm"], settled["flow_lpm"])
        self.assertGreater(settled["delta_kpa"], before["delta_kpa"])
        self.assertAlmostEqual(settled["outlet_kpa"] - settled["inlet_kpa"], settled["delta_kpa"])

    def test_flow_coasts_after_drive_is_turned_off(self):
        loop = PumpLoop()
        loop.advance(3500, .8, 8)
        flow = loop.flow
        loop.advance(0, .8, .05)
        self.assertTrue(0 < loop.flow < flow)
        loop.advance(0, .8, 180)
        self.assertLess(loop.snapshot()["flow_lpm"], .03)
        self.assertGreaterEqual(loop.flow, 0)

    def test_integration_is_stable_when_frame_is_divided(self):
        coarse, fine = PumpLoop(), PumpLoop()
        for _ in range(50):
            coarse.advance(3500, .4, .05)
        for _ in range(250):
            fine.advance(3500, .4, .01)
        self.assertAlmostEqual(coarse.snapshot()["flow_lpm"], fine.snapshot()["flow_lpm"], places=5)

    def test_damage_reduces_flow_and_pressure_at_fixed_settings(self):
        loop = PumpLoop(opening=.8)
        loop.advance(3500, .8, 15)
        healthy = loop.snapshot()
        loop.advance(3500, .8, .05, damaged=True)
        self.assertTrue(0 < loop.snapshot()["head_loss_pct"] < 35)
        loop.advance(3500, .8, 12, damaged=True)
        damaged = loop.snapshot()
        self.assertAlmostEqual(damaged["rpm"], healthy["rpm"], delta=0.0001)
        self.assertLess(damaged["flow_lpm"], healthy["flow_lpm"])
        self.assertLess(damaged["delta_kpa"], healthy["delta_kpa"])
        self.assertAlmostEqual(damaged["head_loss_pct"], 35, places=4)
        loop.advance(3500, .8, 15)
        self.assertAlmostEqual(loop.snapshot()["flow_lpm"], healthy["flow_lpm"], places=5)

    def test_demo_cycle_restarts_after_restoring_pump(self):
        start, cycle, offset = demo_phase(0)
        self.assertEqual((start.title, cycle, offset), ("Пуск", 1, 0))
        self.assertEqual(demo_phase(8)[0].valve, 35)
        self.assertTrue(demo_phase(18)[0].damaged)
        self.assertEqual(demo_phase(25)[0].speed, 0)
        self.assertFalse(demo_phase(30)[0].damaged)
        self.assertEqual(demo_phase(CYCLE_SECONDS), (start, 2, 0))

    def test_model_asset_has_both_cad_parts(self):
        data = (Path(__file__).parent / "static" / "pump.glb").read_bytes()
        magic, version, file_size, json_size, chunk_type = struct.unpack_from("<4sIIII", data)
        self.assertEqual((magic, version, file_size, chunk_type), (b"glTF", 2, len(data), 0x4E4F534A))
        gltf = json.loads(data[20:20 + json_size])
        self.assertEqual({node["name"] for node in gltf["nodes"]}, {"housing", "rotor"})
        for mesh in gltf["meshes"]:
            self.assertTrue(mesh["primitives"])


if __name__ == "__main__":
    unittest.main()
