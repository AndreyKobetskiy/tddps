"""Embed the dashboard and its data in one portable HTML file."""
import json
from pathlib import Path


ASSETS = Path(__file__).parent / "static"


def write_report(output, dataset, filename="index.html"):
    template = (ASSETS.parent / "templates" / "index.html").read_text(encoding="utf-8")
    style = (ASSETS / "dashboard.css").read_text(encoding="utf-8")
    script = "\n".join((ASSETS / name).read_text(encoding="utf-8")
                        for name in ("ui.js", "charts.js", "dashboard.js"))
    data = json.dumps(dataset, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    data = data.replace("<", r"\u003c")
    html = template.replace("/* STYLES */", style).replace("/* SCRIPT */", script)
    html = html.replace("/* DATA */", data)
    output.mkdir(parents=True, exist_ok=True)
    path = output / filename
    path.write_text(html, encoding="utf-8")
    return path

