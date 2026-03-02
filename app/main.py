from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.layout import layout_payload
from app.state import OfficeState


ROOT = Path(__file__).resolve().parent.parent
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
