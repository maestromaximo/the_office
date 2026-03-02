from __future__ import annotations

from dataclasses import dataclass, field
from math import atan2, cos, hypot, sin
import threading
import time
from typing import Any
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


class OfficeState:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._characters: dict[str, CharacterState] = {}

    def _now(self) -> float:
        return time.monotonic()

    def _advance_all(self) -> None:
        now = self._now()
        for character in self._characters.values():
            character.advance(now)

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            self._advance_all()
            return {
                "layout": layout_payload(),
                "characters": [character.to_dict() for character in self._characters.values()],
            }

    def spawn(self, name: str | None = None, character_id: str | None = None, desk_id: str | None = None) -> dict[str, Any]:
        with self._lock:
            self._advance_all()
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
            return character.to_dict()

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
        return self._set_target(
            character,
            desk.approach_x,
            desk.approach_y,
            mode="assigned",
            seated=False,
            sprite_scale=0.33,
            clamp_walkable=False,
            waypoints=[(496, 180 if desk.chair_type == "half" else 332)],
        )

    def assign_desk(self, character_id: str, desk_id: str) -> dict[str, Any]:
        with self._lock:
            self._advance_all()
            return self._assign_desk(self.get_character(character_id), desk_id)

    def sit(self, character_id: str, desk_id: str | None = None) -> dict[str, Any]:
        with self._lock:
            self._advance_all()
            character = self.get_character(character_id)
            resolved_desk_id = desk_id or character.assigned_desk_id
            if not resolved_desk_id:
                raise ValueError("Desk id is required before sitting.")
            try:
                desk = DESKS_BY_ID[resolved_desk_id]
            except KeyError as exc:
                raise KeyError(f"Unknown desk '{resolved_desk_id}'.") from exc
            character.assigned_desk_id = resolved_desk_id
            character.facing = "front" if desk.chair_type == "half" else "back"
            return self._set_target(
                character,
                desk.sit_x,
                desk.sit_y,
                mode="sitting",
                seated=True,
                seated_crop_ratio=desk.seated_crop_ratio,
                sprite_scale=desk.seated_scale,
                bubble=None,
                clamp_walkable=False,
            )

    def go_whiteboard(self, character_id: str) -> dict[str, Any]:
        with self._lock:
            self._advance_all()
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

    def reset(self) -> dict[str, Any]:
        with self._lock:
            self._characters.clear()
        return self.snapshot()
