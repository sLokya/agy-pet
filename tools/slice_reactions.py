"""Slice 2x3 bespoke interaction reaction sprite sheet into transparent aligned PNGs."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from PIL import Image

from slice_sprites import normalize_sprite, remove_green_background

REACTION_GRID = [
    ("head_0", 0, 0),
    ("head_1", 0, 1),
    ("belly_0", 0, 2),
    ("belly_1", 1, 0),
    ("tail_0", 1, 1),
    ("tail_1", 1, 2),
]

TARGET_CANVAS = 256


def _clean_duplicate_bottom_tail(sprite: Image.Image) -> Image.Image:
    """Cleanly remove the stray duplicate lower-left tail loop on tail_1 without touching shoes."""
    px = sprite.load()
    w, h = sprite.size
    # The stray lower-left tail loop extends cleanly to the left of her white socks (x < 145)
    # below her dark navy sleeve/skirt hem (y >= 200), plus a tiny loop under left sock (x < 164, y >= 224).
    for y in range(202, h):
        for x in range(0, 145):
            px[x, y] = (0, 0, 0, 0)
    for y in range(224, h):
        for x in range(145, 165):
            r, g, b, a = px[x, y]
            # Keep white socks & dark-navy shoes (high brightness white or right of x=156)
            if x < 156:
                px[x, y] = (0, 0, 0, 0)
            elif r > 175 and b > 175 and g < 175:
                px[x, y] = (0, 0, 0, 0)
    # Re-normalize bottom alignment cleanly after trimming stray lower tail!
    return normalize_sprite(sprite, TARGET_CANVAS)


def slice_reactions(src_path: Path, skin_dir: Path, qa_preview_path: Path | None = None) -> None:
    skin_dir.mkdir(parents=True, exist_ok=True)
    img = Image.open(src_path).convert("RGB")
    w, h = img.size
    cell_w = w / 3.0
    cell_h = h / 2.0

    sprites: dict[str, Image.Image] = {}
    reaction_files: dict[str, str] = {}

    for key, row, col in REACTION_GRID:
        left = int(round(col * cell_w))
        top = int(round(row * cell_h))
        right = int(round((col + 1) * cell_w))
        bottom = int(round((row + 1) * cell_h))
        cell = img.crop((left, top, right, bottom))
        cleaned = remove_green_background(cell)
        normalized = normalize_sprite(cleaned, TARGET_CANVAS)
        if key == "tail_1":
            normalized = _clean_duplicate_bottom_tail(normalized)
        fname = f"react_{key}.png"
        normalized.save(skin_dir / fname)
        sprites[key] = normalized
        reaction_files[key] = fname

    meta_path = skin_dir / "skin.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    meta["reactions"] = reaction_files
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    if qa_preview_path is not None:
        size = TARGET_CANVAS
        sheet = Image.new("RGBA", (size * 3, size * 2), (0, 0, 0, 255))
        px = sheet.load()
        for y in range(size * 2):
            for x in range(size * 3):
                px[x, y] = (24, 22, 42, 255) if (x % size) < (size // 2) else (232, 234, 244, 255)
        for key, row, col in REACTION_GRID:
            sheet.alpha_composite(sprites[key], (col * size, row * size))
        sheet.save(qa_preview_path)


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python slice_reactions.py <raw_reactions.jpg> <skin_dir> [qa_preview.png]")
        raise SystemExit(1)
    src = Path(sys.argv[1])
    dst = Path(sys.argv[2])
    prv = Path(sys.argv[3]) if len(sys.argv) >= 4 else None
    slice_reactions(src, dst, prv)
    print(f"Sliced 6 bespoke reactions into {dst}")
