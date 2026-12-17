"""Serve live telemetry received from MQTT over Server-Sent Events."""
import json
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, Response, StreamingResponse

from telemetry_dashboard.data import build_dataset
from telemetry_dashboard.mqtt import MQTTStream
from telemetry_dashboard.simulator import EPOCH_MS, catalog as simulator_catalog


def create_app(dataset_path=None, simulate=False, seed=42):
    if simulate:
        catalog = simulator_catalog(seed)
        origin = EPOCH_MS
        machines = {
            str(machine["id"]): {"id": machine["id"], "name": machine["name"],
                                 "fields": {field["id"]: field for field in machine["fields"]}}
            for machine in catalog
        }
    else:
        dataset = build_dataset(Path(dataset_path), 1, 1, set(), set(), None, True)
        origin = dataset["origin"]
        machines = {str(machine["id"]): machine for machine in dataset["machines"]}
    stream_bridge = MQTTStream()

    @asynccontextmanager
    async def lifespan(_app):
        stream_bridge.start()
        try:
            yield
        finally:
            stream_bridge.stop()

    app = FastAPI(title="Telemetry live replay", lifespan=lifespan)

    @app.get("/", response_class=HTMLResponse)
    def index():
        page = Path(__file__).with_name("live.html").read_text(encoding="utf-8")
        return page.replace("__ORIGIN__", str(origin))

    @app.get("/live.js")
    def script():
        return Response(Path(__file__).with_name("live.js").read_text(encoding="utf-8"),
                        media_type="application/javascript")

    @app.get("/live.css")
    def style():
        return Response(Path(__file__).with_name("live.css").read_text(encoding="utf-8"),
                        media_type="text/css")

    @app.get("/api/catalog")
    def catalog():
        return [{"id": machine["id"], "name": machine["name"],
                 "fields": [{"id": field["id"], "name": field["name"],
                             "unit": field["unit"]}
                            for field in machine["fields"].values()]}
                for machine in machines.values()]

    @app.get("/api/stream")
    async def stream(machine_id: int, field: str):
        machine = machines.get(str(machine_id))
        if machine is None or field not in machine["fields"]:
            raise HTTPException(status_code=404, detail="Unknown machine or field")

        async def events():
            async for point in stream_bridge.points(machine_id, field):
                yield "data: " + json.dumps(point, separators=(",", ":")) + "\n\n"

        return StreamingResponse(events(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache",
                                          "X-Accel-Buffering": "no"})

    return app
