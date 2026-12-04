"""Slice 2x3 autonomous idle behavior sprite sheet into transparent aligned PNGs."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from PIL import Image

from slice_sprites import normalize_sprite, remove_green_background

IDLE_ACTION_GRID = [
    ("walk_0", 0, 0),
    ("walk_1", 0, 1),
    ("look_around", 0, 2),
    ("stretch", 1, 0),
    ("play_star", 1, 1),
    ("sit_chill", 1, 2),
]

TARGET_CANVAS = 256


def slice_idle_actions(src_path: Path, skin_dir: Path, qa_preview_path: Path | None = None) -> None:
    skin_dir.mkdir(parents=True, exist_ok=True)
    img = Image.open(src_path).convert("RGB")
    w, h = img.size
    cell_w = w / 3.0
    cell_h = h / 2.0

    sprites: dict[str, Image.Image] = {}
    action_files: dict[str, str] = {}

    for key, row, col in IDLE_ACTION_GRID:
        left = int(round(col * cell_w))
        top = int(round(row * cell_h))
        right = int(round((col + 1) * cell_w))
        bottom = int(round((row + 1) * cell_h))
        cell = img.crop((left, top, right, bottom))
        cleaned = remove_green_background(cell)
        normalized = normalize_sprite(cleaned, TARGET_CANVAS)
        fname = f"idle_act_{key}.png"
        normalized.save(skin_dir / fname)
        sprites[key] = normalized
        action_files[key] = fname

    meta_path = skin_dir / "skin.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    meta["idleActions"] = action_files
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    if qa_preview_path is not None:
        size = TARGET_CANVAS
        sheet = Image.new("RGBA", (size * 3, size * 2), (0, 0, 0, 255))
        px = sheet.load()
        for y in range(size * 2):
            for x in range(size * 3):
                px[x, y] = (24, 22, 42, 255) if (x % size) < (size // 2) else (232, 234, 244, 255)
        for key, row, col in IDLE_ACTION_GRID:
            sheet.alpha_composite(sprites[key], (col * size, row * size))
        sheet.save(qa_preview_path)


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python slice_idle_actions.py <raw_idle.jpg> <skin_dir> [qa_preview.png]")
        raise SystemExit(1)
    src = Path(sys.argv[1])
    dst = Path(sys.argv[2])
    prv = Path(sys.argv[3]) if len(sys.argv) >= 4 else None
    slice_idle_actions(src, dst, prv)
    print(f"Sliced 6 idle behavior sprites into {dst}")
