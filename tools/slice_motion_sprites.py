"""Slice 3x2 walk & transition sprite sheet into transparent aligned PNGs + QA sheet."""

from __future__ import annotations

import sys
from pathlib import Path
from PIL import Image, ImageDraw

from slice_sprites import normalize_sprite, remove_green_background

TARGET_CANVAS = 256

# Map (output_filename, row, col) from the generated 3x2 walk+transition sheet.
# Note: walk_2 (opposite stride contact facing right) comes from existing idle_act_walk_1.png
# so all 4 walk frames face RIGHT consistently without flipping hairclip or eye colors.
MOTION_CELLS = [
    ("idle_act_walk_0.png", 0, 0),
    ("idle_act_walk_1.png", 0, 1),
    ("idle_act_walk_3.png", 1, 0),
    ("trans_stand_up.png", 1, 1),
    ("trans_summon_kb.png", 1, 2),
]


def _clean_small_specks(im: Image.Image, min_component_px: int = 28) -> Image.Image:
    """Remove tiny disconnected chroma-key specks (e.g. eroded glow fragments) while preserving the character."""
    out = im.copy()
    w, h = out.size
    px = out.load()
    visited = [[False] * w for _ in range(h)]
    for y in range(h):
        for x in range(w):
            if visited[y][x] or px[x, y][3] == 0:
                continue
            stack = [(x, y)]
            comp: list[tuple[int, int]] = []
            visited[y][x] = True
            while stack:
                cx, cy = stack.pop()
                comp.append((cx, cy))
                for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                    nx, ny = cx + dx, cy + dy
                    if 0 <= nx < w and 0 <= ny < h and not visited[ny][nx] and px[nx, ny][3] > 0:
                        visited[ny][nx] = True
                        stack.append((nx, ny))
            if len(comp) < min_component_px:
                for cx, cy in comp:
                    px[cx, cy] = (0, 0, 0, 0)
    return out


def slice_motion_sprites(
    walk_trans_src: Path,
    activity_src: Path,
    skin_dir: Path,
    qa_preview_path: Path | None = None,
) -> None:
    skin_dir.mkdir(parents=True, exist_ok=True)

    img = Image.open(walk_trans_src).convert("RGB")
    w, h = img.size
    cw, ch = w / 3.0, h / 2.0

    saved: dict[str, Image.Image] = {}
    for fname, row, col in MOTION_CELLS:
        cell = img.crop((
            int(round(col * cw)),
            int(round(row * ch)),
            int(round((col + 1) * cw)),
            int(round((row + 1) * ch)),
        ))
        cleaned = remove_green_background(cell)
        if fname == "trans_summon_kb.png":
            cleaned = _clean_small_specks(cleaned, min_component_px=35)
        norm = normalize_sprite(cleaned, TARGET_CANVAS)
        norm.save(skin_dir / fname)
        saved[fname] = norm

    # Extract opposite right-facing stride contact (walk_2) from activity sheet Row 0 Col 1
    act = Image.open(activity_src).convert("RGB")
    aw, ah = act.size
    acw, ach = aw / 3.0, ah / 2.0
    walk2_cell = act.crop((
        int(round(1 * acw)),
        0,
        int(round(2 * acw)),
        int(round(ach)),
    ))
    walk2 = normalize_sprite(remove_green_background(walk2_cell), TARGET_CANVAS)
    walk2.save(skin_dir / "idle_act_walk_2.png")
    saved["idle_act_walk_2.png"] = walk2

    # Ensure sit_chill.png base exists cleanly from idle_act_sit_chill.png
    sit_src = skin_dir / "idle_act_sit_chill.png"
    if sit_src.exists():
        sit_im = Image.open(sit_src).convert("RGBA")
        sit_im.save(skin_dir / "sit_chill.png")

    if qa_preview_path is not None:
        order = [
            ("walk_0 (contact R)", saved["idle_act_walk_0.png"]),
            ("walk_1 (pass A)", saved["idle_act_walk_1.png"]),
            ("walk_2 (contact L)", saved["idle_act_walk_2.png"]),
            ("walk_3 (pass B)", saved["idle_act_walk_3.png"]),
            ("trans_stand_up", saved["trans_stand_up.png"]),
            ("trans_summon_kb", saved["trans_summon_kb.png"]),
        ]
        cell_sz = 192
        sheet = Image.new("RGBA", (cell_sz * 3, cell_sz * 2), (24, 22, 42, 255))
        d = ImageDraw.Draw(sheet)
        for idx, (label, im) in enumerate(order):
            r, c = divmod(idx, 3)
            x0, y0 = c * cell_sz, r * cell_sz
            d.rectangle([x0 + cell_sz // 2, y0, x0 + cell_sz - 1, y0 + cell_sz - 1], fill=(230, 232, 244, 255))
            small = im.resize((cell_sz, cell_sz), Image.Resampling.NEAREST)
            sheet.alpha_composite(small, (x0, y0))
            d.rectangle([x0 + 4, y0 + 4, x0 + 132, y0 + 20], fill=(20, 16, 38, 210))
            d.text((x0 + 8, y0 + 6), label, fill=(244, 208, 120, 255))
        sheet.save(qa_preview_path)


if __name__ == "__main__":
    if len(sys.argv) < 4:
        print("Usage: python slice_motion_sprites.py <walk_trans.jpg> <activity.jpg> <skin_dir> [qa_preview.png]")
        raise SystemExit(1)
    slice_motion_sprites(
        Path(sys.argv[1]),
        Path(sys.argv[2]),
        Path(sys.argv[3]),
        Path(sys.argv[4]) if len(sys.argv) >= 5 else None,
    )
    print("Sliced 4-frame walk cycle + 2 transition sprites.")
