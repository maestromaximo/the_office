from __future__ import annotations

from dataclasses import dataclass, asdict
import random


OFFICE_WIDTH = 1024
OFFICE_HEIGHT = 454


@dataclass(frozen=True)
class Rect:
    x: int
    y: int
    width: int
    height: int

    def clamp(self, x: float, y: float) -> tuple[float, float]:
        return (
            min(max(x, self.x), self.x + self.width),
            min(max(y, self.y), self.y + self.height),
        )


@dataclass(frozen=True)
class Desk:
    id: str
    label: str
    chair_type: str
    chair_x: int
    chair_y: int
    chair_width: int
    chair_height: int
    sit_x: int
    sit_y: int
    approach_x: int
    approach_y: int
    desk_zone: Rect
    seated_crop_ratio: float
    seated_scale: float

    def to_dict(self) -> dict:
        payload = asdict(self)
        payload["desk_zone"] = asdict(self.desk_zone)
        return payload


CHAIR_ASSETS = {
    "half": {
        "path": "/assets/enviroment/chair_half.png",
        "anchor_x": 0.5,
        "anchor_y": 0.5,
    },
    "full": {
        "path": "/assets/enviroment/chair_full.png",
        "anchor_x": 0.5,
        "anchor_y": 0.5,
    },
}


DESKS = [
    Desk(
        id="desk_nw",
        label="Northwest Desk",
        chair_type="half",
        chair_x=163,
        chair_y=131,
        chair_width=56,
        chair_height=56,
        sit_x=163,
        sit_y=142,
        approach_x=163,
        approach_y=181,
        desk_zone=Rect(104, 74, 114, 86),
        seated_crop_ratio=0.76,
        seated_scale=0.29,
    ),
    Desk(
        id="desk_n",
        label="North Desk",
        chair_type="half",
        chair_x=273,
        chair_y=129,
        chair_width=56,
        chair_height=56,
        sit_x=273,
        sit_y=140,
        approach_x=273,
        approach_y=180,
        desk_zone=Rect(217, 73, 112, 85),
        seated_crop_ratio=0.76,
        seated_scale=0.29,
    ),
    Desk(
        id="desk_ne",
        label="Northeast Desk",
        chair_type="half",
        chair_x=386,
        chair_y=129,
        chair_width=56,
        chair_height=56,
        sit_x=386,
        sit_y=140,
        approach_x=386,
        approach_y=181,
        desk_zone=Rect(331, 73, 110, 85),
        seated_crop_ratio=0.76,
        seated_scale=0.29,
    ),
    Desk(
        id="desk_sw",
        label="Southwest Desk",
        chair_type="full",
        chair_x=155,
        chair_y=249,
        chair_width=61,
        chair_height=69,
        sit_x=155,
        sit_y=253,
        approach_x=155,
        approach_y=322,
        desk_zone=Rect(98, 187, 118, 90),
        seated_crop_ratio=0.84,
        seated_scale=0.31,
    ),
    Desk(
        id="desk_s",
        label="South Desk",
        chair_type="full",
        chair_x=280,
        chair_y=255,
        chair_width=61,
        chair_height=69,
        sit_x=280,
        sit_y=260,
        approach_x=280,
        approach_y=326,
        desk_zone=Rect(224, 193, 118, 90),
        seated_crop_ratio=0.84,
        seated_scale=0.31,
    ),
    Desk(
        id="desk_se",
        label="Southeast Desk",
        chair_type="full",
        chair_x=384,
        chair_y=255,
        chair_width=61,
        chair_height=69,
        sit_x=384,
        sit_y=260,
        approach_x=384,
        approach_y=326,
        desk_zone=Rect(330, 194, 116, 90),
        seated_crop_ratio=0.84,
        seated_scale=0.31,
    ),
]


DESKS_BY_ID = {desk.id: desk for desk in DESKS}

WHITEBOARD_TARGET = {"x": 729, "y": 94}
WHITEBOARD_STAND_POINT = {"x": 729, "y": 148}

LOITER_POINTS = [
    {"x": 546, "y": 156},
    {"x": 612, "y": 276},
    {"x": 710, "y": 348},
    {"x": 874, "y": 332},
    {"x": 550, "y": 357},
]

WALK_AREAS = [
    Rect(48, 338, 416, 72),
    Rect(468, 118, 124, 236),
    Rect(595, 148, 383, 226),
    Rect(505, 346, 469, 70),
]

SPAWN_POINT = {"x": 544, "y": 356}


def clamp_to_walk_area(x: float, y: float) -> tuple[float, float]:
    if any(
        area.x <= x <= area.x + area.width and area.y <= y <= area.y + area.height
        for area in WALK_AREAS
    ):
        return x, y

    best_point = None
    best_distance = None
    for area in WALK_AREAS:
        px, py = area.clamp(x, y)
        distance = (px - x) ** 2 + (py - y) ** 2
        if best_distance is None or distance < best_distance:
            best_distance = distance
            best_point = (px, py)

    return best_point or (SPAWN_POINT["x"], SPAWN_POINT["y"])


def random_walk_point() -> tuple[float, float]:
    area = random.choice(WALK_AREAS)
    return (
        random.randint(area.x + 10, area.x + area.width - 10),
        random.randint(area.y + 10, area.y + area.height - 10),
    )


def random_loiter_point() -> tuple[float, float]:
    point = random.choice(LOITER_POINTS)
    return point["x"], point["y"]


def layout_payload() -> dict:
    return {
        "office": {
            "width": OFFICE_WIDTH,
            "height": OFFICE_HEIGHT,
            "background": "/assets/enviroment/office_new_no_chairs.png",
        },
        "chairs": CHAIR_ASSETS,
        "desks": [desk.to_dict() for desk in DESKS],
        "walk_areas": [asdict(area) for area in WALK_AREAS],
        "loiter_points": LOITER_POINTS,
        "whiteboard_target": WHITEBOARD_TARGET,
        "whiteboard_stand_point": WHITEBOARD_STAND_POINT,
        "spawn_point": SPAWN_POINT,
    }
