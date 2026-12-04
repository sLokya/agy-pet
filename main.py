"""Entry point for Agy-Pet desktop telemetry companion with single-instance guard."""

from __future__ import annotations

import argparse
import sys

from PySide6.QtCore import Qt
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication

import config
from pet_ui import AgyPetController


def _ping_existing_instance(watch_pid: int | None = None) -> bool:
    """Return True if an existing Agy-Pet instance is already running and acknowledged."""
    sock = QLocalSocket()
    sock.connectToServer(config.PET_LOCK_NAME)
    if sock.waitForConnected(250):
        msg = f"watch:{watch_pid}".encode("utf-8") if watch_pid else b"show"
        sock.write(msg)
        sock.flush()
        sock.waitForBytesWritten(250)
        sock.disconnectFromServer()
        return True
    return False


def _start_instance_server(controller: AgyPetController) -> QLocalServer:
    QLocalServer.removeServer(config.PET_LOCK_NAME)
    server = QLocalServer(controller)

    def _on_new_conn() -> None:
        client = server.nextPendingConnection()
        if client is None:
            return
        client.readyRead.connect(lambda: _handle_msg(client, controller))
        client.disconnected.connect(client.deleteLater)

    def _handle_msg(client: QLocalSocket, ctrl: AgyPetController) -> None:
        data = bytes(client.readAll()).decode("utf-8", errors="ignore").strip()
        if data == "show":
            ctrl.reveal_pet()
        elif data.startswith("watch:"):
            try:
                pid = int(data.split(":", 1)[1].strip())
                ctrl.set_watch_pid(pid)
            except ValueError:
                pass
            ctrl.reveal_pet()
        elif data == "quit":
            ctrl.shutdown()

    server.newConnection.connect(_on_new_conn)
    server.listen(config.PET_LOCK_NAME)
    return server


def main() -> int:
    parser = argparse.ArgumentParser(description="Agy-Pet Telemetry Desktop Companion")
    parser.add_argument(
        "--watch-pid",
        type=int,
        default=None,
        help="Optional parent/launcher PID to watch for automatic shutdown.",
    )
    args = parser.parse_args()

    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv)
    app.setApplicationName(config.APP_NAME)
    app.setQuitOnLastWindowClosed(False)

    if _ping_existing_instance(args.watch_pid):
        return 0

    controller = AgyPetController(watch_pid=args.watch_pid)
    _server = _start_instance_server(controller)
    controller.start()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
