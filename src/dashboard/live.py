"""Serve live telemetry received from MQTT over Server-Sent Events."""
import asyncio
import json
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, Response, StreamingResponse

from src.dashboard.data import build_dataset
from src.transport.mqtt import MQTTStream
from src.simulation.simulator import EPOCH_MS, catalog as simulator_catalog


def create_app(dataset_path=None, simulate=False, seed=42):
    if simulate:
        catalog = simulator_catalog(seed)
        origin = EPOCH_MS
        machines = {
            str(machine["id"]): {"id": machine["id"], "name": machine["name"], "kind": machine["kind"],
                                 "fields": {field["id"]: field for field in machine["fields"]}}
            for machine in catalog
        }
    else:
        dataset = build_dataset(Path(dataset_path), 1, 1, set(), set(), None, True)
        origin = dataset["origin"]
        machines = {str(machine["id"]): machine for machine in dataset["machines"]}
    stream_bridge = MQTTStream(machines=machines, port=int(os.getenv("TDDPS_MQTT_PORT", "1883")))

    @asynccontextmanager
    async def lifespan(_app):
        stream_bridge.start()
        try:
            yield
        finally:
            stream_bridge.stop()

    app = FastAPI(title="Telemetry live replay", lifespan=lifespan)

    cad = Path(__file__).resolve().parents[2] / "pump-coursework" / "static"
    if cad.is_dir():
        app.mount("/pump-cad", StaticFiles(directory=cad), name="pump-cad")

    @app.get("/pump-view.js")
    def pump_view():
        return Response((Path(__file__).parent / "static" / "pump-view.js").read_text(encoding="utf-8"),
                        media_type="application/javascript")

    @app.get("/", response_class=HTMLResponse)
    def index():
        page = (Path(__file__).parent / "templates" / "live.html").read_text(encoding="utf-8")
        return page.replace("__ORIGIN__", str(origin))

    @app.get("/live.js")
    def script():
        return Response((Path(__file__).parent / "static" / "live.js").read_text(encoding="utf-8"),
                        media_type="application/javascript")

    @app.get("/equipment.js")
    def equipment_view():
        return Response((Path(__file__).parent / "static" / "equipment.js").read_text(encoding="utf-8"),
                        media_type="application/javascript")

    @app.get("/live.css")
    def style():
        return Response((Path(__file__).parent / "static" / "live.css").read_text(encoding="utf-8"),
                        media_type="text/css")

    @app.get("/api/catalog")
    def catalog():
        return [{"id": machine["id"], "name": machine["name"], "kind": machine["kind"],
                 "fields": [{"id": field["id"], "name": field["name"],
                             "unit": field["unit"]}
                            for field in machine["fields"].values()]}
                for machine in machines.values()]

    @app.get("/api/overview")
    async def overview():
        async def snapshots():
            while True:
                yield "data: " + json.dumps(stream_bridge.overview()) + "\n\n"
                await asyncio.sleep(.25)

        return StreamingResponse(snapshots(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    @app.get("/api/stream")
    async def stream(machine_id: int, field: str | None = None):
        machine = machines.get(str(machine_id))
        if machine is None or (field is not None and field not in machine["fields"]):
            raise HTTPException(status_code=404, detail="Unknown machine or field")

        async def events():
            async for point in stream_bridge.points(machine_id, field):
                yield "data: " + json.dumps(point, separators=(",", ":")) + "\n\n"

        return StreamingResponse(events(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache",
                                          "X-Accel-Buffering": "no"})

    return app
