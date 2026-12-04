"""Generate rich 6-12 frame local pixel animations for all 6 states of gemini-catgirl."""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from PIL import Image, ImageDraw

TOOL_LEFT_HAND = (67, 126, 95, 144)
TOOL_RIGHT_HAND = (111, 136, 142, 151)
TOOL_KEYBOARD_BOX = (30, 140, 102, 178)


def _is_skin_pixel(r: int, g: int, b: int, a: int) -> bool:
    if a < 128:
        return False
    if r >= 185 and g >= 135 and (r - b) >= 18 and r >= g:
        return True
    if r >= 145 and g >= 95 and b >= 85 and (r - b) >= 22 and r > g:
        return True
    return False


def _is_keyboard_pixel(r: int, g: int, b: int, a: int) -> bool:
    """Detect cyan/sky holographic keyboard pixels without touching her sleeve/skirt."""
    if a < 128:
        return False
    return b >= 165 and g >= 165 and r <= 190


def _extract_hand_mask(im: Image.Image, box: tuple[int, int, int, int]) -> list[list[bool]]:
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    px = im.load()
    skin = [[_is_skin_pixel(*px[x0 + i, y0 + j]) for i in range(w)] for j in range(h)]

    mask = [row[:] for row in skin]
    for _ in range(2):
        prev = [row[:] for row in mask]
        for j in range(h):
            for i in range(w):
                if prev[j][i]:
                    continue
                r, g, b, a = px[x0 + i, y0 + j]
                if a < 128 or max(r, g, b) >= 125:
                    continue
                for dy in (-1, 0, 1):
                    for dx in (-1, 0, 1):
                        nj, ni = j + dy, i + dx
                        if 0 <= nj < h and 0 <= ni < w and prev[nj][ni]:
                            mask[j][i] = True
                            break
                    if mask[j][i]:
                        break
    return mask


def _shift_masked_region(
    base: Image.Image,
    target: Image.Image,
    box: tuple[int, int, int, int],
    mask: list[list[bool]],
    dx: int,
    dy: int,
) -> None:
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    src_px = base.load()
    dst_px = target.load()

    for j in range(h):
        for i in range(w):
            if not mask[j][i]:
                continue
            gx, gy = x0 + i, y0 + j
            fill = (0, 0, 0, 0)
            for step in range(1, 16):
                sy = gy - step
                if sy < 0:
                    break
                in_box = y0 <= sy < y1
                if not in_box or not mask[sy - y0][i]:
                    fill = src_px[gx, sy]
                    break
            dst_px[gx, gy] = fill

    for j in range(h):
        for i in range(w):
            if not mask[j][i]:
                continue
            nx, ny = x0 + i + dx, y0 + j + dy
            if 0 <= nx < base.width and 0 <= ny < base.height:
                dst_px[nx, ny] = src_px[x0 + i, y0 + j]


def _shift_isolated_box(
    base: Image.Image,
    target: Image.Image,
    box: tuple[int, int, int, int],
    dx: int,
    dy: int,
) -> None:
    x0, y0, x1, y1 = box
    src_px = base.load()
    dst_px = target.load()
    patch = []
    for y in range(y0, y1):
        for x in range(x0, x1):
            p = src_px[x, y]
            if p[3] > 0:
                patch.append((x, y, p))
                dst_px[x, y] = (0, 0, 0, 0)
    for x, y, p in patch:
        nx, ny = x + dx, y + dy
        if 0 <= nx < base.width and 0 <= ny < base.height:
            dst_px[nx, ny] = p


def _shear_tail(
    base: Image.Image,
    target: Image.Image,
    box: tuple[int, int, int, int],
    tip_side: str,
    max_dy: float,
) -> None:
    x0, y0, x1, y1 = box
    w = max(1, x1 - x0)
    src_px = base.load()
    dst_px = target.load()

    for y in range(y0, y1):
        for x in range(x0, x1):
            if src_px[x, y][3] > 0:
                dst_px[x, y] = (0, 0, 0, 0)

    for x in range(x0, x1):
        t = (x1 - x) / w if tip_side == "left" else (x - x0) / w
        dy = int(round(max_dy * (t * t)))
        for y in range(y0, y1):
            p = src_px[x, y]
            if p[3] == 0:
                continue
            ny = y + dy
            if 0 <= ny < base.height:
                dst_px[x, ny] = p


def _twitch_ear_tip(
    base: Image.Image,
    target: Image.Image,
    box: tuple[int, int, int, int],
    dx_tip: float,
    dy_tip: float,
) -> None:
    """Seamlessly tilt a cat ear tip downward/outward while keeping the ear base locked."""
    x0, y0, x1, y1 = box
    h = max(1, y1 - y0)
    src_px = base.load()
    dst_px = target.load()

    for y in range(y0, y1):
        for x in range(x0, x1):
            if src_px[x, y][3] > 0:
                dst_px[x, y] = (0, 0, 0, 0)

    # Traverse bottom-to-top so tip pixels cleanly layer over base
    for y in range(y1 - 1, y0 - 1, -1):
        t = (y1 - y) / h  # 0 at ear base, 1 at very tip
        dx = int(round(dx_tip * (t * t)))
        dy = int(round(dy_tip * (t * t)))
        for x in range(x0, x1):
            p = src_px[x, y]
            if p[3] == 0:
                continue
            nx, ny = x + dx, y + dy
            if 0 <= nx < base.width and 0 <= ny < base.height:
                dst_px[nx, ny] = p


def _recoil_keyboard(base: Image.Image, target: Image.Image, dy: int) -> None:
    """Subtle 1-2px recoil on the floating holographic keyboard during heavy keystrokes."""
    if dy == 0:
        return
    x0, y0, x1, y1 = TOOL_KEYBOARD_BOX
    src_px = base.load()
    dst_px = target.load()
    patch = []
    for y in range(y0, y1):
        for x in range(x0, x1):
            p = src_px[x, y]
            if _is_keyboard_pixel(*p):
                patch.append((x, y, p))
                dst_px[x, y] = (0, 0, 0, 0)
    for x, y, p in patch:
        ny = y + dy
        if 0 <= ny < base.height:
            dst_px[x, ny] = p


def _glance_eyes(
    base: Image.Image,
    target: Image.Image,
    eye_boxes: tuple[tuple[int, int, int, int], ...],
    dx: int,
    dy: int,
) -> None:
    """Subtle pupil glance inside eye interiors (preserves eyelid & hair bangs)."""
    src_px = base.load()
    dst_px = target.load()
    for x0, y0, x1, y1 in eye_boxes:
        for y in range(y0, y1):
            for x in range(x0, x1):
                sx, sy = x - dx, y - dy
                if x0 <= sx < x1 and y0 <= sy < y1:
                    r, g, b, a = src_px[x, y]
                    # Only shift saturated iris/pupil pixels, keep sclera & skin steady
                    if a >= 200 and not (r > 235 and g > 210 and b > 195):
                        sr, sg, sb, sa = src_px[sx, sy]
                        if sa >= 200:
                            dst_px[x, y] = (sr, sg, sb, sa)


def _draw_blink_eyes(frame: Image.Image) -> None:
    px = frame.load()
    skin = px[118, 95]
    if skin[3] < 200 or skin[0] < 200:
        skin = (255, 224, 212, 255)
    blush = (250, 200, 198, 255)
    lash = (68, 42, 86, 255)
    d = ImageDraw.Draw(frame)

    for x0, x1 in ((115, 134), (151, 168)):
        for y in range(77, 94):
            for x in range(x0, x1):
                r, g, b, a = px[x, y]
                if a < 128 or (b > r + 15 and g > 130):
                    continue
                px[x, y] = skin
        mid_x = (x0 + x1) // 2
        y_arc = 86
        d.rectangle([x0 + 2, y_arc, x1 - 2, y_arc + 2], fill=lash)
        d.rectangle([x0 + 4, y_arc - 2, x1 - 4, y_arc], fill=lash)
        d.rectangle([mid_x - 3, y_arc + 3, mid_x + 3, y_arc + 4], fill=blush)


def _draw_pixel_fx(
    im: Image.Image,
    sparks: list[tuple[int, int, tuple[int, int, int, int]]] | None = None,
    keys: list[tuple[int, int, tuple[int, int, int, int]]] | None = None,
    bits: list[tuple[int, int, tuple[int, int, int, int]]] | None = None,
) -> None:
    overlay = Image.new("RGBA", im.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    for kx, ky, col in keys or ():
        d.rectangle([kx - 3, ky - 2, kx + 3, ky + 2], fill=col)
        d.rectangle([kx - 1, ky - 1, kx + 1, ky + 1], fill=(242, 253, 255, 245))
    for bx, by, col in bits or ():
        d.rectangle([bx, by, bx + 2, by + 2], fill=col)
    for sx, sy, col in sparks or ():
        d.rectangle([sx - 1, sy - 3, sx + 1, sy + 3], fill=col)
        d.rectangle([sx - 3, sy - 1, sx + 3, sy + 1], fill=col)
        d.rectangle([sx - 1, sy - 1, sx + 1, sy + 1], fill=(255, 255, 255, 255))
    im.alpha_composite(overlay)


def _build_idle_frames(skin_dir: Path) -> tuple[list[str], list[Image.Image]]:
    base = Image.open(skin_dir / "idle.png").convert("RGBA")
    tail_box = (42, 178, 96, 234)
    ahoge_box = (118, 6, 152, 34)
    left_ear = (82, 18, 114, 52)
    right_ear = (154, 16, 186, 48)

    names: list[str] = []
    frames: list[Image.Image] = []
    for idx in range(12):
        fr = base.copy()
        phase = idx / 12.0 * math.tau
        _shear_tail(base, fr, tail_box, "left", math.sin(phase) * 5.0)
        ahx = int(round(math.sin(phase) * 2.0))
        if ahx:
            _shift_isolated_box(base, fr, ahoge_box, ahx, 0)
        # Independent cat-ear twitches
        if idx == 3:
            _twitch_ear_tip(base, fr, left_ear, -2.0, 3.0)
        elif idx == 9:
            _twitch_ear_tip(base, fr, right_ear, 2.0, 3.0)
        # Natural blink (frame 6)
        if idx == 6:
            _draw_blink_eyes(fr)
        # Travelling hairclip star glint
        if idx in (2, 3):
            _draw_pixel_fx(fr, sparks=[(174 + (idx - 2) * 3, 50 - (idx - 2) * 2, (103, 232, 249, 225))])
        name = f"idle_{idx}.png"
        fr.save(skin_dir / name)
        names.append(name)
        frames.append(fr)
    return names, frames


def _build_thinking_frames(skin_dir: Path) -> tuple[list[str], list[Image.Image]]:
    base = Image.open(skin_dir / "thinking.png").convert("RGBA")
    tail_box = (40, 176, 88, 244)
    ahoge_box = (102, 8, 134, 34)
    chin_hand_box = (136, 98, 158, 128)
    star_box = (186, 46, 218, 78)
    right_ear = (136, 14, 166, 46)
    eye_boxes = ((98, 79, 121, 93), (138, 76, 156, 90))
    hand_mask = _extract_hand_mask(base, chin_hand_box)

    hand_dys = (0, -2, 0, -2, 0, 1, 2, 1)
    star_dys = (-3, -2, 0, 2, 3, 2, 0, -2)

    names: list[str] = []
    frames: list[Image.Image] = []
    for idx in range(8):
        fr = base.copy()
        phase = idx / 8.0 * math.tau
        _shear_tail(base, fr, tail_box, "left", math.sin(phase) * 4.5)
        ahx = int(round(math.sin(phase) * 2.0))
        if ahx:
            _shift_isolated_box(base, fr, ahoge_box, ahx, 0)
        if hand_dys[idx]:
            _shift_masked_region(base, fr, chin_hand_box, hand_mask, 0, hand_dys[idx])
        if star_dys[idx]:
            _shift_isolated_box(base, fr, star_box, 0, star_dys[idx])
        if idx in (2, 3, 4, 5):
            _glance_eyes(base, fr, eye_boxes, dx=2, dy=-1)
        if idx == 4:
            _twitch_ear_tip(base, fr, right_ear, 2.0, 2.5)
        name = f"thinking_{idx}.png"
        fr.save(skin_dir / name)
        names.append(name)
        frames.append(fr)
    return names, frames


def _build_tool_frames(skin_dir: Path) -> tuple[list[str], list[Image.Image]]:
    base = Image.open(skin_dir / "tool_running.png").convert("RGBA")
    left_mask = _extract_hand_mask(base, TOOL_LEFT_HAND)
    right_mask = _extract_hand_mask(base, TOOL_RIGHT_HAND)
    tail_box = (182, 174, 236, 234)
    right_ear = (144, 16, 172, 48)

    # Rich 8-frame varied typing combo with keyboard micro-recoil & floating pixel bits
    specs = [
        ((0, 6), (0, -3), 2, -4.5, [(58, 152, (103, 232, 249, 225))], [(56, 134, (103, 232, 249, 240))], [(44, 128, (103, 232, 249, 210))]),
        ((0, -3), (0, 2), 0, -2.0, [(68, 156, (167, 139, 250, 180))], [], [(46, 120, (196, 155, 255, 200))]),
        ((0, -3), (-1, 5), 2, 2.5, [(82, 160, (196, 155, 255, 230))], [(86, 130, (244, 208, 120, 240))], [(62, 126, (244, 208, 120, 220))]),
        ((0, 4), (0, -2), 1, 4.5, [(52, 150, (103, 232, 249, 220))], [], [(64, 118, (103, 232, 249, 185))]),
        ((0, -2), (-1, 5), 1, 3.0, [(76, 158, (244, 143, 177, 215))], [(52, 136, (244, 143, 177, 220))], [(72, 124, (196, 155, 255, 215))]),
        ((0, 6), (-1, 4), 2, -1.0, [(58, 152, (103, 232, 249, 235)), (80, 160, (244, 208, 120, 220))], [(70, 126, (244, 208, 120, 240))], [(50, 122, (103, 232, 249, 230))]),
        ((0, -3), (0, -2), 0, -4.0, [(64, 154, (103, 232, 249, 150))], [], [(52, 114, (244, 143, 177, 175))]),
        ((0, 3), (0, 1), 1, -2.5, [(72, 156, (167, 139, 250, 195))], [(82, 134, (103, 232, 249, 215))], [(68, 120, (244, 208, 120, 185))]),
    ]

    names: list[str] = []
    frames: list[Image.Image] = []
    for idx, ((ldx, ldy), (rdx, rdy), krec, wag, keys, sparks, bits) in enumerate(specs):
        fr = base.copy()
        _shear_tail(base, fr, tail_box, "right", wag)
        _recoil_keyboard(base, fr, krec)
        _shift_masked_region(base, fr, TOOL_LEFT_HAND, left_mask, ldx, ldy)
        _shift_masked_region(base, fr, TOOL_RIGHT_HAND, right_mask, rdx, rdy)
        if idx == 4:
            _twitch_ear_tip(base, fr, right_ear, 1.5, 2.5)
        _draw_pixel_fx(fr, sparks=sparks, keys=keys, bits=bits)
        name = f"tool_running_{idx}.png"
        fr.save(skin_dir / name)
        names.append(name)
        frames.append(fr)
    return names, frames


def _build_done_frames(skin_dir: Path) -> tuple[list[str], list[Image.Image]]:
    base = Image.open(skin_dir / "done.png").convert("RGBA")
    tail_box = (44, 174, 92, 238)
    peace_hand = (170, 90, 196, 130)
    left_hand = (64, 126, 92, 148)
    left_spark = (34, 46, 62, 86)
    right_spark = (194, 38, 226, 80)
    left_ear = (76, 18, 108, 52)
    peace_mask = _extract_hand_mask(base, peace_hand)
    left_mask = _extract_hand_mask(base, left_hand)

    names: list[str] = []
    frames: list[Image.Image] = []
    for idx in range(8):
        fr = base.copy()
        phase = idx / 8.0 * math.tau
        _shear_tail(base, fr, tail_box, "left", math.sin(phase * 2) * 6.0)
        # Smooth figure-8 celebratory wave
        px = int(round(math.sin(phase) * 3.5))
        py = int(round(-abs(math.cos(phase)) * 4.5))
        ly = int(round(math.sin(phase) * 3.0))
        _shift_masked_region(base, fr, peace_hand, peace_mask, px, py)
        _shift_masked_region(base, fr, left_hand, left_mask, 0, ly)
        _shift_isolated_box(base, fr, left_spark, 0, int(round(math.sin(phase) * 3.0)))
        _shift_isolated_box(base, fr, right_spark, 0, int(round(-math.sin(phase) * 3.0)))
        if idx in (1, 5):
            _twitch_ear_tip(base, fr, left_ear, -2.0, 2.5)
        name = f"done_{idx}.png"
        fr.save(skin_dir / name)
        names.append(name)
        frames.append(fr)
    return names, frames


def _build_alert_frames(skin_dir: Path) -> tuple[list[str], list[Image.Image]]:
    base = Image.open(skin_dir / "alert.png").convert("RGBA")
    tail_box = (48, 176, 90, 236)
    left_hand = (70, 102, 100, 132)
    right_hand = (164, 102, 194, 132)
    sweat_box = (38, 40, 64, 80)
    bang_box = (190, 34, 218, 76)
    left_ear = (66, 30, 104, 60)
    right_ear = (158, 30, 198, 60)
    left_mask = _extract_hand_mask(base, left_hand)
    right_mask = _extract_hand_mask(base, right_hand)

    specs = [
        (-3.5, (-2, -3), (2, 2), 0, 0, True),
        (3.5, (2, 2), (-2, -3), 3, -4, False),
        (-3.5, (-3, -2), (3, 1), 6, -1, False),
        (3.5, (1, 3), (-1, -4), 9, -5, True),
        (-3.0, (-2, -3), (2, 2), 12, -2, False),
        (3.0, (2, 1), (-2, -2), 14, -4, False),
    ]
    names: list[str] = []
    frames: list[Image.Image] = []
    for idx, (wag, (lx, ly), (rx, ry), swy, bgy, ear_twitch) in enumerate(specs):
        fr = base.copy()
        _shear_tail(base, fr, tail_box, "left", wag)
        _shift_masked_region(base, fr, left_hand, left_mask, lx, ly)
        _shift_masked_region(base, fr, right_hand, right_mask, rx, ry)
        _shift_isolated_box(base, fr, sweat_box, 0, swy)
        _shift_isolated_box(base, fr, bang_box, 0, bgy)
        if ear_twitch:
            _twitch_ear_tip(base, fr, left_ear, -2.0, 2.5)
            _twitch_ear_tip(base, fr, right_ear, 2.0, 2.5)
        name = f"alert_{idx}.png"
        fr.save(skin_dir / name)
        names.append(name)
        frames.append(fr)
    return names, frames


def _build_sleeping_frames(skin_dir: Path) -> tuple[list[str], list[Image.Image]]:
    base = Image.open(skin_dir / "sleeping.png").convert("RGBA")
    tail_box = (46, 180, 106, 244)
    right_ear = (150, 22, 184, 58)

    names: list[str] = []
    frames: list[Image.Image] = []
    for idx in range(8):
        fr = base.copy()
        phase = idx / 8.0 * math.tau
        dy = int(round((1.0 - math.cos(phase)) * 1.2))  # 0 -> 1 -> 2 -> 1 -> 0 smooth breath
        if dy > 0:
            upper = base.crop((0, 0, 256, 152))
            blank = Image.new("RGBA", (256, 152), (0, 0, 0, 0))
            fr.paste(blank, (0, 0))
            fr.alpha_composite(upper, (0, dy))
        _shear_tail(base, fr, tail_box, "left", math.sin(phase) * 3.0)
        # Cute sleepy dream ear twitch on frame 5
        if idx == 5:
            _twitch_ear_tip(base, fr, right_ear, 1.5, 2.5)
        name = f"sleeping_{idx}.png"
        fr.save(skin_dir / name)
        names.append(name)
        frames.append(fr)
    return names, frames


def build_all_animations(skin_dir: Path, qa_preview_path: Path | None = None) -> None:
    # Clean stale old frame PNGs first so frame counts stay tidy
    for old in skin_dir.glob("*_[0-9]*.png"):
        old.unlink(missing_ok=True)

    builders = {
        "idle": (_build_idle_frames, 250),
        "thinking": (_build_thinking_frames, 230),
        "tool_running": (_build_tool_frames, 155),
        "done": (_build_done_frames, 175),
        "alert": (_build_alert_frames, 145),
        "sleeping": (_build_sleeping_frames, 420),
    }

    meta_path = skin_dir / "skin.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    meta.setdefault("states", {})
    meta.setdefault("frameIntervalMs", {})

    qa_rows: list[tuple[str, list[Image.Image]]] = []
    for state, (fn, interval_ms) in builders.items():
        names, frames = fn(skin_dir)
        meta["states"][state] = names
        meta["frameIntervalMs"][state] = interval_ms
        # Pick 4 evenly spaced frames across the cycle for QA sheet
        n = len(frames)
        sample = [frames[0], frames[n // 3], frames[(2 * n) // 3], frames[-1]]
        qa_rows.append((state, sample))

    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    if qa_preview_path is not None:
        cell = 160
        sheet = Image.new("RGBA", (cell * 4, cell * len(qa_rows)), (24, 22, 42, 255))
        d = ImageDraw.Draw(sheet)
        for r_idx, (st_name, sample) in enumerate(qa_rows):
            for c_idx, fr in enumerate(sample):
                small = fr.resize((cell, cell), Image.Resampling.NEAREST)
                sheet.alpha_composite(small, (c_idx * cell, r_idx * cell))
            d.text((6, r_idx * cell + 4), f"{st_name.upper()} ({len(meta['states'][st_name])}f)", fill=(244, 208, 120, 255))
        sheet.save(qa_preview_path)


if __name__ == "__main__":
    sdir = (
        Path(sys.argv[1])
        if len(sys.argv) >= 2
        else Path(__file__).resolve().parent.parent / "skins" / "gemini-catgirl"
    )
    prv = Path(sys.argv[2]) if len(sys.argv) >= 3 else None
    build_all_animations(sdir, prv)
    print(f"Built rich 6-12 frame animations for all 6 states in {sdir}")
