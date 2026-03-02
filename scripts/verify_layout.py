from __future__ import annotations

from pathlib import Path
import sys

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.layout import DESKS, OFFICE_HEIGHT, OFFICE_WIDTH, WALK_AREAS, WHITEBOARD_TARGET


def main() -> None:
    image = Image.open(ROOT / "assets" / "enviroment" / "office_new_no_chairs.png").convert("RGBA")
    draw = ImageDraw.Draw(image, "RGBA")

    issues: list[str] = []

    for area in WALK_AREAS:
        draw.rectangle(
            [area.x, area.y, area.x + area.width, area.y + area.height],
            outline=(50, 120, 80, 200),
            width=2,
        )

    for desk in DESKS:
        if not (0 <= desk.chair_x <= OFFICE_WIDTH and 0 <= desk.chair_y <= OFFICE_HEIGHT):
            issues.append(f"{desk.id}: chair anchor is outside the scene.")
        if not (0 <= desk.sit_x <= OFFICE_WIDTH and 0 <= desk.sit_y <= OFFICE_HEIGHT):
            issues.append(f"{desk.id}: sit anchor is outside the scene.")
        if not (0 <= desk.approach_x <= OFFICE_WIDTH and 0 <= desk.approach_y <= OFFICE_HEIGHT):
            issues.append(f"{desk.id}: approach anchor is outside the scene.")

        draw.rectangle(
            [
                desk.desk_zone.x,
                desk.desk_zone.y,
                desk.desk_zone.x + desk.desk_zone.width,
                desk.desk_zone.y + desk.desk_zone.height,
            ],
            outline=(214, 106, 62, 220),
            width=2,
        )
        draw.ellipse(
            [desk.chair_x - 4, desk.chair_y - 4, desk.chair_x + 4, desk.chair_y + 4],
            fill=(255, 255, 255, 255),
            outline=(214, 106, 62, 255),
        )
        draw.ellipse(
            [desk.sit_x - 4, desk.sit_y - 4, desk.sit_x + 4, desk.sit_y + 4],
            fill=(214, 106, 62, 255),
        )
        draw.ellipse(
            [desk.approach_x - 4, desk.approach_y - 4, desk.approach_x + 4, desk.approach_y + 4],
            fill=(31, 79, 115, 255),
        )
        draw.text((desk.approach_x + 7, desk.approach_y - 8), desk.id, fill=(35, 28, 20, 255))

    draw.ellipse(
        [
            WHITEBOARD_TARGET["x"] - 5,
            WHITEBOARD_TARGET["y"] - 5,
            WHITEBOARD_TARGET["x"] + 5,
            WHITEBOARD_TARGET["y"] + 5,
        ],
        fill=(23, 59, 84, 255),
    )

    output_path = ROOT / "static" / "layout_debug.png"
    image.save(output_path)

    if issues:
        print("layout issues:")
        for issue in issues:
            print(f"- {issue}")
    else:
        print("layout verification passed")

    print(f"debug overlay written to {output_path}")


if __name__ == "__main__":
    main()
