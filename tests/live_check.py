"""Runs the real app against a practice window and a fake AI on this PC.

Uses a temporary settings folder. Takes about 20 seconds; leave the mouse and keyboard
alone meanwhile. Keys are only sent while the practice window is in front.
Run: .venv/Scripts/python.exe -m tests.live_check
"""
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

TARGET = r'''
import sys
from PyQt6.QtWidgets import QApplication, QPlainTextEdit
from PyQt6.QtCore import QTimer, Qt
app = QApplication([]); e = QPlainTextEdit(); e.setWindowTitle(sys.argv[1])
e.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint); e.resize(500, 160)
def commands():
    for line in sys.stdin:
        bus.sig.emit(line.rstrip("\n"))
from PyQt6.QtCore import QObject, pyqtSignal
class Bus(QObject):
    sig = pyqtSignal(str)
bus = Bus()
def run(c):
    if c.startswith("set "): e.setPlainText(c[4:]); e.selectAll()
    elif c == "none": e.moveCursor(e.textCursor().MoveOperation.End)
    elif c == "front": e.showNormal(); e.raise_(); e.activateWindow(); e.setFocus()
    print(repr(e.toPlainText()) + "\t" + str(int(e.winId())), flush=True)
bus.sig.connect(run)
import threading; threading.Thread(target=commands, daemon=True).start()
e.show(); app.exec()
'''


class FakeAI(BaseHTTPRequestHandler):
    delay, reason, calls = 0.2, "stop", 0

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        FakeAI.calls += 1
        time.sleep(FakeAI.delay)
        out = json.dumps({"choices": [{"finish_reason": FakeAI.reason, "message": {
            "content": "AI(" + body["messages"][-1]["content"].strip() + ")"}}]}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    def log_message(self, *_):
        pass


def main():
    server = HTTPServer(("127.0.0.1", 0), FakeAI)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    home = tempfile.TemporaryDirectory()
    os.environ["POLISH_AI_HOME"] = home.name
    with open(os.path.join(home.name, "config.json"), "w") as f:
        json.dump({"api": {"base_url": f"http://127.0.0.1:{server.server_port}/v1"}}, f)

    from PyQt6.QtWidgets import QApplication
    from polish_ai import winapi
    from polish_ai.app import PolishAIApp
    q = QApplication([])
    q.setQuitOnLastWindowClosed(False)
    app = PolishAIApp(q)
    results = []

    def pump(seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            q.processEvents()
            time.sleep(0.005)

    def start(title):
        return subprocess.Popen([sys.executable, "-c", TARGET, title], stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, text=True)

    def tell(proc, command):
        proc.stdin.write(command + "\n")
        proc.stdin.flush()
        text, hwnd = proc.stdout.readline().rstrip("\n").split("\t")
        return eval(text), int(hwnd)

    def focus(proc):
        _, hwnd = tell(proc, "front")
        for _ in range(10):
            if winapi.foreground_window() == hwnd:
                pump(0.1)
                return True
            winapi.user32.SwitchToThisWindow(hwnd, True)
            pump(0.15)
        raise SystemExit("Could not bring the practice window to the front, so nothing was tested.")

    def check(name, ok, detail=""):
        results.append(ok)
        print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else f"   -> {detail}"))

    def polish(wait=1.0):
        app.trigger_polish()
        pump(wait)

    def message():
        return app.undo_toast.lbl_status.text() if app.undo_toast.isVisible() else ""

    one, two = start("Practice one"), start("Practice two")
    original_clipboard = winapi.clipboard_snapshot()
    try:
        pump(1.0)
        image = {8: b"\x28\0\0\0" + b"\1\0\0\0" * 2 + b"\1\0\x20\0" + b"\0" * 24 + b"\x11\x22\x33\xff"}
        winapi.clipboard_write(image)
        tell(one, "set hello wrld"); focus(one)
        polish(1.6)
        text = tell(one, "read")[0]
        check("Selected text is replaced", text == "AI(hello wrld)", text)
        snap = winapi.clipboard_snapshot() or {}
        check("Copied image is still on the clipboard",
              snap.get(8, b"")[:44] == image[8] and winapi.CF_UNICODETEXT not in snap, list(snap))
        focus(one); app.trigger_undo(); pump(0.4)
        text = tell(one, "read")[0]
        check("Undo brings the original back", text == "hello wrld", text)

        FakeAI.delay = 0.8
        tell(one, "set first"); tell(two, "set second"); focus(one)
        app.trigger_polish(); pump(0.1); focus(two); pump(1.5)
        texts = tell(one, "read")[0], tell(two, "read")[0]
        check("Switching windows pastes nothing", texts == ("first", "second"), texts)
        check("Switching windows offers the result", "moved away" in message() and app.undo_toast.btn_copy.isVisible(), message())

        focus(one); tell(one, "set same window"); app.trigger_polish(); pump(0.1)
        tell(one, "none"); pump(1.8)
        text = tell(one, "read")[0]
        check("Losing the selection pastes nothing", text == "same window", text)

        tell(one, "set cancel me"); focus(one); app.trigger_polish(); pump(0.1)
        app._on_escape_pressed(); pump(1.2)
        text = tell(one, "read")[0]
        check("Esc cancels", text == "cancel me", text)

        FakeAI.delay, FakeAI.reason = 0.1, "length"
        tell(one, "set long text"); focus(one); polish()
        text = tell(one, "read")[0]
        check("Cut-off answer is not pasted", text == "long text" and "cut off" in message(), (text, message()))

        FakeAI.reason = "stop"
        winapi.clipboard_write(winapi.text_format("keep me"))
        tell(one, "set "); focus(one); sequence = winapi.clipboard_sequence()
        polish(0.4)
        check("Nothing selected opens the write bar, clipboard untouched",
              app.glassy_prompt_bar.isVisible() and winapi.clipboard_sequence() == sequence)
        app.glassy_prompt_bar.txt_prompt.setText("a poem"); app.glassy_prompt_bar._on_submit(); pump(1.6)
        text = tell(one, "read")[0]
        check("Written text lands in the window", text == "AI(a poem)", (text, message()))
        check("Copied text is given back", winapi.text_from(winapi.clipboard_snapshot() or {}) == "keep me")

        calls = FakeAI.calls
        app.config_manager.config["privacy"]["ignored_apps"].append(winapi.app_name(winapi.foreground_window()))
        tell(one, "set ignored"); focus(one); polish(0.5)
        check("Ignored apps are left alone", FakeAI.calls == calls and " is off in " in message(), message())
    finally:
        one.kill(); two.kill()
        if original_clipboard is not None:
            winapi.clipboard_write(original_clipboard)
        app.hotkey_manager.unregister_all(); app.mouse_hook.stop(); app.tray_icon.hide()
        pump(0.2)
    print(f"{sum(results)} of {len(results)} passed")
    home.cleanup()
    os._exit(0 if all(results) else 1)


if __name__ == "__main__":
    main()
