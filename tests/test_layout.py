"""Check module entry points and web resources in a fresh workspace."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from src.dashboard.live import create_app


class LayoutTests(unittest.TestCase):
    def test_csv_and_reports(self):
        def run(module, *args):
            subprocess.run([sys.executable, "-m", module, *args], check=True,
                           stdout=subprocess.PIPE)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            run("src.simulation.generate", "--output", root/"demo", "--steps", "20")
            run("src.detection.detect", root/"demo", "--output", root/"pred.csv", "--evaluate")
            run("scripts.visualize", root/"demo", "--output", root/"report",
                "--predictions", root/"pred.csv")
            html = (root/"report/index.html").read_text(encoding="utf-8")
            self.assertIn("speed_rpm", html)
            self.assertNotIn("/* SCRIPT */", html)
            run("src.simulation.telemetry_modes", "generate", "--output", root/"modes",
                "--steps", "20", "--batch-size", "10")
            run("scripts.visualize", root/"modes", "--output", root/"batch", "--batch-size", "1")
            self.assertEqual(len(list((root/"batch").rglob("*.html"))), 3)
            self.assertIsNotNone(create_app(root/"demo"))

    def test_live_resources(self):
        routes = create_app(simulate=True).routes
        endpoints = {r.path: r.endpoint for r in routes if hasattr(r, "endpoint")}
        cad = next(r for r in routes if r.path == "/pump-cad")
        for asset in ("pump.glb", "viewer.js", "vendor/build/three.module.min.js"):
            self.assertTrue((Path(cad.app.directory) / asset).is_file())
        self.assertIn('id="pump-views"', endpoints["/"]())
        self.assertIn("live.js", endpoints["/"]())
        for path in ("/live.js", "/equipment.js", "/pump-view.js", "/live.css"):
            self.assertTrue(endpoints[path]().body, path)
