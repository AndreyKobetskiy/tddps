"""Serve the interactive pump model without the telemetry services."""
import asyncio
from contextlib import suppress
from json import JSONDecodeError
from pathlib import Path
from time import monotonic

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ValidationError

from src.models.pump import NOMINAL_RPM, Pump


DIRECTORY = Path(__file__).parent
STEP_SECONDS = 0.1
app = FastAPI(title="Модель центробежного насоса")
app.mount("/static", StaticFiles(directory=DIRECTORY / "static"), name="static")


class Controls(BaseModel):
    running: bool = False
    rpm: int = Field(default=2000, ge=0, le=NOMINAL_RPM)
    resistance: float = Field(default=1, ge=0.5, le=4)


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(DIRECTORY / "templates" / "pump.html")


@app.websocket("/stream")
async def stream(socket: WebSocket):
    await socket.accept()
    controls = Controls()
    pump = Pump()

    async def receive_controls():
        nonlocal controls
        while True:
            controls = Controls(**await socket.receive_json())

    receiver = asyncio.create_task(receive_controls())
    previous = monotonic()
    try:
        while True:
            now = monotonic()
            target = controls.rpm if controls.running else 0
            await socket.send_json(pump.advance(target, controls.resistance, now - previous))
            previous = now
            done, _ = await asyncio.wait({receiver}, timeout=STEP_SECONDS)
            if done:
                await receiver
                break
    except WebSocketDisconnect:
        pass
    except (ValidationError, JSONDecodeError, TypeError):
        await socket.close(code=1008)
    finally:
        receiver.cancel()
        with suppress(asyncio.CancelledError, WebSocketDisconnect, ValidationError, JSONDecodeError, TypeError):
            await receiver
