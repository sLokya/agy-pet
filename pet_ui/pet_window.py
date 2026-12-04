"""Thin frameless transparent desktop pet with elastic click response, autonomous idle behaviors, and bare micro-bar."""

from __future__ import annotations

import math
import time

from PySide6.QtCore import QPoint, QRect, QSize, QTimer, Qt, Signal
from PySide6.QtGui import QColor, QMouseEvent, QPainter, QPixmap, QTransform
from PySide6.QtWidgets import QApplication, QWidget

import config
from pet_core import PetState, PetViewModel, SkinPack
from pet_ui.fx_renderer import (
    compute_dock_rect,
    paint_alert_badge,
    paint_done_sparkles,
    paint_floating_caption,
    paint_parallel_wisps,
    paint_particles,
    paint_pixel_star,
    paint_sleeping_zzz,
    paint_thinking_orbit,
    paint_ultra_slim_dock,
)
from pet_ui.idle_director import IdleDecision, IdleDirector
from pet_ui.interaction_engine import InteractionEngine
from pet_ui.motion_sequencer import MotionFrame, MotionSequencer, Posture, target_posture_for


class PetWindow(QWidget):
    """Transparent always-on-top pixel catgirl with instant reactions, idle strolls, and bare micro-bar."""

    dock_hover_entered = Signal()
    body_hover_entered = Signal()
    hover_left = Signal()
    dock_clicked = Signal()
    alert_badge_clicked = Signal()
    body_interacted = Signal()
    wake_requested = Signal()
    double_clicked = Signal()
    context_menu_requested = Signal(QPoint)
    position_changed = Signal(int, int)
    moved_live = Signal()

    def __init__(
        self,
        skin: SkinPack,
        always_on_top: bool = True,
        locked: bool = False,
        dnd: bool = False,
        allow_wander: bool = True,
    ) -> None:
        super().__init__()
        self._locked = locked
        self._dnd = dnd
        self._allow_wander = allow_wander
        self._always_on_top = always_on_top
        self._vm = PetViewModel()
        self._frame_pixmaps: dict[PetState, list[QPixmap]] = {}
        self._reaction_pixmaps: dict[str, QPixmap] = {}
        self._idle_action_pixmaps: dict[str, list[tuple[QPixmap, QPixmap]]] = {}  # list of (normal, flipped_x)
        self._transition_pixmaps: dict[str, QPixmap] = {}
        self._frame_intervals_ms: dict[PetState, int] = {}

        self._engine = InteractionEngine()
        self._idle_director = IdleDirector()
        self._idle_decision = IdleDecision()
        self._motion = MotionSequencer(Posture.SITTING)
        self._motion_frame = MotionFrame()

        self._dragging = False
        self._drag_moved = False
        self._is_hovered = False
        self._hover_zone = "none"
        self._drag_offset = QPoint()
        self._press_global = QPoint()
        self._last_drag_x = 0
        self._drag_vx = 0.0
        self._t0 = time.monotonic()

        self._apply_window_flags(always_on_top, show_after=False)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMouseTracking(True)
        self.setWindowTitle(config.APP_NAME)

        total_w = config.SPRITE_CANVAS_SIZE + config.WINDOW_PADDING * 2 + 16
        total_h = (
            config.TOP_FX_HEADROOM
            + config.SPRITE_CANVAS_SIZE
            + 9
            + config.WINDOW_PADDING * 2
            + 2
        )
        self.setFixedSize(QSize(total_w, total_h))

        self.set_skin(skin)

        self._anim_timer = QTimer(self)
        self._anim_timer.timeout.connect(self._on_anim_tick)
        self._anim_timer.start(config.ANIMATION_TICK_MS)

    def _on_anim_tick(self) -> None:
        now_t = time.monotonic()
        if not self._dragging and abs(self._drag_vx) > 0.05:
            self._drag_vx *= 0.72
        elif not self._dragging:
            self._drag_vx = 0.0

        has_reaction = (
            self._engine.active_reaction_key(now_t) is not None
            or self._engine.pose_override(now_t) is not None
        )

        # Tick autonomous IDLE routines when peaceful & resting
        can_idle_act = (
            self._vm.state == PetState.IDLE
            and not self._dragging
            and not self._is_hovered
            and not has_reaction
        )
        screen = QApplication.screenAt(self.geometry().center()) or QApplication.primaryScreen()
        if screen:
            avail = screen.availableGeometry()
            min_x, max_x = avail.left(), avail.right() - self.width()
        else:
            min_x, max_x = 0, 1920 - self.width()

        self._idle_decision = self._idle_director.tick(
            now_t=now_t,
            can_act=can_idle_act,
            allow_walk=self._allow_wander and not self._locked,
            transition_busy=self._motion.is_transitioning,
            cur_x=self.x(),
            min_x=min_x,
            max_x=max_x,
            available_keys=set(self._idle_action_pixmaps.keys()),
        )

        # Advance posture transition sequencer (paused while a bespoke click reaction is displaying)
        if not has_reaction:
            desired_posture = target_posture_for(
                self._vm.state,
                idle_standing=self._idle_decision.is_standing,
            )
            avail_trans = set(self._transition_pixmaps.keys())
            if "stand" in self._idle_action_pixmaps:
                avail_trans.add("stand")
            urgent = self._vm.state in (PetState.ALERT, PetState.DONE)
            self._motion.request_posture(desired_posture, now_t, avail_trans, urgent=urgent)
            self._motion_frame = self._motion.tick(now_t)
        else:
            self._motion_frame = MotionFrame(posture=self._motion.current_posture)

        if self._idle_decision.move_dx != 0 and not self._motion_frame.is_transitioning:
            self.move(self.x() + self._idle_decision.move_dx, self.y())
            self.moved_live.emit()

        self.update()

    def _apply_window_flags(self, always_on_top: bool, show_after: bool = True) -> None:
        flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool
        if always_on_top:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        pos = self.pos()
        was_visible = self.isVisible()
        self.setWindowFlags(flags)
        if show_after and was_visible:
            self.move(pos)
            self.show()

    def set_always_on_top(self, enabled: bool) -> None:
        self._always_on_top = enabled
        self._apply_window_flags(enabled, show_after=True)

    def set_locked(self, locked: bool) -> None:
        self._locked = locked
        if locked:
            self._idle_director.interrupt()

    def set_dnd(self, dnd: bool) -> None:
        self._dnd = dnd

    def set_allow_wander(self, enabled: bool) -> None:
        self._allow_wander = enabled
        if not enabled:
            self._idle_director.interrupt()

    def set_skin(self, skin: SkinPack) -> None:
        self._frame_pixmaps.clear()
        self._reaction_pixmaps.clear()
        self._idle_action_pixmaps.clear()
        self._transition_pixmaps.clear()
        self._frame_intervals_ms = dict(skin.frame_intervals_ms)
        size = config.SPRITE_CANVAS_SIZE
        flip_xf = QTransform().scale(-1, 1)

        for state, paths in skin.sprite_frames.items():
            frames: list[QPixmap] = []
            for path in paths:
                pm = QPixmap(str(path))
                if not pm.isNull():
                    frames.append(
                        pm.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.FastTransformation)
                    )
            if frames:
                self._frame_pixmaps[state] = frames

        for rkey, rpath in skin.reactions.items():
            pm = QPixmap(str(rpath))
            if not pm.isNull():
                self._reaction_pixmaps[rkey] = pm.scaled(
                    size, size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.FastTransformation
                )

        idle_frame_map = skin.idle_action_frames or {k: [p] for k, p in skin.idle_actions.items()}
        for ikey, ipaths in idle_frame_map.items():
            pairs: list[tuple[QPixmap, QPixmap]] = []
            for ipath in ipaths:
                pm = QPixmap(str(ipath))
                if not pm.isNull():
                    scaled = pm.scaled(
                        size, size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.FastTransformation
                    )
                    pairs.append((scaled, scaled.transformed(flip_xf)))
            if pairs:
                self._idle_action_pixmaps[ikey] = pairs

        for tkey, tpath in skin.transitions.items():
            pm = QPixmap(str(tpath))
            if not pm.isNull():
                self._transition_pixmaps[tkey] = pm.scaled(
                    size, size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.FastTransformation
                )

        self.update()

    def update_view_model(self, vm: PetViewModel) -> None:
        if vm.state != PetState.IDLE:
            self._idle_director.interrupt()
        self._vm = vm
        self.update()

    def place_default_bottom_right(self) -> None:
        screen = QApplication.primaryScreen()
        if not screen:
            return
        avail = screen.availableGeometry()
        x = avail.right() - self.width() - 24
        y = avail.bottom() - self.height() - 18
        self.move(x, y)
        self._idle_director.set_home_x(x)

    def clamp_to_visible_screen(self) -> None:
        screen = QApplication.screenAt(self.geometry().center()) or QApplication.primaryScreen()
        if not screen:
            return
        avail = screen.availableGeometry()
        x = max(avail.left(), min(self.x(), avail.right() - self.width()))
        y = max(avail.top(), min(self.y(), avail.bottom() - self.height()))
        self.move(x, y)
        self._idle_director.set_home_x(x)

    def _sprite_origin(self) -> tuple[int, int]:
        sx = (self.width() - config.SPRITE_CANVAS_SIZE) // 2
        sy = config.WINDOW_PADDING + config.TOP_FX_HEADROOM
        return sx, sy

    def _dock_rect(self) -> QRect:
        return compute_dock_rect(self.width(), self.height(), self._vm.parallel_dots)

    def _alert_badge_rect(self) -> QRect | None:
        if not self._vm.unread_alerts:
            return None
        sx, sy = self._sprite_origin()
        return QRect(sx + config.SPRITE_CANVAS_SIZE - 20, sy + 6, 18, 18)

    def _select_sprite_frame(self, now_t: float, elapsed: float) -> QPixmap | None:
        # 1. Bespoke multi-stage click reaction sprite (instant tactile feedback)
        rkey = self._engine.active_reaction_key(now_t)
        if rkey is not None and rkey in self._reaction_pixmaps:
            return self._reaction_pixmaps[rkey]

        # 2. Secondary reaction pose override (e.g. wink DONE on hairclip)
        override_state = self._engine.pose_override(now_t)
        if override_state is not None:
            frames = self._frame_pixmaps.get(override_state) or self._frame_pixmaps.get(PetState.IDLE)
            if frames:
                idx = int((elapsed * 1000.0) // 175) % len(frames)
                return frames[idx]

        # 3. Choreographed posture transition beat (stand_up / summon_kb / drowsy / stand)
        tkey = self._motion_frame.transition_key
        if tkey is not None:
            if tkey in self._transition_pixmaps:
                return self._transition_pixmaps[tkey]
            if tkey in self._idle_action_pixmaps:
                return self._idle_action_pixmaps[tkey][0][0]

        # 4. Autonomous IDLE standing routine sprite (4-frame side walk / look / stretch / play_star / ponder / stand)
        if self._vm.state == PetState.IDLE and self._idle_decision.action_key is not None:
            pairs = self._idle_action_pixmaps.get(self._idle_decision.action_key)
            if pairs:
                idx = 0 if len(pairs) == 1 else int((elapsed * 1000.0) // 225) % len(pairs)
                pair = pairs[idx]
                return pair[1] if self._idle_decision.flip_x else pair[0]

        # 5. Standard telemetry state animation frames (IDLE = permanent seated rest; THINKING = gentle keyboard)
        display_state = self._vm.state
        frames = self._frame_pixmaps.get(display_state) or self._frame_pixmaps.get(PetState.IDLE)
        if not frames:
            return None
        if len(frames) == 1:
            return frames[0]

        interval_ms = max(60, self._frame_intervals_ms.get(display_state, 165))
        if display_state == PetState.TOOL_RUNNING:
            if self._engine.is_turbo(now_t):
                interval_ms = 80
            elif self._vm.running_total >= 2 or self._vm.telemetry.streaming_tps >= 80.0:
                interval_ms = 110

        idx = int((elapsed * 1000.0) // interval_ms) % len(frames)
        return frames[idx]

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)

        now_t = time.monotonic()
        elapsed = now_t - self._t0
        sprite = self._select_sprite_frame(now_t, elapsed)

        sx, sy = self._sprite_origin()
        cx = self.width() / 2.0
        bottom_y = float(sy + config.SPRITE_CANVAS_SIZE - 4)

        scale_x, scale_y = self._engine.squash_scale(now_t)
        scale_x *= self._motion_frame.extra_scale_x
        scale_y *= self._idle_decision.extra_scale_y * self._motion_frame.extra_scale_y
        jump_y = (
            self._engine.jump_offset_y(now_t)
            + self._idle_decision.extra_offset_y
            + self._motion_frame.extra_offset_y
        )
        tilt_deg = self._engine.tilt_angle_deg(now_t, self._drag_vx)
        shake_x = self._engine.shake_offset_x(now_t)

        if sprite and not sprite.isNull():
            painter.save()
            painter.translate(cx + shake_x, bottom_y + jump_y)
            if abs(tilt_deg) > 0.1:
                painter.rotate(tilt_deg)
            if abs(scale_x - 1.0) > 0.002 or abs(scale_y - 1.0) > 0.002:
                painter.scale(scale_x, scale_y)
            painter.translate(-cx, -bottom_y)
            painter.drawPixmap(sx, sy, sprite)
            painter.restore()

        icx = self.width() // 2
        if self._vm.state == PetState.THINKING and not self._motion_frame.is_transitioning:
            paint_thinking_orbit(
                painter, icx, sy - 6, elapsed, spin_boosted=self._engine.is_spin_boosted(now_t)
            )
        elif self._vm.state == PetState.SLEEPING and not self._motion_frame.is_transitioning:
            paint_sleeping_zzz(painter, icx + 22, sy + 12, elapsed)
        elif self._vm.state == PetState.DONE:
            paint_done_sparkles(painter, icx, sy + 14, elapsed)
        elif self._idle_decision.play_star_fx and not self._motion_frame.is_transitioning:
            # Extra twinkling pixel star bouncing gently near her paws while playing
            bob_y = int(round(math.sin(elapsed * 6.5) * 5.0))
            col = QColor(config.COLORS["border_gold"] if int(elapsed * 4) % 2 == 0 else config.COLORS["accent_cyan"])
            paint_pixel_star(painter, sx + 104, sy + 56 + bob_y, 4, col)

        if self._vm.running_total >= 2 and self._vm.state in (
            PetState.TOOL_RUNNING,
            PetState.THINKING,
        ):
            paint_parallel_wisps(painter, icx, sy + 64, self._vm.parallel_dots, elapsed)

        if self._is_hovered:
            pulse = (math.sin(elapsed * 7.0) + 1.0) * 0.5
            col = QColor(config.COLORS["accent_pink"])
            col.setAlpha(int(120 + 135 * pulse))
            paint_pixel_star(painter, sx + 98, sy + 20, 3 if pulse > 0.5 else 2, col)

        badge_rect = self._alert_badge_rect()
        if badge_rect is not None:
            paint_alert_badge(painter, badge_rect, elapsed)

        paint_particles(painter, self._engine.active_particles(now_t))
        paint_floating_caption(painter, icx, sy - 16, self._engine.active_caption(now_t))

        paint_ultra_slim_dock(painter, self._dock_rect(), self._vm, elapsed)

    def _update_hover_zone(self, local_pos: QPoint) -> None:
        dock_r = self._dock_rect()
        on_dock = dock_r.adjusted(-4, -4, 4, 4).contains(local_pos)
        new_zone = "dock" if on_dock else "body"
        if new_zone != self._hover_zone:
            self._hover_zone = new_zone
            if new_zone == "dock":
                self.dock_hover_entered.emit()
            else:
                self.body_hover_entered.emit()

    def _dispatch_click(self, pt: QPoint) -> None:
        self._idle_director.interrupt()
        sx, sy = self._sprite_origin()
        is_seated = (
            self._motion_frame.posture == Posture.SITTING
            and not self._motion_frame.is_transitioning
        )
        zone = self._engine.hit_test(
            pt.x(),
            pt.y(),
            self._vm.state,
            sx,
            sy,
            self._dock_rect(),
            self._alert_badge_rect(),
            is_seated=is_seated,
        )
        res = self._engine.handle_click(
            zone, pt.x(), pt.y(), self._vm.state, dnd=self._dnd
        )
        if res.open_panel_pin:
            self.dock_clicked.emit()
        elif res.open_alert_panel:
            self.alert_badge_clicked.emit()
        else:
            # Match post-reaction posture so she smoothly sits back down or resumes work afterward
            if zone in ("head", "body", "clip"):
                self._motion.snap_posture(Posture.STANDING)
            elif zone == "tail":
                # Stage 2 of tail reaction (tail_1) ends seated hugging her tail
                self._motion.snap_posture(Posture.SITTING)
            self.body_interacted.emit()
            if res.wake_requested:
                self._motion.snap_posture(Posture.STANDING)
                self.wake_requested.emit()
        self.update()

    def enterEvent(self, event) -> None:
        self._is_hovered = True
        self._idle_director.interrupt()
        self._hover_zone = "none"
        pos = event.position().toPoint() if hasattr(event, "position") else QPoint(0, 0)
        self._update_hover_zone(pos)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._is_hovered = False
        self._hover_zone = "none"
        self.hover_left.emit()
        super().leaveEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._idle_director.interrupt()
            self._press_global = event.globalPosition().toPoint()
            self._last_drag_x = self._press_global.x()
            self._drag_offset = self._press_global - self.frameGeometry().topLeft()
            self._dragging = not self._locked
            self._drag_moved = False
            self._engine.trigger_press_squish()
            self.update()
            event.accept()
            return
        if event.button() == Qt.MouseButton.RightButton:
            self._idle_director.interrupt()
            self.context_menu_requested.emit(event.globalPosition().toPoint())
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._dragging and (event.buttons() & Qt.MouseButton.LeftButton):
            cur = event.globalPosition().toPoint()
            if (cur - self._press_global).manhattanLength() > 4:
                self._drag_moved = True
            dx = cur.x() - self._last_drag_x
            self._last_drag_x = cur.x()
            self._drag_vx = self._drag_vx * 0.55 + dx * 0.45
            new_pos = self._snap_to_screen_edges(cur - self._drag_offset)
            self.move(new_pos)
            self.moved_live.emit()
            event.accept()
            return
        if self._is_hovered:
            self._update_hover_zone(event.position().toPoint())
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            was_moved = self._drag_moved
            self._dragging = False
            self._drag_moved = False
            if was_moved:
                self._idle_director.set_home_x(self.x())
                self._engine.trigger_landing_squish()
                self.position_changed.emit(self.x(), self.y())
            else:
                self._dispatch_click(event.position().toPoint())
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._dragging = False
            self.double_clicked.emit()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def _snap_to_screen_edges(self, pos: QPoint) -> QPoint:
        screen = QApplication.screenAt(pos + QPoint(self.width() // 2, self.height() // 2))
        if not screen:
            screen = QApplication.primaryScreen()
        if not screen:
            return pos
        avail = screen.availableGeometry()
        snap = config.EDGE_SNAP_DISTANCE
        x, y = pos.x(), pos.y()
        if abs(x - avail.left()) <= snap:
            x = avail.left()
        elif abs((x + self.width()) - avail.right()) <= snap:
            x = avail.right() - self.width()
        if abs(y - avail.top()) <= snap:
            y = avail.top()
        elif abs((y + self.height()) - avail.bottom()) <= snap:
            y = avail.bottom() - self.height()
        return QPoint(x, y)
