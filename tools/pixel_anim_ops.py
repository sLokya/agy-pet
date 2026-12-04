"""Low-level Pillow pixel-deformation helpers for local sprite frame generation."""

from __future__ import annotations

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


def extract_hand_mask(im: Image.Image, box: tuple[int, int, int, int]) -> list[list[bool]]:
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


def shift_masked_region(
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


def shift_isolated_box(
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


def shear_tail(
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


def twitch_ear_tip(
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

    for y in range(y1 - 1, y0 - 1, -1):
        t = (y1 - y) / h
        dx = int(round(dx_tip * (t * t)))
        dy = int(round(dy_tip * (t * t)))
        for x in range(x0, x1):
            p = src_px[x, y]
            if p[3] == 0:
                continue
            nx, ny = x + dx, y + dy
            if 0 <= nx < base.width and 0 <= ny < base.height:
                dst_px[nx, ny] = p


def recoil_keyboard(base: Image.Image, target: Image.Image, dy: int) -> None:
    """Subtle 1-2px recoil on the floating holographic keyboard during keystrokes."""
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


def glance_eyes(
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
                    if a >= 200 and not (r > 235 and g > 210 and b > 195):
                        sr, sg, sb, sa = src_px[sx, sy]
                        if sa >= 200:
                            dst_px[x, y] = (sr, sg, sb, sa)


def draw_blink_eyes(
    frame: Image.Image,
    eye_ranges: tuple[tuple[int, int], ...] = ((115, 134), (151, 168)),
    y_top: int = 77,
    y_bot: int = 94,
    y_arc: int = 86,
    half_closed: bool = False,
) -> None:
    px = frame.load()
    skin = px[128, min(255, y_bot + 2)]
    if skin[3] < 200 or skin[0] < 200:
        skin = (255, 224, 212, 255)
    blush = (250, 200, 198, 255)
    lash = (68, 42, 86, 255)
    d = ImageDraw.Draw(frame)

    cover_bot = y_arc + 1 if half_closed else y_bot
    for x0, x1 in eye_ranges:
        for y in range(y_top, cover_bot):
            for x in range(x0, x1):
                r, g, b, a = px[x, y]
                if a < 128 or (b > r + 15 and g > 130):
                    continue
                px[x, y] = skin
        mid_x = (x0 + x1) // 2
        d.rectangle([x0 + 1, y_arc, x1 - 1, y_arc + 2], fill=lash)
        if not half_closed:
            d.rectangle([x0 + 3, y_arc - 2, x1 - 3, y_arc], fill=lash)
            d.rectangle([mid_x - 3, y_arc + 3, mid_x + 3, y_arc + 4], fill=blush)


def draw_pixel_fx(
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
