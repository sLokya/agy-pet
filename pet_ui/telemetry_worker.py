"""Background QThread worker for zero-jank telemetry polling, wake, and preview overrides."""

from __future__ import annotations

import threading
import time

from PySide6.QtCore import QThread, Signal

import config
from pet_core import PetState, PetStateMachine, PetViewModel, TelemetryReader

_UNSET = object()


class TelemetryWorker(QThread):
    """Polls scratch telemetry files off the UI thread and emits PetViewModel."""

    view_model_ready = Signal(object)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._stop_event = threading.Event()
        self._lock = threading.Lock()
        self._reader = TelemetryReader()
        self._machine = PetStateMachine()
        self._pending_ack_ids: set[str] = set()
        self._pending_clear_completion = False
        self._pending_wake = False
        self._pending_preview: object = _UNSET

    def acknowledge_alerts(self, alert_ids: list[str]) -> None:
        with self._lock:
            self._pending_ack_ids.update(alert_ids)

    def clear_completion(self) -> None:
        with self._lock:
            self._pending_clear_completion = True

    def wake_up(self) -> None:
        with self._lock:
            self._pending_wake = True

    def set_preview_state(self, state: PetState | None) -> None:
        with self._lock:
            self._pending_preview = state

    def stop(self) -> None:
        self._stop_event.set()

    def run(self) -> None:
        last_slow_ms = 0
        fast_sec = config.FAST_POLL_MS / 1000.0

        while not self._stop_event.is_set():
            now_ms = int(time.time() * 1000)
            include_slow = (now_ms - last_slow_ms) >= config.SLOW_POLL_MS
            if include_slow:
                last_slow_ms = now_ms

            with self._lock:
                if self._pending_ack_ids:
                    self._machine.acknowledge_alerts(list(self._pending_ack_ids))
                    self._pending_ack_ids.clear()
                if self._pending_clear_completion:
                    self._machine.clear_completion()
                    self._pending_clear_completion = False
                if self._pending_wake:
                    self._machine.wake_up(now_ms)
                    self._pending_wake = False
                if self._pending_preview is not _UNSET:
                    self._machine.set_preview_state(self._pending_preview)  # type: ignore[arg-type]
                    self._pending_preview = _UNSET

            try:
                snap = self._reader.poll(now_ms=now_ms, include_slow=include_slow)
                vm: PetViewModel = self._machine.update(snap, now_ms=now_ms)
                self.view_model_ready.emit(vm)
            except Exception:
                pass

            self._stop_event.wait(fast_sec)
