from __future__ import annotations

import json
import logging
import os
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.layout import layout_payload
from app.otlp import describe_signal_entries, parse_thread_events, decode_otlp_json
from app.state import OfficeState


ROOT = Path(__file__).resolve().parent.parent
logger = logging.getLogger("the_office.otlp")
state = OfficeState()
app = FastAPI(title="The Office Simulator")

app.mount("/assets", StaticFiles(directory=ROOT / "assets"), name="assets")
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")


class SpawnRequest(BaseModel):
    character_id: str | None = Field(default=None, description="Stable id for the spawned character.")
    name: str | None = Field(default=None, description="Display name.")
    desk_id: str | None = Field(default=None, description="Optional desk assignment.")


class DeskRequest(BaseModel):
    desk_id: str


class OptionalDeskRequest(BaseModel):
    desk_id: str | None = None


def _ensure_json_otlp(request: Request) -> None:
    content_type = request.headers.get("content-type", "").lower()
    if "application/json" in content_type:
        return
    raise HTTPException(
        status_code=415,
        detail="This receiver currently supports OTLP/HTTP JSON only. Configure Codex with protocol = 'json'.",
    )


def _log_otlp(
    signal: str,
    payload: dict,
    events: list[dict[str, str | None]],
    entries: list[dict],
) -> None:
    logger.info("Received OTLP %s payload", signal)
    logger.info("OTLP %s raw payload:\n%s", signal, json.dumps(payload, indent=2, sort_keys=True))
    logger.info("OTLP %s extracted entries:\n%s", signal, json.dumps(entries, indent=2, sort_keys=True))
    logger.info("OTLP %s parsed thread events: %s", signal, json.dumps(events, indent=2, sort_keys=True))


def _use_signal_for_state(signal: str) -> bool:
    if signal == "logs":
        return True
    if signal == "traces":
        return os.getenv("OFFICE_OTEL_USE_TRACES_FOR_STATE", "").strip().lower() in {"1", "true", "yes"}
    return False


@app.get("/")
def index() -> FileResponse:
    return FileResponse(ROOT / "static" / "index.html")


@app.get("/api/layout")
def get_layout() -> dict:
    return layout_payload()


@app.get("/api/state")
def get_state() -> dict:
    return state.snapshot()


@app.post("/api/reset")
def reset_state() -> dict:
    return state.reset()


@app.post("/api/characters/spawn")
def spawn_character(payload: SpawnRequest) -> dict:
    try:
        return state.spawn(
            name=payload.name,
            character_id=payload.character_id,
            desk_id=payload.desk_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/characters/{character_id}/assign-desk")
def assign_desk(character_id: str, payload: DeskRequest) -> dict:
    try:
        return state.assign_desk(character_id, payload.desk_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/characters/{character_id}/sit")
def sit_character(character_id: str, payload: OptionalDeskRequest) -> dict:
    try:
        return state.sit(character_id, payload.desk_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/characters/{character_id}/go-whiteboard")
def go_whiteboard(character_id: str) -> dict:
    try:
        return state.go_whiteboard(character_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/characters/{character_id}/move-random")
def move_random(character_id: str) -> dict:
    try:
        return state.move_random(character_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/characters/{character_id}/loiter")
def loiter(character_id: str) -> dict:
    try:
        return state.loiter(character_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/otel/v1/logs")
async def ingest_otel_logs(request: Request) -> Response:
    _ensure_json_otlp(request)
    payload = decode_otlp_json(
        await request.body(),
        request.headers.get("content-encoding"),
    )
    entries = describe_signal_entries("logs", payload)
    events = [
        {
            "thread_id": event.thread_id,
            "status": event.status,
            "display_name": event.display_name,
        }
        for event in parse_thread_events("logs", payload)
    ]
    # debug_recorder.record(signal="logs", payload=payload, parsed_events=events, entries=entries)
    _log_otlp("logs", payload, events, entries)
    if _use_signal_for_state("logs"):
        state.ingest_thread_events(events)
    return Response(content="{}", media_type="application/json")


@app.post("/api/otel/v1/traces")
async def ingest_otel_traces(request: Request) -> Response:
    _ensure_json_otlp(request)
    payload = decode_otlp_json(
        await request.body(),
        request.headers.get("content-encoding"),
    )
    entries = describe_signal_entries("traces", payload)
    events = [
        {
            "thread_id": event.thread_id,
            "status": event.status,
            "display_name": event.display_name,
        }
        for event in parse_thread_events("traces", payload)
    ]
    # debug_recorder.record(signal="traces", payload=payload, parsed_events=events, entries=entries)
    _log_otlp("traces", payload, events, entries)
    if _use_signal_for_state("traces"):
        state.ingest_thread_events(events)
    return Response(content="{}", media_type="application/json")
