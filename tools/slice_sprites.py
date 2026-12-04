"""Slice a 2x3 green-screen pixel-art sprite sheet into clean transparent PNGs."""

from __future__ import annotations

import json
import sys
from collections import deque
from pathlib import Path
from PIL import Image

STATE_GRID = [
    ("idle", 0, 0),
    ("thinking", 0, 1),
    ("tool_running", 0, 2),
    ("done", 1, 0),
    ("alert", 1, 1),
    ("sleeping", 1, 2),
]

TARGET_CANVAS = 256
PADDING_PX = 10


def is_green_bg(r: int, g: int, b: int, strict: bool = True) -> bool:
    """Detect chroma-key #00FF00 green pixels (safe because sprite has zero green)."""
    max_rb = max(r, b)
    if strict:
        return g >= 120 and (g - max_rb) >= 42
    return g >= 85 and (g - max_rb) >= 22


def remove_green_background(cell: Image.Image) -> Image.Image:
    """Remove green background (exterior + interior loops) and despill JPEG fringes."""
    rgba = cell.convert("RGBA")
    w, h = rgba.size
    px = rgba.load()

    # Pass 1: Remove all clearly chroma-green pixels everywhere (catches closed loops
    # between arms, hair waves, legs, and tail because the character contains 0% green).
    bg_mask = [[False] * w for _ in range(h)]
    q: deque[tuple[int, int]] = deque()
    for y in range(h):
        for x in range(w):
            r, g, b, _ = px[x, y]
            if is_green_bg(r, g, b, strict=True):
                bg_mask[y][x] = True
                q.append((x, y))

    # Pass 2: Flood-expand into adjacent softer green-tinted JPEG transition pixels
    while q:
        cx, cy = q.popleft()
        for nx, ny in ((cx - 1, cy), (cx + 1, cy), (cx, cy - 1), (cx, cy + 1)):
            if 0 <= nx < w and 0 <= ny < h and not bg_mask[ny][nx]:
                r, g, b, _ = px[nx, ny]
                if is_green_bg(r, g, b, strict=False):
                    bg_mask[ny][nx] = True
                    q.append((nx, ny))

    for y in range(h):
        for x in range(w):
            if bg_mask[y][x]:
                px[x, y] = (0, 0, 0, 0)

    # Pass 3: Strip tiny isolated 1-2px green-ish orphan speckles & despill border pixels
    for _ in range(2):
        to_clear = []
        for y in range(h):
            for x in range(w):
                r, g, b, a = px[x, y]
                if a == 0:
                    continue
                transparent_neighbors = 0
                for dy in (-1, 0, 1):
                    for dx in (-1, 0, 1):
                        if dx == 0 and dy == 0:
                            continue
                        nx, ny = x + dx, y + dy
                        if nx < 0 or nx >= w or ny < 0 or ny >= h or px[nx, ny][3] == 0:
                            transparent_neighbors += 1
                if transparent_neighbors >= 6 and g > max(r, b):
                    to_clear.append((x, y))
                elif transparent_neighbors >= 1:
                    # Despill green channel bleed from JPEG compression on dark outlines
                    max_rb = max(r, b)
                    if g > max_rb:
                        excess = g - max_rb
                        new_g = max_rb
                        # Slight alpha soften only if the pixel was mostly green mist
                        if excess > 18 and max_rb < 100:
                            to_clear.append((x, y))
                        else:
                            px[x, y] = (r, new_g, b, a)
        for x, y in to_clear:
            px[x, y] = (0, 0, 0, 0)

    return rgba


def normalize_sprite(sprite: Image.Image, target_size: int = TARGET_CANVAS) -> Image.Image:
    """Tight-crop, scale cleanly, and anchor sprite near bottom-center."""
    bbox = sprite.getbbox()
    if not bbox:
        return Image.new("RGBA", (target_size, target_size), (0, 0, 0, 0))
    cropped = sprite.crop(bbox)
    cw, ch = cropped.size
    max_dim = target_size - PADDING_PX * 2
    scale = min(max_dim / cw, max_dim / ch)
    nw = max(1, int(round(cw * scale)))
    nh = max(1, int(round(ch * scale)))
    # Use NEAREST to preserve crisp pixel blocks
    resized = cropped.resize((nw, nh), Image.Resampling.NEAREST)

    canvas = Image.new("RGBA", (target_size, target_size), (0, 0, 0, 0))
    offset_x = (target_size - nw) // 2
    offset_y = target_size - PADDING_PX - nh
    canvas.paste(resized, (offset_x, offset_y), resized)
    return canvas


def build_qa_preview(sprites: dict[str, Image.Image], out_path: Path) -> None:
    """Render a dark+light split QA contact sheet so green halos are immediately obvious."""
    cols, rows = 3, 2
    size = TARGET_CANVAS
    sheet = Image.new("RGBA", (cols * size, rows * size), (0, 0, 0, 255))
    px = sheet.load()
    for y in range(rows * size):
        for x in range(cols * size):
            # Left half dark midnight, right half light gray per cell
            cell_x = x % size
            if cell_x < size // 2:
                px[x, y] = (24, 22, 42, 255)
            else:
                px[x, y] = (232, 234, 244, 255)

    for state, row, col in STATE_GRID:
        sp = sprites[state]
        sheet.alpha_composite(sp, (col * size, row * size))

    sheet.save(out_path)


def slice_sheet(src_path: Path, out_dir: Path, preview_path: Path | None = None) -> None:
    """Slice 2x3 raw sprite sheet into out_dir/<state>.png + skin.json."""
    out_dir.mkdir(parents=True, exist_ok=True)
    img = Image.open(src_path).convert("RGB")
    w, h = img.size
    cell_w = w / 3.0
    cell_h = h / 2.0

    sprites: dict[str, Image.Image] = {}
    for state, row, col in STATE_GRID:
        left = int(round(col * cell_w))
        top = int(round(row * cell_h))
        right = int(round((col + 1) * cell_w))
        bottom = int(round((row + 1) * cell_h))
        cell = img.crop((left, top, right, bottom))
        cleaned = remove_green_background(cell)
        normalized = normalize_sprite(cleaned, TARGET_CANVAS)
        normalized.save(out_dir / f"{state}.png")
        sprites[state] = normalized

    skin_meta = {
        "name": "Gemini Catgirl",
        "id": out_dir.name,
        "author": "Agy-Pet",
        "canvasSize": TARGET_CANVAS,
        "states": {state: f"{state}.png" for state, _, _ in STATE_GRID},
    }
    (out_dir / "skin.json").write_text(
        json.dumps(skin_meta, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    if preview_path is not None:
        build_qa_preview(sprites, preview_path)


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python slice_sprites.py <raw_sheet.jpg> <out_skin_dir> [preview.png]")
        raise SystemExit(1)
    src = Path(sys.argv[1])
    dst = Path(sys.argv[2])
    prv = Path(sys.argv[3]) if len(sys.argv) >= 4 else None
    slice_sheet(src, dst, prv)
    print(f"Sliced 6 sprites into {dst}")
