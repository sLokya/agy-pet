"""System tray icon and shared right-click context menu."""

from __future__ import annotations

from PySide6.QtCore import QObject, QPoint, Signal
from PySide6.QtGui import QAction, QActionGroup, QIcon, QPixmap
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

import config
from pet_core import PetPrefs, PetState, SkinPack, list_available_skins


class TrayController(QObject):
    """Manages Windows system tray icon and shared context menu actions."""

    toggle_visible_requested = Signal()
    focus_ide_requested = Signal()
    always_on_top_toggled = Signal(bool)
    locked_toggled = Signal(bool)
    allow_wander_toggled = Signal(bool)
    dnd_toggled = Signal(bool)
    follow_exit_toggled = Signal(bool)
    bubble_dismiss_changed = Signal(int)
    preview_state_selected = Signal(object)  # PetState | None
    skin_selected = Signal(str)
    ack_alerts_requested = Signal()
    quit_requested = Signal()

    def __init__(self, prefs: PetPrefs, skin: SkinPack, parent=None) -> None:
        super().__init__(parent)
        self._prefs = prefs
        self._menu = QMenu()
        self._skin_menu: QMenu | None = None
        self._build_menu()

        self._tray = QSystemTrayIcon(self._make_icon(skin), self)
        self._tray.setToolTip(f"{config.APP_NAME} — Telemetry 像素看板")
        self._tray.setContextMenu(self._menu)
        self._tray.activated.connect(self._on_tray_activated)
        self._tray.show()

    def _make_icon(self, skin: SkinPack) -> QIcon:
        path = skin.sprite_paths.get(PetState.IDLE)
        if path and path.exists():
            pm = QPixmap(str(path))
            if not pm.isNull():
                return QIcon(pm)
        return QIcon()

    def update_skin_icon(self, skin: SkinPack) -> None:
        self._tray.setIcon(self._make_icon(skin))

    def set_pet_visible_state(self, visible: bool) -> None:
        self._act_toggle.setText("隐藏桌宠" if visible else "显示桌宠")

    def set_unread_alerts_count(self, count: int) -> None:
        self._act_ack.setEnabled(count > 0)
        self._act_ack.setText(f"标记全部告警已读 ({count})" if count > 0 else "标记全部告警已读")

    def set_tooltip_summary(self, summary: str) -> None:
        self._tray.setToolTip(f"{config.APP_NAME} · {summary}")

    def popup_at(self, global_pos: QPoint) -> None:
        self._refresh_skins_submenu()
        self._menu.exec(global_pos)

    def hide_tray(self) -> None:
        self._tray.hide()

    def _build_menu(self) -> None:
        self._act_toggle = QAction("隐藏桌宠", self)
        self._act_toggle.triggered.connect(self.toggle_visible_requested.emit)
        self._menu.addAction(self._act_toggle)

        act_focus = QAction("切回 Antigravity 窗口", self)
        act_focus.triggered.connect(self.focus_ide_requested.emit)
        self._menu.addAction(act_focus)

        self._menu.addSeparator()

        self._act_top = QAction("始终置顶", self)
        self._act_top.setCheckable(True)
        self._act_top.setChecked(self._prefs.always_on_top)
        self._act_top.toggled.connect(self.always_on_top_toggled.emit)
        self._menu.addAction(self._act_top)

        self._act_lock = QAction("锁定位置（防误拖）", self)
        self._act_lock.setCheckable(True)
        self._act_lock.setChecked(self._prefs.locked)
        self._act_lock.toggled.connect(self.locked_toggled.emit)
        self._menu.addAction(self._act_lock)

        self._act_wander = QAction("自由走动（待机散步）", self)
        self._act_wander.setCheckable(True)
        self._act_wander.setChecked(self._prefs.allow_wander)
        self._act_wander.toggled.connect(self.allow_wander_toggled.emit)
        self._menu.addAction(self._act_wander)

        self._act_dnd = QAction("勿扰模式（关闭弹窗气泡）", self)
        self._act_dnd.setCheckable(True)
        self._act_dnd.setChecked(self._prefs.dnd)
        self._act_dnd.toggled.connect(self.dnd_toggled.emit)
        self._menu.addAction(self._act_dnd)

        self._act_follow = QAction("跟随 Antigravity 退出", self)
        self._act_follow.setCheckable(True)
        self._act_follow.setChecked(self._prefs.follow_antigravity_exit)
        self._act_follow.toggled.connect(self.follow_exit_toggled.emit)
        self._menu.addAction(self._act_follow)

        bubble_menu = self._menu.addMenu("提醒气泡消失方式")
        b_group = QActionGroup(bubble_menu)
        b_group.setExclusive(True)
        for sec in config.BUBBLE_DISMISS_OPTIONS:
            lbl = "点击消失（常驻直到点击）" if sec == 0 else f"{sec} 秒自动消失"
            act = QAction(lbl, bubble_menu)
            act.setCheckable(True)
            act.setChecked(self._prefs.bubble_auto_hide_sec == sec)
            act.triggered.connect(lambda checked, s=sec: self._on_bubble_dismiss_picked(checked, s))
            b_group.addAction(act)
            bubble_menu.addAction(act)

        self._menu.addSeparator()

        self._skin_menu = self._menu.addMenu("切换皮肤")
        self._refresh_skins_submenu()

        preview_menu = self._menu.addMenu("预览状态 / 测试动作")
        p_group = QActionGroup(preview_menu)
        p_group.setExclusive(True)
        preview_items = [
            ("跟随实时 Telemetry（自动）", None),
            ("待命 (IDLE)", PetState.IDLE),
            ("思考中 (THINKING)", PetState.THINKING),
            ("敲键盘 (TOOL_RUNNING)", PetState.TOOL_RUNNING),
            ("任务完成 (DONE)", PetState.DONE),
            ("告警慌张 (ALERT)", PetState.ALERT),
            ("打盹中 (SLEEPING)", PetState.SLEEPING),
        ]
        for label, st in preview_items:
            act = QAction(label, preview_menu)
            act.setCheckable(True)
            act.setChecked(st is None)
            act.triggered.connect(lambda checked, s=st: self._on_preview_picked(checked, s))
            p_group.addAction(act)
            preview_menu.addAction(act)

        self._act_ack = QAction("标记全部告警已读", self)
        self._act_ack.setEnabled(False)
        self._act_ack.triggered.connect(self.ack_alerts_requested.emit)
        self._menu.addAction(self._act_ack)

        self._menu.addSeparator()

        act_quit = QAction("退出 Agy-Pet", self)
        act_quit.triggered.connect(self.quit_requested.emit)
        self._menu.addAction(act_quit)

    def _refresh_skins_submenu(self) -> None:
        if self._skin_menu is None:
            return
        self._skin_menu.clear()
        skins = list_available_skins()
        group = QActionGroup(self._skin_menu)
        group.setExclusive(True)
        for pack in skins:
            act = QAction(pack.display_name, self._skin_menu)
            act.setCheckable(True)
            act.setChecked(pack.skin_id == self._prefs.skin)
            sid = pack.skin_id
            act.triggered.connect(lambda checked, s=sid: self._on_skin_picked(checked, s))
            group.addAction(act)
            self._skin_menu.addAction(act)

    def _on_preview_picked(self, checked: bool, state: PetState | None) -> None:
        if checked:
            self.preview_state_selected.emit(state)

    def _on_bubble_dismiss_picked(self, checked: bool, sec: int) -> None:
        if checked:
            self._prefs.bubble_auto_hide_sec = sec
            self.bubble_dismiss_changed.emit(sec)

    def _on_skin_picked(self, checked: bool, skin_id: str) -> None:
        if checked:
            self._prefs.skin = skin_id
            self.skin_selected.emit(skin_id)

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.toggle_visible_requested.emit()
