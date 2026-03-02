from __future__ import annotations

from dataclasses import dataclass, field
from math import atan2, cos, hypot, sin
import threading
import time
from typing import Any, Iterable
import uuid

from app.layout import (
    DESKS_BY_ID,
    SPAWN_POINT,
    WHITEBOARD_STAND_POINT,
    WHITEBOARD_TARGET,
    clamp_to_walk_area,
    layout_payload,
    random_loiter_point,
    random_walk_point,
)


def _facing_from_vector(dx: float, dy: float, fallback: str) -> str:
    if abs(dx) < 0.001 and abs(dy) < 0.001:
        return fallback
    if abs(dx) > abs(dy):
        return "left" if dx > 0 else "right"
    return "front" if dy > 0 else "back"


THREAD_IDLE_TIMEOUT_SECONDS = 120


@dataclass
class CharacterState:
    id: str
    name: str
    x: float
    y: float
    target_x: float
    target_y: float
    facing: str = "front"
    mode: str = "idle"
    assigned_desk_id: str | None = None
    seated: bool = False
    seated_crop_ratio: float = 1.0
    sprite_scale: float = 0.33
    speed: float = 110.0
    bubble: str | None = None
    updated_at: float = 0.0
    waypoints: list[tuple[float, float]] = field(default_factory=list)

    def advance(self, now: float) -> None:
        dt = max(0.0, now - self.updated_at)
        self.updated_at = now
        dx = self.target_x - self.x
        dy = self.target_y - self.y
        distance = hypot(dx, dy)
        if distance <= 0.5:
            self.x = self.target_x
            self.y = self.target_y
            if self.waypoints:
                self.target_x, self.target_y = self.waypoints.pop(0)
            return

        if not self.seated:
            self.facing = _facing_from_vector(dx, dy, self.facing)
        step = min(distance, self.speed * dt)
        if step <= 0:
            return
        theta = atan2(dy, dx)
        self.x += step * cos(theta)
        self.y += step * sin(theta)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "x": round(self.x, 2),
            "y": round(self.y, 2),
            "target_x": round(self.target_x, 2),
            "target_y": round(self.target_y, 2),
            "facing": self.facing,
            "mode": self.mode,
            "assigned_desk_id": self.assigned_desk_id,
            "seated": self.seated,
            "seated_crop_ratio": self.seated_crop_ratio,
            "sprite_scale": self.sprite_scale,
            "bubble": self.bubble,
        }


@dataclass
class ThreadWorkerState:
    thread_id: str
    character_id: str
    desk_id: str
    status: str
    last_active_at: float


class OfficeState:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._characters: dict[str, CharacterState] = {}
        self._thread_workers: dict[str, ThreadWorkerState] = {}
        self._next_desk_index = 0

    def _now(self) -> float:
        return time.monotonic()

    def _desk_route(self, desk_id: str) -> list[tuple[float, float]]:
        desk = DESKS_BY_ID[desk_id]
        hallway_y = 180 if desk.chair_type == "half" else 332
        return [(496, hallway_y), (desk.approach_x, desk.approach_y)]

    def _advance_all(self) -> None:
        now = self._now()
        for character in self._characters.values():
            character.advance(now)

    def _apply_thread_timeouts(self, now: float | None = None) -> None:
        current_time = now if now is not None else self._now()
        for worker in self._thread_workers.values():
            if worker.status == "loitering":
                continue
            if current_time - worker.last_active_at < THREAD_IDLE_TIMEOUT_SECONDS:
                continue

            character = self.get_character(worker.character_id)
            x, y = random_loiter_point()
            self._set_target(
                character,
                x,
                y,
                mode="loitering",
                seated=False,
                sprite_scale=0.33,
                bubble="blank",
            )
            worker.status = "loitering"

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            self._advance_all()
            self._apply_thread_timeouts()
            return {
                "layout": layout_payload(),
                "characters": [character.to_dict() for character in self._characters.values()],
            }

    def _spawn_character(
        self,
        name: str | None = None,
        character_id: str | None = None,
        desk_id: str | None = None,
    ) -> CharacterState:
        resolved_id = character_id or f"worker-{uuid.uuid4().hex[:6]}"
        if resolved_id in self._characters:
            raise ValueError(f"Character '{resolved_id}' already exists.")

        x = float(SPAWN_POINT["x"])
        y = float(SPAWN_POINT["y"])
        character = CharacterState(
            id=resolved_id,
            name=name or resolved_id.replace("-", " ").title(),
            x=x,
            y=y,
            target_x=x,
            target_y=y,
            updated_at=self._now(),
        )
        self._characters[resolved_id] = character
        if desk_id:
            self._assign_desk(character, desk_id)
        return character

    def spawn(self, name: str | None = None, character_id: str | None = None, desk_id: str | None = None) -> dict[str, Any]:
        with self._lock:
            self._advance_all()
            self._apply_thread_timeouts()
            return self._spawn_character(
                name=name,
                character_id=character_id,
                desk_id=desk_id,
            ).to_dict()

    def get_character(self, character_id: str) -> CharacterState:
        try:
            return self._characters[character_id]
        except KeyError as exc:
            raise KeyError(f"Unknown character '{character_id}'.") from exc

    def _set_target(
        self,
        character: CharacterState,
        x: float,
        y: float,
        *,
        mode: str,
        seated: bool,
        seated_crop_ratio: float = 1.0,
        sprite_scale: float = 0.33,
        bubble: str | None = None,
        clamp_walkable: bool = True,
        waypoints: list[tuple[float, float]] | None = None,
    ) -> dict[str, Any]:
        route = list(waypoints or [])
        route.append((x, y))
        if seated or not clamp_walkable:
            normalized_route = route
        else:
            normalized_route = [clamp_to_walk_area(px, py) for px, py in route]

        tx, ty = normalized_route[0]
        character.target_x = tx
        character.target_y = ty
        character.waypoints = normalized_route[1:]
        character.mode = mode
        character.seated = seated
        character.seated_crop_ratio = seated_crop_ratio
        character.sprite_scale = sprite_scale
        character.bubble = bubble
        character.updated_at = self._now()
        if not seated:
            character.facing = _facing_from_vector(tx - character.x, ty - character.y, character.facing)
        return character.to_dict()

    def _assign_desk(self, character: CharacterState, desk_id: str) -> dict[str, Any]:
        try:
            desk = DESKS_BY_ID[desk_id]
        except KeyError as exc:
            raise KeyError(f"Unknown desk '{desk_id}'.") from exc
        character.assigned_desk_id = desk_id
        route = self._desk_route(desk_id)
        return self._set_target(
            character,
            desk.approach_x,
            desk.approach_y,
            mode="assigned",
            seated=False,
            sprite_scale=0.33,
            clamp_walkable=False,
            waypoints=route[:-1],
        )

    def assign_desk(self, character_id: str, desk_id: str) -> dict[str, Any]:
        with self._lock:
            self._advance_all()
            self._apply_thread_timeouts()
            return self._assign_desk(self.get_character(character_id), desk_id)

    def _sit_at_desk(
        self,
        character: CharacterState,
        desk_id: str,
        *,
        bubble: str | None = None,
        mode: str = "sitting",
    ) -> dict[str, Any]:
        try:
            desk = DESKS_BY_ID[desk_id]
        except KeyError as exc:
            raise KeyError(f"Unknown desk '{desk_id}'.") from exc

        character.assigned_desk_id = desk_id
        character.facing = "front" if desk.chair_type == "half" else "back"
        route = self._desk_route(desk_id)
        return self._set_target(
            character,
            desk.sit_x,
            desk.sit_y,
            mode=mode,
            seated=True,
            seated_crop_ratio=desk.seated_crop_ratio,
            sprite_scale=desk.seated_scale,
            bubble=bubble,
            clamp_walkable=False,
            waypoints=route,
        )

    def sit(self, character_id: str, desk_id: str | None = None) -> dict[str, Any]:
        with self._lock:
            self._advance_all()
            self._apply_thread_timeouts()
            character = self.get_character(character_id)
            resolved_desk_id = desk_id or character.assigned_desk_id
            if not resolved_desk_id:
                raise ValueError("Desk id is required before sitting.")
            return self._sit_at_desk(character, resolved_desk_id)

    def go_whiteboard(self, character_id: str) -> dict[str, Any]:
        with self._lock:
            self._advance_all()
            self._apply_thread_timeouts()
            return self._set_target(
                self.get_character(character_id),
                WHITEBOARD_STAND_POINT["x"],
                WHITEBOARD_STAND_POINT["y"],
                mode="whiteboard",
                seated=False,
                sprite_scale=0.33,
                bubble="exclamation",
            )

    def loiter(self, character_id: str) -> dict[str, Any]:
        with self._lock:
            self._advance_all()
            self._apply_thread_timeouts()
            x, y = random_loiter_point()
            return self._set_target(
                self.get_character(character_id),
                x,
                y,
                mode="loitering",
                seated=False,
                sprite_scale=0.33,
                bubble="blank",
            )

    def move_random(self, character_id: str) -> dict[str, Any]:
        with self._lock:
            self._advance_all()
            self._apply_thread_timeouts()
            x, y = random_walk_point()
            return self._set_target(
                self.get_character(character_id),
                x,
                y,
                mode="wandering",
                seated=False,
                sprite_scale=0.33,
                bubble=None,
            )

    def _next_thread_desk_id(self) -> str:
        active_desk_ids = {
            worker.desk_id
            for worker in self._thread_workers.values()
            if worker.status != "loitering"
        }
        ordered_desks = [desk.id for desk in DESKS_BY_ID.values()]
        for offset in range(len(ordered_desks)):
            desk_id = ordered_desks[(self._next_desk_index + offset) % len(ordered_desks)]
            if desk_id not in active_desk_ids:
                self._next_desk_index = (self._next_desk_index + offset + 1) % len(ordered_desks)
                return desk_id

        desk_id = ordered_desks[self._next_desk_index % len(ordered_desks)]
        self._next_desk_index = (self._next_desk_index + 1) % len(ordered_desks)
        return desk_id

    def _default_thread_name(self, thread_id: str) -> str:
        return f"Thread {len(self._thread_workers) + 1:02d}"

    def _ensure_thread_worker(self, thread_id: str, display_name: str | None) -> ThreadWorkerState:
        worker = self._thread_workers.get(thread_id)
        if worker is not None:
            if display_name:
                self.get_character(worker.character_id).name = display_name
            return worker

        desk_id = self._next_thread_desk_id()
        character_id = f"thread-{uuid.uuid5(uuid.NAMESPACE_URL, thread_id).hex[:8]}"
        character = self._spawn_character(
            name=display_name or self._default_thread_name(thread_id),
            character_id=character_id,
            desk_id=desk_id,
        )
        worker = ThreadWorkerState(
            thread_id=thread_id,
            character_id=character.id,
            desk_id=desk_id,
            status="idle",
            last_active_at=self._now(),
        )
        self._thread_workers[thread_id] = worker
        return worker

    def _mark_thread_working(self, worker: ThreadWorkerState, display_name: str | None) -> dict[str, Any]:
        now = self._now()
        worker.last_active_at = now
        worker.status = "working"
        character = self.get_character(worker.character_id)
        if display_name:
            character.name = display_name
        return self._sit_at_desk(character, worker.desk_id, bubble=None, mode="working")

    def _mark_thread_started(self, worker: ThreadWorkerState, display_name: str | None) -> dict[str, Any]:
        now = self._now()
        worker.last_active_at = now
        worker.status = "started"
        character = self.get_character(worker.character_id)
        if display_name:
            character.name = display_name
        return self._sit_at_desk(character, worker.desk_id, bubble=None, mode="started")

    def _mark_thread_completed(self, worker: ThreadWorkerState, display_name: str | None) -> dict[str, Any]:
        now = self._now()
        worker.last_active_at = now
        worker.status = "completed"
        character = self.get_character(worker.character_id)
        if display_name:
            character.name = display_name
        return self._sit_at_desk(character, worker.desk_id, bubble="exclamation", mode="completed")

    def ingest_thread_events(self, events: Iterable[dict[str, str | None]]) -> dict[str, Any]:
        processed: list[dict[str, Any]] = []
        with self._lock:
            self._advance_all()
            self._apply_thread_timeouts()
            for event in events:
                thread_id = event.get("thread_id")
                if not thread_id:
                    continue
                worker = self._ensure_thread_worker(thread_id, event.get("display_name"))
                status = event.get("status")
                if status == "completed":
                    character = self._mark_thread_completed(worker, event.get("display_name"))
                elif status == "started":
                    character = self._mark_thread_started(worker, event.get("display_name"))
                else:
                    character = self._mark_thread_working(worker, event.get("display_name"))
                processed.append(
                    {
                        "thread_id": thread_id,
                        "status": worker.status,
                        "character_id": character["id"],
                        "desk_id": worker.desk_id,
                    }
                )
        return {"accepted": len(processed), "threads": processed}

    def reset(self) -> dict[str, Any]:
        with self._lock:
            self._characters.clear()
            self._thread_workers.clear()
            self._next_desk_index = 0
        return self.snapshot()
