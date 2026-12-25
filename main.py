import sys
import os
import ctypes
from PyQt6.QtWidgets import QApplication, QMessageBox
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtNetwork import QLocalServer, QLocalSocket

from polish_ai.app import PolishAIApp
from polish_ai.ui.theme import font, theme

SINGLE_INSTANCE_SERVER_NAME = "polish_ai_single_instance_socket"
if os.environ.get("POLISH_AI_HOME"):  # Separate settings folder for testing
    SINGLE_INSTANCE_SERVER_NAME += "_test"

def main():
    # Set Windows AppUserModelID so Windows notifications and Taskbar say "Polish AI" instead of "Python"
    try:
        app_id = "PolishAI.Desktop.App.1.0"
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(app_id)
    except Exception as e:
        print(f"Failed to set AppUserModelID: {e}")

    # Enable High DPI scaling
    os.environ["QT_AUTO_SCREEN_SCALE_FACTOR"] = "1"
    
    app = QApplication(sys.argv)
    app.setApplicationName("Polish AI")
    app.setApplicationDisplayName("Polish AI")
    app.setOrganizationName("PolishAI")
    app.setQuitOnLastWindowClosed(False)
    app.setFont(font())
    theme.start()

    # Single-instance check via QLocalSocket
    socket = QLocalSocket()
    socket.connectToServer(SINGLE_INSTANCE_SERVER_NAME)
    if socket.waitForConnected(500):
        # Another instance is already running; ask it to open settings and exit this instance
        socket.write(b"SHOW_SETTINGS")
        socket.waitForBytesWritten(1000)
        socket.disconnectFromServer()
        sys.exit(0)

    # Start local server to listen for secondary launches
    server = QLocalServer()
    # Remove stale socket if leftover from crash
    QLocalServer.removeServer(SINGLE_INSTANCE_SERVER_NAME)
    server.listen(SINGLE_INSTANCE_SERVER_NAME)

    try:
        polish_app = PolishAIApp(app)
    except RuntimeError as e:
        QMessageBox.critical(None, "Polish AI", str(e))
        sys.exit(1)

    def on_new_connection():
        client_sock = server.nextPendingConnection()
        if client_sock:
            client_sock.waitForReadyRead(500)
            msg = client_sock.readAll().data().decode("utf-8")
            if "SHOW_SETTINGS" in msg:
                polish_app.show_settings()
            client_sock.disconnectFromServer()

    server.newConnection.connect(on_new_connection)

    # If first run and no API key configured, show Settings immediately
    cfg = polish_app.config_manager.config
    api_key = cfg.get("api", {}).get("api_key", "").strip()
    base_url = cfg.get("api", {}).get("base_url", "").strip()
    if not api_key and "localhost" not in base_url and "127.0.0.1" not in base_url:
        QTimer.singleShot(400, polish_app.show_settings)

    sys.exit(app.exec())

if __name__ == "__main__":
    main()
