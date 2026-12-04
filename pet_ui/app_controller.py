"""Thin UI orchestrator wiring pet_core, worker, pet window, hover HUD, bubble, and tray."""

from __future__ import annotations

from PySide6.QtCore import QObject, QTimer
from PySide6.QtWidgets import QApplication

import config
from pet_core import (
    PetPrefs,
    PetState,
    PetViewModel,
    focus_antigravity_window,
    is_pid_alive,
    list_available_skins,
    load_prefs,
    load_skin_pack,
    save_prefs,
)
from pet_ui.bubble_widget import BubbleWidget
from pet_ui.hover_panel import HoverPanel
from pet_ui.pet_window import PetWindow
from pet_ui.telemetry_worker import TelemetryWorker
from pet_ui.tray_controller import TrayController


class AgyPetController(QObject):
    """Single-point orchestrator connecting orthogonal UI components."""

    def __init__(self, watch_pid: int | None = None, parent=None) -> None:
        super().__init__(parent)
        self._watch_pid = watch_pid
        self._prefs: PetPrefs = load_prefs()
        self._latest_vm = PetViewModel()
        self._last_shown_completion_id = ""
        self._last_shown_alert_sig = ""
        self._hovering_pet = False
        self._hovering_panel = False

        skin = load_skin_pack(self._prefs.skin)
        if skin is None:
            available = list_available_skins()
            if not available:
                raise RuntimeError(f"No valid skin packs found in {config.SKINS_DIR}")
            skin = available[0]
            self._prefs.skin = skin.skin_id

        self._pet = PetWindow(
            skin=skin,
            always_on_top=self._prefs.always_on_top,
            locked=self._prefs.locked,
            dnd=self._prefs.dnd,
            allow_wander=self._prefs.allow_wander,
        )
        if self._prefs.x is not None and self._prefs.y is not None:
            self._pet.move(self._prefs.x, self._prefs.y)
            self._pet.clamp_to_visible_screen()
        else:
            self._pet.place_default_bottom_right()

        self._panel = HoverPanel()
        self._bubble = BubbleWidget()
        self._tray = TrayController(self._prefs, skin, self)
        self._worker = TelemetryWorker(self)

        # Delayed hover open for body (500ms); instant open for bottom micro-dock (0ms)
        self._hover_open_timer = QTimer(self)
        self._hover_open_timer.setSingleShot(True)
        self._hover_open_timer.timeout.connect(self._on_delayed_hover_open)

        self._hover_close_timer = QTimer(self)
        self._hover_close_timer.setSingleShot(True)
        self._hover_close_timer.timeout.connect(self._maybe_hide_panel)

        self._parent_timer = QTimer(self)
        self._parent_timer.timeout.connect(self._check_parent_alive)

        self._wire_signals()

    def start(self) -> None:
        self._pet.show()
        self._tray.set_pet_visible_state(True)
        self._worker.start()
        if self._watch_pid:
            self._parent_timer.start(config.PARENT_CHECK_MS)

    def reveal_pet(self) -> None:
        if not self._pet.isVisible():
            self._pet.show()
            self._tray.set_pet_visible_state(True)
        self._pet.raise_()

    def set_watch_pid(self, pid: int) -> None:
        """Attach or update the Antigravity sidecar PID to follow on exit."""
        if pid <= 0:
            return
        self._watch_pid = pid
        if not self._parent_timer.isActive():
            self._parent_timer.start(config.PARENT_CHECK_MS)

    def shutdown(self) -> None:
        self._parent_timer.stop()
        self._hover_open_timer.stop()
        self._hover_close_timer.stop()
        self._worker.stop()
        self._worker.wait(1500)
        self._bubble.hide()
        self._panel.hide()
        self._pet.hide()
        self._tray.hide_tray()
        save_prefs(self._prefs)
        QApplication.quit()

    def _wire_signals(self) -> None:
        self._worker.view_model_ready.connect(self._on_view_model)

        self._pet.dock_hover_entered.connect(self._on_dock_hover_enter)
        self._pet.body_hover_entered.connect(self._on_body_hover_enter)
        self._pet.hover_left.connect(self._on_pet_hover_leave)
        self._pet.dock_clicked.connect(self._on_dock_clicked)
        self._pet.alert_badge_clicked.connect(self._on_alert_badge_clicked)
        self._pet.body_interacted.connect(self._on_body_interacted)
        self._pet.wake_requested.connect(self._worker.wake_up)
        self._pet.double_clicked.connect(self._on_focus_ide)
        self._pet.context_menu_requested.connect(self._tray.popup_at)
        self._pet.position_changed.connect(self._on_position_saved)
        self._pet.moved_live.connect(self._reposition_overlays)

        self._panel.hover_entered.connect(self._on_panel_hover_enter)
        self._panel.hover_left.connect(self._on_panel_hover_leave)
        self._panel.focus_ide_requested.connect(self._on_focus_ide)
        self._panel.ack_alerts_requested.connect(self._on_ack_alerts)

        self._bubble.clicked.connect(self._on_bubble_clicked)

        self._tray.toggle_visible_requested.connect(self._on_toggle_visible)
        self._tray.focus_ide_requested.connect(self._on_focus_ide)
        self._tray.always_on_top_toggled.connect(self._on_always_on_top)
        self._tray.locked_toggled.connect(self._on_locked)
        self._tray.allow_wander_toggled.connect(self._on_allow_wander)
        self._tray.dnd_toggled.connect(self._on_dnd)
        self._tray.follow_exit_toggled.connect(self._on_follow_exit)
        self._tray.bubble_dismiss_changed.connect(self._on_bubble_dismiss_changed)
        self._tray.preview_state_selected.connect(self._on_preview_state_selected)
        self._tray.skin_selected.connect(self._on_skin_selected)
        self._tray.ack_alerts_requested.connect(self._on_ack_alerts)
        self._tray.quit_requested.connect(self.shutdown)

    def _on_view_model(self, vm: PetViewModel) -> None:
        self._latest_vm = vm
        self._pet.update_view_model(vm)
        self._panel.update_view_model(vm)
        self._tray.set_unread_alerts_count(len(vm.unread_alerts))
        self._tray.set_tooltip_summary(
            f"{vm.parallel_summary} | {vm.pill_quota_text}"
        )

        if self._panel.isVisible():
            self._panel.position_beside(self._pet.geometry())

        if not self._pet.isVisible() or self._prefs.dnd:
            return

        comp = vm.active_completion
        if comp is not None and comp.event_id != self._last_shown_completion_id:
            self._last_shown_completion_id = comp.event_id
            hide_sec = self._prefs.bubble_auto_hide_sec
            hint = "（点击关闭）" if hide_sec == 0 else ""
            self._bubble.show_message(
                kind="completion",
                title="✨ 任务完成！",
                body=comp.summary_text + hint,
                anchor_rect=self._pet.geometry(),
                auto_hide_sec=float(hide_sec) if hide_sec > 0 else None,
            )
            return

        if vm.unread_alerts:
            sig = "|".join(a.alert_id for a in vm.unread_alerts)
            if sig != self._last_shown_alert_sig:
                self._last_shown_alert_sig = sig
                first = vm.unread_alerts[0]
                hide_sec = self._prefs.bubble_auto_hide_sec
                self._bubble.show_message(
                    kind="alert",
                    title=f"⚠ {first.title}",
                    body=first.detail + "（点击已读）",
                    anchor_rect=self._pet.geometry(),
                    auto_hide_sec=float(hide_sec) if hide_sec > 0 else None,
                )
        else:
            self._last_shown_alert_sig = ""

    def _on_dock_hover_enter(self) -> None:
        self._hovering_pet = True
        self._hover_close_timer.stop()
        self._hover_open_timer.stop()
        self._show_panel()

    def _on_body_hover_enter(self) -> None:
        self._hovering_pet = True
        self._hover_close_timer.stop()
        if not self._panel.isVisible():
            self._hover_open_timer.start(config.HOVER_OPEN_BODY_DELAY_MS)

    def _on_delayed_hover_open(self) -> None:
        if self._hovering_pet:
            self._show_panel()

    def _on_body_interacted(self) -> None:
        # Cancel pending body-hover panel open so casual head-pats never flash the HUD
        self._hover_open_timer.stop()

    def _on_pet_hover_leave(self) -> None:
        self._hovering_pet = False
        self._hover_open_timer.stop()
        if not self._panel.is_pinned:
            self._hover_close_timer.start(config.HOVER_CLOSE_DELAY_MS)

    def _on_panel_hover_enter(self) -> None:
        self._hovering_panel = True
        self._hover_close_timer.stop()

    def _on_panel_hover_leave(self) -> None:
        self._hovering_panel = False
        if not self._panel.is_pinned:
            self._hover_close_timer.start(config.HOVER_CLOSE_DELAY_MS)

    def _maybe_hide_panel(self) -> None:
        if not self._hovering_pet and not self._hovering_panel and not self._panel.is_pinned:
            self._panel.hide()

    def _show_panel(self) -> None:
        self._panel.update_view_model(self._latest_vm)
        self._panel.position_beside(self._pet.geometry())
        self._panel.show()

    def _on_dock_clicked(self) -> None:
        self._hover_open_timer.stop()
        if self._panel.isVisible() and self._panel.is_pinned:
            self._panel.set_pinned(False)
            self._panel.hide()
        else:
            self._panel.set_pinned(True)
            self._show_panel()

    def _on_alert_badge_clicked(self) -> None:
        self._hover_open_timer.stop()
        self._panel.set_pinned(True)
        self._show_panel()

    def _on_focus_ide(self) -> None:
        self._hover_open_timer.stop()
        focus_antigravity_window()

    def _on_bubble_clicked(self, kind: str) -> None:
        if kind == "alert":
            self._on_ack_alerts()
        else:
            self._worker.clear_completion()

    def _on_ack_alerts(self) -> None:
        ids = [a.alert_id for a in self._latest_vm.unread_alerts]
        if ids:
            self._worker.acknowledge_alerts(ids)

    def _on_position_saved(self, x: int, y: int) -> None:
        self._prefs.x = x
        self._prefs.y = y
        save_prefs(self._prefs)

    def _reposition_overlays(self) -> None:
        if self._panel.isVisible():
            self._panel.position_beside(self._pet.geometry())
        if self._bubble.isVisible():
            self._bubble.reposition(self._pet.geometry())

    def _on_toggle_visible(self) -> None:
        if self._pet.isVisible():
            self._pet.hide()
            self._panel.hide()
            self._bubble.hide()
            self._tray.set_pet_visible_state(False)
        else:
            self._pet.show()
            self._pet.raise_()
            self._tray.set_pet_visible_state(True)

    def _on_always_on_top(self, enabled: bool) -> None:
        self._prefs.always_on_top = enabled
        self._pet.set_always_on_top(enabled)
        save_prefs(self._prefs)

    def _on_locked(self, locked: bool) -> None:
        self._prefs.locked = locked
        self._pet.set_locked(locked)
        save_prefs(self._prefs)

    def _on_allow_wander(self, enabled: bool) -> None:
        self._prefs.allow_wander = enabled
        self._pet.set_allow_wander(enabled)
        save_prefs(self._prefs)

    def _on_dnd(self, dnd: bool) -> None:
        self._prefs.dnd = dnd
        self._pet.set_dnd(dnd)
        if dnd:
            self._bubble.hide()
        save_prefs(self._prefs)

    def _on_follow_exit(self, enabled: bool) -> None:
        self._prefs.follow_antigravity_exit = enabled
        save_prefs(self._prefs)

    def _on_bubble_dismiss_changed(self, sec: int) -> None:
        self._prefs.bubble_auto_hide_sec = sec
        save_prefs(self._prefs)

    def _on_preview_state_selected(self, state: PetState | None) -> None:
        self._worker.set_preview_state(state)

    def _on_skin_selected(self, skin_id: str) -> None:
        pack = load_skin_pack(skin_id)
        if pack is None:
            return
        self._prefs.skin = pack.skin_id
        self._pet.set_skin(pack)
        self._tray.update_skin_icon(pack)
        save_prefs(self._prefs)

    def _check_parent_alive(self) -> None:
        if self._watch_pid and self._prefs.follow_antigravity_exit:
            if not is_pid_alive(self._watch_pid):
                self.shutdown()
