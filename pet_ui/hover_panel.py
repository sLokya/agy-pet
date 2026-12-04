"""Compact pixel-aesthetic hover dashboard prioritizing parallel tasks & multi-pool quota."""

from __future__ import annotations

from datetime import datetime, timezone

from PySide6.QtCore import QPoint, QRect, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

import config
from pet_core import ParallelTaskItem, PetViewModel


def _fmt_tokens(n: int) -> str:
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if n >= 1_000:
        return f"{n / 1_000:.1f}k"
    return str(n)


def _fmt_age(sec: int, is_running: bool) -> str:
    if is_running:
        return "运行中"
    if sec < 60:
        return f"{sec}s前"
    return f"{sec // 60}m前"


def _fmt_reset_countdown(iso_str: str | None) -> str:
    if not iso_str:
        return ""
    try:
        dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
        delta_sec = int((dt - datetime.now(timezone.utc)).total_seconds())
        if delta_sec <= 0:
            return "即将重置"
        hours, rem = divmod(delta_sec, 3600)
        mins = rem // 60
        if hours >= 24:
            return f"{hours // 24}d{hours % 24}h"
        if hours > 0:
            return f"{hours}h{mins:02d}m"
        return f"{mins}m"
    except ValueError:
        return ""


class _TaskRow(QWidget):
    """Single compact parallel/recent task row."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(6, 3, 6, 3)
        row.setSpacing(5)

        self._dot = QLabel("●")
        self._dot.setFixedWidth(10)
        self._dot.setStyleSheet(f"color: {config.COLORS['accent_cyan']}; font-size: 9px;")

        self._title = QLabel()
        self._title.setStyleSheet(f"color: {config.COLORS['text_primary']}; font-size: 11px;")

        self._meta = QLabel()
        self._meta.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self._meta.setStyleSheet(f"color: {config.COLORS['text_muted']}; font-size: 10px;")

        row.addWidget(self._dot)
        row.addWidget(self._title, 1)
        row.addWidget(self._meta)
        self.setVisible(False)

    def update_task(self, item: ParallelTaskItem | None) -> None:
        if item is None:
            self.setVisible(False)
            return
        self.setVisible(True)

        if item.is_running:
            dot_col = (
                config.COLORS["accent_codex"]
                if item.engine == "CODEX"
                else config.COLORS["accent_lavender"]
                if item.is_subagent
                else config.COLORS["accent_cyan"]
            )
            self._dot.setText("●")
            title_col = config.COLORS["text_primary"]
            meta_col = dot_col
        else:
            dot_col = config.COLORS["text_muted"]
            self._dot.setText("✓")
            title_col = config.COLORS["text_muted"]
            meta_col = config.COLORS["text_muted"]

        self._dot.setStyleSheet(f"color: {dot_col}; font-size: 9px;")

        prefix = "[Cx] " if item.engine == "CODEX" else "[子] " if item.is_subagent else ""
        label = prefix + item.title
        if len(label) > 20:
            label = label[:19] + "…"
        self._title.setText(label)
        self._title.setStyleSheet(
            f"color: {title_col}; font-size: 11px;"
            + (" font-weight: bold;" if item.is_running else "")
        )

        meta_str = f"{item.model_short} · {_fmt_age(item.age_sec, item.is_running)}"
        self._meta.setText(meta_str)
        self._meta.setStyleSheet(f"color: {meta_col}; font-size: 10px;")


class _QuotaRow(QWidget):
    """Single compact Gemini quota row (5h or weekly bar + reset countdown)."""

    def __init__(self, label: str, bar_color_hex: str, parent=None) -> None:
        super().__init__(parent)
        self._bar_color_hex = bar_color_hex
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 1, 0, 1)
        row.setSpacing(6)

        self._name = QLabel(label)
        self._name.setFixedWidth(72)
        self._name.setStyleSheet(f"color: {config.COLORS['text_muted']}; font-size: 11px;")

        self._bar = QProgressBar()
        self._bar.setRange(0, 100)
        self._bar.setTextVisible(False)
        self._bar.setFixedHeight(7)

        self._val = QLabel("--")
        self._val.setFixedWidth(104)
        self._val.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self._val.setStyleSheet(f"color: {config.COLORS['text_primary']}; font-size: 11px;")

        row.addWidget(self._name)
        row.addWidget(self._bar, 1)
        row.addWidget(self._val)

    def update_metric(self, pct: float | None, reset_iso: str | None) -> None:
        if pct is None:
            self._bar.setValue(0)
            self._val.setText("--")
            return
        val_int = int(round(max(0.0, min(100.0, pct))))
        self._bar.setValue(val_int)
        if pct < config.LOW_QUOTA_THRESHOLD_PCT:
            color = config.COLORS["status_error"]
        elif pct < 45.0:
            color = config.COLORS["status_warn"]
        else:
            color = self._bar_color_hex
        self._bar.setStyleSheet(
            f"QProgressBar {{ background: {config.COLORS['bg_subtle']}; border: none; border-radius: 3px; }}"
            f"QProgressBar::chunk {{ background: {color}; border-radius: 3px; }}"
        )
        reset = _fmt_reset_countdown(reset_iso)
        self._val.setText(f"{pct:.0f}% · {reset}" if reset else f"{pct:.0f}%")


class HoverPanel(QWidget):
    """Mini telemetry HUD expanded on hover or click."""

    hover_entered = Signal()
    hover_left = Signal()
    focus_ide_requested = Signal()
    ack_alerts_requested = Signal()
    pin_toggled = Signal(bool)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFixedWidth(308)

        self._pinned = False
        self._build_ui()

    @property
    def is_pinned(self) -> bool:
        return self._pinned

    def set_pinned(self, pinned: bool) -> None:
        self._pinned = pinned
        self._pin_btn.setText("已钉" if pinned else "钉住")
        border = config.COLORS["border_gold"] if pinned else config.COLORS["bg_subtle"]
        color = config.COLORS["border_gold"] if pinned else config.COLORS["text_muted"]
        self._pin_btn.setStyleSheet(
            f"QPushButton {{ background: {config.COLORS['bg_subtle']}; color: {color}; "
            f"border: 1px solid {border}; border-radius: 5px; padding: 2px 7px; font-size: 10px; }}"
            f"QPushButton:hover {{ color: {config.COLORS['text_primary']}; }}"
        )

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 11, 12, 11)
        root.setSpacing(7)

        # Header row: status badge + parallel summary + pin button
        hdr = QHBoxLayout()
        hdr.setSpacing(6)
        self._status_badge = QLabel("待命")
        self._status_badge.setStyleSheet(
            f"background: {config.COLORS['bg_subtle']}; color: {config.COLORS['accent_periwinkle']}; "
            "border-radius: 5px; padding: 2px 6px; font-size: 11px; font-weight: bold;"
        )
        self._summary_lbl = QLabel("并行任务监控")
        self._summary_lbl.setStyleSheet(
            f"color: {config.COLORS['text_primary']}; font-size: 12px; font-weight: bold;"
        )
        self._pin_btn = QPushButton("钉住")
        self._pin_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._pin_btn.clicked.connect(self._on_pin_clicked)
        self.set_pinned(False)

        hdr.addWidget(self._status_badge)
        hdr.addWidget(self._summary_lbl, 1)
        hdr.addWidget(self._pin_btn)
        root.addLayout(hdr)

        # ---- Section 1: Parallel Tasks Queue ----
        tasks_frame = QFrame()
        tasks_frame.setStyleSheet(
            f"QFrame {{ background: {config.COLORS['bg_subtle']}; border-radius: 7px; }}"
        )
        tf_lay = QVBoxLayout(tasks_frame)
        tf_lay.setContentsMargins(4, 5, 4, 5)
        tf_lay.setSpacing(1)

        self._empty_tasks_lbl = QLabel("暂无活跃或近期任务")
        self._empty_tasks_lbl.setStyleSheet(
            f"color: {config.COLORS['text_muted']}; font-size: 11px; padding: 3px 6px;"
        )
        tf_lay.addWidget(self._empty_tasks_lbl)

        self._task_rows: list[_TaskRow] = []
        for _ in range(config.MAX_PARALLEL_DISPLAY):
            tr = _TaskRow()
            self._task_rows.append(tr)
            tf_lay.addWidget(tr)
        root.addWidget(tasks_frame)

        # ---- Section 2: Gemini Remaining Quota (5h & Weekly only, no Codex) ----
        quota_hdr = QHBoxLayout()
        ql = QLabel("Gemini 剩余额度")
        ql.setStyleSheet(
            f"color: {config.COLORS['border_gold']}; font-size: 11px; font-weight: bold;"
        )
        self._detail_lbl = QLabel("")
        self._detail_lbl.setStyleSheet(f"color: {config.COLORS['accent_cyan']}; font-size: 10px;")
        quota_hdr.addWidget(ql)
        quota_hdr.addStretch(1)
        quota_hdr.addWidget(self._detail_lbl)
        root.addLayout(quota_hdr)

        self._gemini_5h_row = _QuotaRow("5h 额度", config.COLORS["accent_periwinkle"])
        self._gemini_week_row = _QuotaRow("周剩余额度", config.COLORS["accent_lavender"])
        root.addWidget(self._gemini_5h_row)
        root.addWidget(self._gemini_week_row)

        # ---- Section 3: Compact Main Session Perf Line ----
        div = QFrame()
        div.setFrameShape(QFrame.Shape.HLine)
        div.setStyleSheet(f"color: {config.COLORS['bg_subtle']};")
        root.addWidget(div)

        self._perf_lbl = QLabel("--")
        self._perf_lbl.setStyleSheet(f"color: {config.COLORS['text_muted']}; font-size: 10px;")
        root.addWidget(self._perf_lbl)

        # Alerts box (hidden when empty)
        self._alert_box = QFrame()
        self._alert_box.setStyleSheet(
            f"QFrame {{ background: #2D1829; border: 1px solid {config.COLORS['status_error']}; "
            "border-radius: 6px; }"
        )
        al_layout = QVBoxLayout(self._alert_box)
        al_layout.setContentsMargins(8, 6, 8, 6)
        al_layout.setSpacing(4)
        self._alert_text = QLabel()
        self._alert_text.setWordWrap(True)
        self._alert_text.setStyleSheet(
            f"color: {config.COLORS['accent_pink']}; font-size: 11px; border: none; background: transparent;"
        )
        ack_btn = QPushButton("标记全部已读")
        ack_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        ack_btn.setStyleSheet(
            f"QPushButton {{ background: {config.COLORS['status_error']}; color: #FFFFFF; "
            "border: none; border-radius: 4px; padding: 3px 8px; font-size: 10px; font-weight: bold; }"
            "QPushButton:hover { background: #F43F5E; }"
        )
        ack_btn.clicked.connect(self.ack_alerts_requested.emit)
        al_layout.addWidget(self._alert_text)
        al_layout.addWidget(ack_btn, alignment=Qt.AlignmentFlag.AlignRight)
        self._alert_box.setVisible(False)
        root.addWidget(self._alert_box)

        # Footer action bar
        footer = QHBoxLayout()
        footer.setSpacing(6)
        hint = QLabel("双击猫娘切回 IDE")
        hint.setStyleSheet(f"color: {config.COLORS['text_muted']}; font-size: 10px;")
        focus_btn = QPushButton("切回 Antigravity")
        focus_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        focus_btn.setStyleSheet(
            f"QPushButton {{ background: {config.COLORS['bg_subtle']}; color: {config.COLORS['accent_periwinkle']}; "
            f"border: 1px solid {config.COLORS['border_primary']}; border-radius: 5px; padding: 3px 9px; font-size: 10px; }}"
            f"QPushButton:hover {{ background: #312C5B; color: {config.COLORS['text_primary']}; }}"
        )
        focus_btn.clicked.connect(self.focus_ide_requested.emit)
        footer.addWidget(hint)
        footer.addStretch(1)
        footer.addWidget(focus_btn)
        root.addLayout(footer)

    def _on_pin_clicked(self) -> None:
        self.set_pinned(not self._pinned)
        self.pin_toggled.emit(self._pinned)

    def update_view_model(self, vm: PetViewModel) -> None:
        t = vm.telemetry
        state_colors = {
            "thinking": config.COLORS["accent_cyan"],
            "tool_running": config.COLORS["accent_periwinkle"],
            "done": config.COLORS["border_gold"],
            "alert": config.COLORS["status_error"],
            "sleeping": config.COLORS["text_muted"],
            "idle": config.COLORS["accent_lavender"],
        }
        sc = state_colors.get(vm.state.value, config.COLORS["accent_periwinkle"])
        self._status_badge.setText(vm.status_short)
        self._status_badge.setStyleSheet(
            f"background: {config.COLORS['bg_subtle']}; color: {sc}; "
            f"border: 1px solid {sc}; border-radius: 5px; padding: 1px 6px; font-size: 11px; font-weight: bold;"
        )
        self._summary_lbl.setText(vm.parallel_summary)

        # Parallel tasks list
        tasks = t.parallel_tasks
        self._empty_tasks_lbl.setVisible(len(tasks) == 0)
        for idx, row in enumerate(self._task_rows):
            row.update_task(tasks[idx] if idx < len(tasks) else None)

        # Current tool detail on quota header right
        detail = vm.status_detail
        if len(detail) > 22:
            detail = detail[:21] + "…"
        self._detail_lbl.setText(detail)

        # Gemini-only quota rows (5h + weekly)
        g_pool = t.quotas.get("gemini")
        self._gemini_5h_row.update_metric(
            g_pool.five_hour_pct if g_pool else None,
            g_pool.five_hour_reset if g_pool else None,
        )
        self._gemini_week_row.update_metric(
            g_pool.weekly_pct if g_pool else None,
            g_pool.weekly_reset if g_pool else None,
        )

        # Single-line main session performance readout
        tps = t.streaming_tps if t.streaming_tps > 0 else t.effective_tps
        ctx_pct = int(round(t.context_used * 100 / t.max_context)) if t.max_context > 0 else 0
        perf_parts = []
        if tps > 0:
            perf_parts.append(f"{tps:.0f} t/s")
        if t.ttft_sec > 0:
            perf_parts.append(f"TTFT {t.ttft_sec:.1f}s")
        if t.cache_hit_rate > 0:
            perf_parts.append(f"缓存 {t.cache_hit_rate:.0f}%")
        if t.max_context > 0:
            perf_parts.append(f"上下文 {_fmt_tokens(t.context_used)} ({ctx_pct}%)")
        self._perf_lbl.setText(" · ".join(perf_parts) if perf_parts else "主会话暂无性能数据")

        if vm.unread_alerts:
            lines = [f"• {a.title}" for a in vm.unread_alerts[:3]]
            self._alert_text.setText("\n".join(lines))
            self._alert_box.setVisible(True)
        else:
            self._alert_box.setVisible(False)

        self.adjustSize()

    def position_beside(self, anchor_rect: QRect) -> None:
        screen = QApplication.screenAt(anchor_rect.center()) or QApplication.primaryScreen()
        avail = screen.availableGeometry() if screen else QRect(0, 0, 1920, 1080)

        w, h = self.width(), self.height()
        if anchor_rect.center().x() > avail.center().x():
            x = anchor_rect.left() - w - 8
            if x < avail.left() + 8:
                x = anchor_rect.right() + 8
        else:
            x = anchor_rect.right() + 8
            if x + w > avail.right() - 8:
                x = anchor_rect.left() - w - 8

        y = anchor_rect.bottom() - h
        y = max(avail.top() + 8, min(y, avail.bottom() - h - 8))
        self.move(QPoint(x, y))

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        box = QRect(1, 1, self.width() - 2, self.height() - 2)
        bg = QColor(config.COLORS["bg_card"])
        bg.setAlpha(244)
        painter.setBrush(bg)
        border_col = QColor(
            config.COLORS["border_gold"] if self._pinned else config.COLORS["border_primary"]
        )
        painter.setPen(QPen(border_col, 1.6))
        path = QPainterPath()
        path.addRoundedRect(box, 10, 10)
        painter.drawPath(path)

    def enterEvent(self, event) -> None:
        self.hover_entered.emit()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self.hover_left.emit()
        super().leaveEvent(event)
