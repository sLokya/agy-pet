"""Stateless QPainter pixel-art FX and bare floating micro-bar renderer (no background capsule)."""

from __future__ import annotations

import math

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen

import config
from pet_core import FloatingCaption, PetState, PetViewModel, PixelParticle

QUESTION_BITMAP = (
    "..XXX..",
    ".XX.XX.",
    "XX...XX",
    "....XX.",
    "...XX..",
    "..XX...",
    "..XX...",
    ".......",
    "..XX...",
)

HEART_BITMAP = (
    ".XX.XX.",
    "XXXXXXX",
    "XXXXXXX",
    ".XXXXX.",
    "..XXX..",
    "...X...",
)

DOT_STATE_COLORS = {
    "thinking": config.COLORS["accent_cyan"],
    "tool": config.COLORS["accent_periwinkle"],
    "subagent": config.COLORS["accent_lavender"],
    "codex": config.COLORS["accent_codex"],
    "done": config.COLORS["border_gold"],
    "alert": config.COLORS["status_error"],
    "idle": "#8D87B8",
}


def compute_dock_rect(win_w: int, win_h: int, dots: list[str]) -> QRect:
    """Compute tight bounding rect of the bare floating dots + 5-day framed weekly gauge."""
    count = max(1, min(5, len(dots)))
    dot_size = 5
    dot_step = 7
    dots_w = count * dot_step - (dot_step - dot_size)
    gap = 6
    gauge_w = 52
    dock_w = dots_w + gap + gauge_w
    dock_h = 9
    dx = (win_w - dock_w) // 2
    dy = win_h - config.WINDOW_PADDING - dock_h
    return QRect(dx, dy, dock_w, dock_h)


def _quota_fill_color(pct: float | None) -> QColor:
    if pct is None:
        return QColor(config.COLORS["text_muted"])
    if pct < config.LOW_QUOTA_THRESHOLD_PCT:
        return QColor(config.COLORS["status_error"])
    if pct < 45.0:
        return QColor(config.COLORS["status_warn"])
    return QColor(config.COLORS["accent_lavender"])


def paint_pixel_star(painter: QPainter, cx: int, cy: int, radius: int, color: QColor) -> None:
    outline = QColor("#181330")
    outline.setAlpha(int(color.alpha() * 0.85))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(outline)
    painter.drawRect(cx - 2, cy - radius - 1, 4, radius * 2 + 3)
    painter.drawRect(cx - radius - 1, cy - 2, radius * 2 + 3, 4)

    painter.setBrush(color)
    painter.drawRect(cx - 1, cy - radius, 2, radius * 2 + 1)
    painter.drawRect(cx - radius, cy - 1, radius * 2 + 1, 2)
    white = QColor("#FFFFFF")
    white.setAlpha(color.alpha())
    painter.setBrush(white)
    painter.drawRect(cx - 1, cy - 1, 2, 2)


def _paint_bitmap(
    painter: QPainter,
    bitmap: tuple[str, ...],
    cx: int,
    cy: int,
    px_size: int,
    fill_color: QColor,
    alpha: float = 1.0,
) -> None:
    rows, cols = len(bitmap), len(bitmap[0])
    x0 = cx - (cols * px_size) // 2
    y0 = cy - (rows * px_size) // 2

    outline = QColor("#181330")
    outline.setAlpha(int(240 * alpha))
    fill = QColor(fill_color)
    fill.setAlpha(int(255 * alpha))

    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(outline)
    for r, line in enumerate(bitmap):
        for c, ch in enumerate(line):
            if ch == "X":
                painter.drawRect(x0 + c * px_size - 1, y0 + r * px_size - 1, px_size + 2, px_size + 2)
    painter.setBrush(fill)
    for r, line in enumerate(bitmap):
        for c, ch in enumerate(line):
            if ch == "X":
                painter.drawRect(x0 + c * px_size, y0 + r * px_size, px_size, px_size)


def paint_thinking_orbit(
    painter: QPainter, cx: int, cy: int, elapsed: float, spin_boosted: bool = False
) -> None:
    speed = 9.0 if spin_boosted else 2.6
    angle = elapsed * speed
    rx, ry = 25.0, 6.5

    painter.save()
    ring_col = QColor(config.COLORS["border_gold"] if spin_boosted else config.COLORS["accent_lavender"])
    ring_col.setAlpha(135 if spin_boosted else 75)
    painter.setPen(QPen(ring_col, 1.2, Qt.PenStyle.DotLine))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawEllipse(int(cx - rx), int(cy - ry), int(rx * 2), int(ry * 2))

    for offset_rad, col_hex in ((2.1, config.COLORS["accent_cyan"]), (4.2, config.COLORS["accent_pink"])):
        sa = angle + offset_rad
        sx = int(round(cx + math.cos(sa) * rx))
        sy = int(round(cy + math.sin(sa) * ry))
        depth = (math.sin(sa) + 1.0) * 0.5
        sc = QColor(col_hex)
        sc.setAlpha(int(120 + 135 * depth))
        paint_pixel_star(painter, sx, sy, 3 if depth > 0.5 else 2, sc)

    qx = int(round(cx + math.cos(angle) * rx))
    qy = int(round(cy + math.sin(angle) * ry))
    depth = (math.sin(angle) + 1.0) * 0.5
    q_color = QColor(config.COLORS["border_gold"] if depth > 0.45 else config.COLORS["accent_cyan"])
    _paint_bitmap(painter, QUESTION_BITMAP, qx, qy, 2, q_color, alpha=0.68 + 0.32 * depth)
    painter.restore()


def paint_parallel_wisps(
    painter: QPainter, cx: int, cy: int, dots: list[str], elapsed: float
) -> None:
    active = [d for d in dots if d in ("thinking", "tool", "subagent", "codex")]
    if len(active) < 2:
        return
    painter.save()
    rx, ry = 54.0, 26.0
    n = len(active)
    for idx, kind in enumerate(active):
        ang = elapsed * 1.9 + (idx * math.tau / n)
        wx = int(round(cx + math.cos(ang) * rx))
        wy = int(round(cy + math.sin(ang) * ry))
        depth = (math.sin(ang) + 1.0) * 0.5
        col = QColor(DOT_STATE_COLORS.get(kind, config.COLORS["accent_cyan"]))
        col.setAlpha(int(110 + 130 * depth))
        paint_pixel_star(painter, wx, wy, 3 if depth > 0.55 else 2, col)
    painter.restore()


def paint_sleeping_zzz(painter: QPainter, x: int, y: int, elapsed: float) -> None:
    painter.save()
    painter.setFont(QFont("Consolas", 9, QFont.Weight.Bold))
    for idx, ch in enumerate(("z", "Z", "z")):
        phase = (elapsed * 0.55 + idx * 0.33) % 1.0
        px = x + int(phase * 14) + idx * 4
        py = y - int(phase * 24)
        alpha = int(255 * math.sin(phase * math.pi))
        col = QColor(config.COLORS["accent_lavender"])
        col.setAlpha(max(0, min(255, alpha)))
        painter.setPen(col)
        painter.drawText(px, py, ch)
    painter.restore()


def paint_done_sparkles(painter: QPainter, cx: int, cy: int, elapsed: float) -> None:
    painter.save()
    spots = (
        (-42, -6, config.COLORS["border_gold"], 0.0),
        (40, -10, config.COLORS["accent_cyan"], 1.4),
        (0, -24, config.COLORS["accent_pink"], 2.8),
    )
    for ox, oy, col_hex, phase in spots:
        pulse = (math.sin(elapsed * 5.0 + phase) + 1.0) * 0.5
        col = QColor(col_hex)
        col.setAlpha(int(110 + 145 * pulse))
        paint_pixel_star(painter, cx + ox, cy + oy, 4 if pulse > 0.5 else 2, col)
    painter.restore()


def paint_alert_badge(painter: QPainter, rect: QRect, elapsed: float) -> None:
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    pulse = (math.sin(elapsed * 6.0) + 1.0) * 0.5
    glow = QColor(config.COLORS["status_error"])
    glow.setAlpha(int(60 + 90 * pulse))
    painter.setBrush(glow)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawEllipse(rect.adjusted(-3, -3, 3, 3))

    painter.setBrush(QColor(config.COLORS["status_error"]))
    painter.setPen(QPen(QColor(config.COLORS["border_gold"]), 1.5))
    painter.drawEllipse(rect)
    painter.setPen(QColor("#FFFFFF"))
    painter.setFont(QFont("Microsoft YaHei UI", 9, QFont.Weight.Bold))
    painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, "!")
    painter.restore()


def paint_particles(
    painter: QPainter, items: list[tuple[PixelParticle, float]]
) -> None:
    if not items:
        return
    painter.save()
    for p, prog in items:
        age = prog * p.life_sec
        x = int(round(p.x + p.vx * age))
        y = int(round(p.y + p.vy * age + 18.0 * age * age))
        alpha = max(0.0, min(1.0, 1.0 - prog * prog))
        col = QColor(p.color_hex)
        col.setAlpha(int(255 * alpha))

        if p.kind == "heart":
            # Bold 2px-block pixel hearts (14x12px) — unmistakably readable!
            _paint_bitmap(painter, HEART_BITMAP, x, y, 2, col, alpha=alpha)
        elif p.kind == "star":
            paint_pixel_star(painter, x, y, 4, col)
        elif p.kind == "spark":
            out = QColor("#181330")
            out.setAlpha(int(210 * alpha))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(out)
            painter.drawRect(x - 2, y - 2, 6, 6)
            painter.setBrush(col)
            painter.drawRect(x - 1, y - 1, 4, 4)
        elif p.kind in ("bang", "anger"):
            ch = "!" if p.kind == "bang" else "#"
            painter.setFont(QFont("Consolas", 13, QFont.Weight.Bold))
            out = QColor("#181330")
            out.setAlpha(int(240 * alpha))
            painter.setPen(out)
            for ox, oy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                painter.drawText(x - 5 + ox, y + oy, ch)
            painter.setPen(col)
            painter.drawText(x - 5, y, ch)
    painter.restore()


def paint_floating_caption(
    painter: QPainter,
    cx: int,
    top_y: int,
    caption_pair: tuple[FloatingCaption, float] | None,
) -> None:
    if caption_pair is None:
        return
    cap, prog = caption_pair
    alpha = 1.0 if prog < 0.65 else max(0.0, (1.0 - prog) / 0.35)
    y = int(round(top_y - prog * 12.0))

    painter.save()
    font = QFont("Microsoft YaHei UI", 8, QFont.Weight.Bold)
    painter.setFont(font)
    box = QRect(4, y, cx * 2 - 8, 16)

    outline = QColor("#141026")
    outline.setAlpha(int(235 * alpha))
    painter.setPen(outline)
    for ox, oy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        painter.drawText(box.translated(ox, oy), Qt.AlignmentFlag.AlignCenter, cap.text)

    col = QColor(cap.color_hex)
    col.setAlpha(int(255 * alpha))
    painter.setPen(col)
    painter.drawText(box, Qt.AlignmentFlag.AlignCenter, cap.text)
    painter.restore()


def paint_ultra_slim_dock(
    painter: QPainter, dock_rect: QRect, vm: PetViewModel, elapsed: float
) -> None:
    """Bare floating micro-HUD (NO outer capsule): outlined status dots + high-contrast framed weekly bar."""
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    dots = vm.parallel_dots or ["idle"]
    dot_size = 5
    dot_step = 7
    gap = 6
    gauge_w = 52
    gauge_h = 7

    dx, dy, dock_h = dock_rect.x(), dock_rect.y(), dock_rect.height()
    outline_col = QColor("#141026")
    outline_col.setAlpha(235)

    # Left: Bare outlined colored status dots
    dot_y = dy + (dock_h - dot_size) // 2
    cursor_x = dx
    for idx, kind in enumerate(dots[:5]):
        is_live = kind in ("thinking", "tool", "subagent", "codex", "alert")
        pulse = (0.65 + 0.35 * math.sin(elapsed * 5.4 + idx * 1.15)) if is_live else 0.95
        col = QColor(DOT_STATE_COLORS.get(kind, config.COLORS["text_muted"]))
        col.setAlpha(int(255 * pulse))
        painter.setPen(QPen(outline_col, 1.1))
        painter.setBrush(col)
        painter.drawEllipse(cursor_x, dot_y, dot_size, dot_size)
        cursor_x += dot_step

    dots_w = len(dots[:5]) * dot_step - (dot_step - dot_size)

    # Right: Bare framed Gemini weekly bar with high-contrast empty trough (clear on dark & light walls!)
    gx = dx + dots_w + gap
    gy = dy + (dock_h - gauge_h) // 2
    week_pct = vm.secondary_quota_pct

    # Outer 1px crisp dark shadow rim so it stands off white wallpapers
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(outline_col, 1.4))
    painter.drawRoundedRect(QRect(gx - 1, gy - 1, gauge_w + 2, gauge_h + 2), 3.0, 3.0)

    # Distinct frosted slate-lavender empty trough + luminous thin inner rim (clear on dark wallpapers!)
    trough = QColor("#4A4473")
    trough.setAlpha(228)
    inner_rim = QColor(
        config.COLORS["status_error"]
        if vm.unread_alerts
        else config.COLORS["border_gold"]
        if vm.state == PetState.DONE
        else "#C8D0FF"
    )
    inner_rim.setAlpha(215)
    painter.setBrush(trough)
    painter.setPen(QPen(inner_rim, 0.9))
    painter.drawRoundedRect(QRect(gx, gy, gauge_w, gauge_h), 2.2, 2.2)

    # Vibrant purple fill with subtle top highlight strip
    if week_pct is not None and week_pct > 0:
        inner_max = gauge_w - 2
        fill_w = max(2, int(round(inner_max * max(0.0, min(100.0, week_pct)) / 100.0)))
        fill_col = _quota_fill_color(week_pct)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(fill_col)
        painter.drawRoundedRect(QRect(gx + 1, gy + 1, fill_w, gauge_h - 2), 1.4, 1.4)
        # Subtle glossy top 1px highlight on purple bar
        hi = QColor("#EFE6FF")
        hi.setAlpha(135)
        painter.setBrush(hi)
        painter.drawRect(gx + 2, gy + 1, max(1, fill_w - 2), 1)

    # 5 equal daily segments (20% = 1 workday per segment, exact 10px intervals inside 50px inner bar)
    tick_col = QColor("#1C1736")
    tick_col.setAlpha(155)
    painter.setPen(QPen(tick_col, 1.0))
    for seg in range(1, 5):
        tx = gx + 1 + seg * 10
        painter.drawLine(tx, gy + 1, tx, gy + gauge_h - 2)

    painter.restore()
