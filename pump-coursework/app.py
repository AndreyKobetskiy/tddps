"""Local interactive simulator with one independent state per browser tab."""
import argparse
import asyncio
from contextlib import suppress
from json import JSONDecodeError
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ValidationError

from model import RPM_REFERENCE, PumpLoop, reference_results
from scenario import demo_phase


BASE = Path(__file__).resolve().parent
FRAME_SECONDS = 0.05
app = FastAPI(title="Модель центробежного насоса")
app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")


class Controls(BaseModel):
    enabled: bool = False
    speed: int = Field(default=RPM_REFERENCE, ge=0, le=RPM_REFERENCE)
    valve: int = Field(default=80, ge=20, le=100)
    demo: bool = False
    damaged: bool = False


@app.get("/", include_in_schema=False)
def page():
    return FileResponse(BASE / "static" / "index.html")


@app.get("/api/reference")
def reference():
    return reference_results()


@app.websocket("/stream")
async def stream(socket: WebSocket):
    await socket.accept()
    controls = Controls()
    pump = PumpLoop(opening=controls.valve / 100)
    demo_started = None

    async def read_controls():
        nonlocal controls
        while True:
            controls = Controls(**await socket.receive_json())

    receiver = asyncio.create_task(read_controls())
    try:
        await socket.send_json(pump.snapshot())
        while True:
            done, _ = await asyncio.wait({receiver}, timeout=FRAME_SECONDS)
            if done:
                await receiver
                break
            mode = None
            if controls.demo:
                if demo_started is None:
                    demo_started = pump.time
                phase, cycle, offset = demo_phase(pump.time - demo_started)
                speed, valve, damaged = phase.speed, phase.valve, phase.damaged
                mode = {"title": phase.title, "cycle": cycle, "elapsed_s": offset,
                        "duration_s": phase.duration, "speed": speed, "valve": valve}
            else:
                demo_started = None
                speed = controls.speed if controls.enabled else 0
                valve, damaged = controls.valve, controls.damaged
            pump.advance(speed, valve / 100, FRAME_SECONDS, damaged=damaged)
            await socket.send_json({**pump.snapshot(), "demo": mode, "damaged": damaged})
    except WebSocketDisconnect:
        pass
    except (ValidationError, JSONDecodeError, TypeError):
        await socket.close(code=1008)
    finally:
        receiver.cancel()
        with suppress(asyncio.CancelledError, WebSocketDisconnect, ValidationError, JSONDecodeError, TypeError):
            await receiver


if __name__ == "__main__":
    import uvicorn

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8020)
    args = parser.parse_args()
    uvicorn.run(app, host="127.0.0.1", port=args.port)
