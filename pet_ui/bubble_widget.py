"""Compact floating speech bubble for completion notices and alerts."""

from __future__ import annotations

from PySide6.QtCore import QPoint, QRect, QTimer, Qt, Signal
from PySide6.QtGui import QColor, QFont, QMouseEvent, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget

import config


class BubbleWidget(QWidget):
    """Pixel-styled speech bubble anchored above the catgirl."""

    clicked = Signal(str)  # emits "completion" or "alert"

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        self._kind = "completion"
        self._border_color = QColor(config.COLORS["border_gold"])
        self._tail_on_bottom = True

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 14)
        layout.setSpacing(2)

        self._title_lbl = QLabel()
        title_font = QFont("Microsoft YaHei UI", 9, QFont.Weight.Bold)
        self._title_lbl.setFont(title_font)
        self._title_lbl.setStyleSheet(f"color: {config.COLORS['border_gold']}; background: transparent;")

        self._body_lbl = QLabel()
        body_font = QFont("Microsoft YaHei UI", 8)
        self._body_lbl.setFont(body_font)
        self._body_lbl.setWordWrap(True)
        self._body_lbl.setMaximumWidth(210)
        self._body_lbl.setStyleSheet(f"color: {config.COLORS['text_primary']}; background: transparent;")

        layout.addWidget(self._title_lbl)
        layout.addWidget(self._body_lbl)

        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self.hide)

    def show_message(
        self,
        kind: str,
        title: str,
        body: str,
        anchor_rect: QRect,
        auto_hide_sec: float | None = None,
    ) -> None:
        self._kind = kind
        if kind == "alert":
            accent = config.COLORS["status_error"]
        else:
            accent = config.COLORS["border_gold"]

        self._border_color = QColor(accent)
        self._title_lbl.setStyleSheet(f"color: {accent}; background: transparent;")
        self._title_lbl.setText(title)
        self._body_lbl.setText(body)
        self.adjustSize()

        self.reposition(anchor_rect)
        self.show()
        self.update()

        self._hide_timer.stop()
        if auto_hide_sec is not None and auto_hide_sec > 0:
            self._hide_timer.start(int(auto_hide_sec * 1000))

    def reposition(self, anchor_rect: QRect) -> None:
        screen = QApplication.screenAt(anchor_rect.center()) or QApplication.primaryScreen()
        avail = screen.availableGeometry() if screen else QRect(0, 0, 1920, 1080)

        w, h = self.width(), self.height()
        x = anchor_rect.center().x() - w // 2
        x = max(avail.left() + 8, min(x, avail.right() - w - 8))

        above_y = anchor_rect.top() - h + 4
        if above_y >= avail.top() + 8:
            y = above_y
            self._tail_on_bottom = True
            self.layout().setContentsMargins(12, 8, 12, 14)
        else:
            y = anchor_rect.bottom() + 4
            self._tail_on_bottom = False
            self.layout().setContentsMargins(12, 14, 12, 8)

        self.move(QPoint(x, y))

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        w, h = self.width(), self.height()
        tail_h = 7
        rect_y = 2 if self._tail_on_bottom else tail_h + 2
        rect_h = h - tail_h - 4
        box = QRect(2, rect_y, w - 4, max(20, rect_h))

        bg = QColor(config.COLORS["bg_dark"])
        bg.setAlpha(240)
        painter.setBrush(bg)
        painter.setPen(QPen(self._border_color, 1.8))

        path = QPainterPath()
        path.addRoundedRect(box, 8, 8)
        painter.drawPath(path)

        # Tiny speech pointer triangle
        mid_x = w // 2
        tri = QPainterPath()
        if self._tail_on_bottom:
            base_y = box.bottom()
            tri.moveTo(mid_x - 6, base_y - 1)
            tri.lineTo(mid_x + 6, base_y - 1)
            tri.lineTo(mid_x, base_y + tail_h - 1)
        else:
            base_y = box.top()
            tri.moveTo(mid_x - 6, base_y + 1)
            tri.lineTo(mid_x + 6, base_y + 1)
            tri.lineTo(mid_x, base_y - tail_h + 1)
        tri.closeSubpath()
        painter.fillPath(tri, bg)
        painter.setPen(QPen(self._border_color, 1.6))
        painter.drawLine(
            int(mid_x - 5),
            int(base_y),
            int(mid_x),
            int(base_y + (tail_h - 1 if self._tail_on_bottom else -(tail_h - 1))),
        )
        painter.drawLine(
            int(mid_x + 5),
            int(base_y),
            int(mid_x),
            int(base_y + (tail_h - 1 if self._tail_on_bottom else -(tail_h - 1))),
        )

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self._kind)
            self.hide()
            event.accept()
            return
        super().mousePressEvent(event)
