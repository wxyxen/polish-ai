"""Runs the real app against a practice window and a fake AI on this PC.

Uses a temporary settings folder. Takes about 20 seconds and moves the mouse; leave the mouse and keyboard
alone meanwhile. Keys are only sent while the practice window is in front.
Run: .venv/Scripts/python.exe -m tests.live_check
"""
import ctypes
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from ctypes import wintypes
from http.server import BaseHTTPRequestHandler, HTTPServer

import win32api
import win32gui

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


class GUIThreadInfo(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("flags", wintypes.DWORD), ("hwndActive", wintypes.HWND),
                ("hwndFocus", wintypes.HWND), ("hwndCapture", wintypes.HWND), ("hwndMenuOwner", wintypes.HWND),
                ("hwndMoveSize", wintypes.HWND), ("hwndCaret", wintypes.HWND), ("rcCaret", wintypes.RECT)]


class FakeAI(BaseHTTPRequestHandler):
    delay, reason, calls, prompt = 0.2, "stop", 0, ""

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        FakeAI.calls += 1
        FakeAI.prompt = body["messages"][0]["content"]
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
        json.dump({"version": 3, "api": {"base_url": f"http://127.0.0.1:{server.server_port}/v1"},
                   # Keys nobody uses, so a Polish AI that is already running doesn't answer
                   "shortcuts": {"polish": "ctrl+alt+shift+f21", "undo": "ctrl+alt+shift+f22"},
                   "actions": [{"id": "polish"}, {"id": "shorten"}, {"id": "custom-1", "name": "Bullets", "prompt": "Make a list",
                                                  "shortcut": "ctrl+alt+shift+f23"}]}, f)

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
        """Clicks the title bar, because Windows lets a click activate a window but often refuses a script."""
        _, hwnd = tell(proc, "front")
        for _ in range(6):
            if winapi.foreground_window() == hwnd and has_keyboard(hwnd):
                pump(0.05)
                return
            home = win32api.GetCursorPos()
            left, top, right, _bottom = win32gui.GetWindowRect(hwnd)
            x, y = (left + right) // 2, (top + win32gui.ClientToScreen(hwnd, (0, 0))[1]) // 2
            if win32gui.GetAncestor(win32gui.WindowFromPoint((x, y)), 2) == hwnd:
                win32api.SetCursorPos((x, y))
                win32api.mouse_event(2, 0, 0); win32api.mouse_event(4, 0, 0)
                pump(0.1)
                win32api.SetCursorPos(home)
            pump(0.5)  # Longer than a double-click, which would maximize the window
        raise SystemExit("Could not activate the practice window, so the check stopped.")

    def has_keyboard(hwnd):
        info = GUIThreadInfo(cbSize=ctypes.sizeof(GUIThreadInfo))
        thread = winapi.user32.GetWindowThreadProcessId(hwnd, None)
        winapi.user32.GetGUIThreadInfo(thread, ctypes.byref(info))
        return info.hwndFocus == hwnd

    def plain(text):  # On a Turkish keyboard the I key types a dotless i
        return text.lower().replace("\u0131", "i")

    def hotkey(vk):
        keys = (0xA2, 0xA4, 0xA0, vk)
        winapi._send([(k, False) for k in keys] + [(k, True) for k in reversed(keys)])
        pump(0.1)

    def type_keys(codes):
        """Only types while our own bar has the keyboard."""
        for code in map(ord, codes):
            if winapi.is_own_window(winapi.foreground_window()):
                winapi._send([(code, False), (code, True)])
                pump(0.02)

    def check(name, ok, detail=""):
        results.append(ok)
        print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else f"   -> {detail}"))

    def polish(wait=1.0):
        app.run_action("polish")
        pump(wait)

    def message():
        return app.popup.message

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

        tell(one, "set retry me"); focus(one); polish(1.2)
        app._show_changes(); pump(0.2)
        check("Changes card opens without taking focus",
              app.diff_card.isVisible() and not winapi.is_own_window(winapi.foreground_window()))
        calls = FakeAI.calls
        app.popup.sig_retry.emit(); pump(1.5)
        text = tell(one, "read")[0]
        check("Retry replaces the first result", text == "AI(retry me)" and FakeAI.calls == calls + 1, (text, message()))
        winapi.clipboard_write(winapi.text_format("precious"))
        tell(one, "set quick"); focus(one); polish(0.45)
        app.popup.sig_retry.emit(); pump(2.0)
        check("Retrying at once keeps your clipboard", winapi.text_from(winapi.clipboard_snapshot() or {}) == "precious", message())
        tell(one, "set by button"); focus(one)
        app.popup.show_button(app.popup._anchor, 5); app.popup._expand(); pump(0.1)
        app.popup._hidden_until_hover[0].click(); pump(0.05)
        working = app.popup.message; pump(1.0)
        text = tell(one, "read")[0]
        check("Shorten button works", (working, message(), text) == ("Shortening", "Shortened", "AI(by button)"), (working, message(), text))

        # Real mouse: drag over text, click the button, then drag the window by its title bar
        mouse_home = win32api.GetCursorPos()

        def drag(x1, y1, x2, y2):
            win32api.SetCursorPos((x1, y1)); pump(0.15)
            win32api.mouse_event(2, 0, 0); pump(0.05)
            for i in range(1, 9):
                win32api.SetCursorPos((x1 + (x2 - x1) * i // 8, y1 + (y2 - y1) * i // 8)); pump(0.02)
            win32api.mouse_event(4, 0, 0); pump(0.35)

        app.popup.dismiss()
        _, hwnd = tell(one, "set drag over these words"); tell(one, "none"); focus(one)
        scale = winapi.user32.GetDpiForWindow(hwnd) / 96
        left, top = win32gui.ClientToScreen(hwnd, (0, 0))
        y = top + int(14 * scale)
        drag(left + int(8 * scale), y, left + int(130 * scale), y)
        rect = win32gui.GetWindowRect(int(app.popup.winId()))
        check("Highlighting with the mouse shows the button near it", app.popup.state == "button"
              and abs(rect[0] - win32api.GetCursorPos()[0]) < 60 * scale, (app.popup.state, rect))
        app.popup.raise_()  # Above the button of a Polish AI that is already running
        spot = (rect[0] + int(30 * scale), rect[1] + int(30 * scale))
        win32api.SetCursorPos(spot); pump(0.05)
        app.popup.raise_()
        if not winapi.is_own_point(*spot):
            raise SystemExit("Another window covers the practice button, so the check stopped before clicking.")
        win32api.mouse_event(2, 0, 0); pump(0.03); win32api.mouse_event(4, 0, 0); pump(1.2)
        text = tell(one, "read")[0]
        check("Clicking the button polishes the highlighted part", text.startswith("AI(") or " AI(" in text, (text, message()))
        # Drag the pen by its own button: it moves, and must not start a polish
        tell(one, "set drag over these words"); tell(one, "none"); focus(one)
        drag(left + int(8 * scale), y, left + int(130 * scale), y)
        rect = win32gui.GetWindowRect(int(app.popup.winId()))
        spot = (rect[0] + int(30 * scale), rect[1] + int(30 * scale))
        win32api.SetCursorPos(spot); pump(0.05); app.popup.raise_()
        if not winapi.is_own_point(*spot):
            raise SystemExit("Another window covers the practice button, so the check stopped before dragging.")
        asked = app._request_id
        drag(*spot, spot[0] + int(90 * scale), spot[1] + int(120 * scale))
        moved = win32gui.GetWindowRect(int(app.popup.winId()))
        check("Dragging the pen moves it and does not polish", app._request_id == asked and app.popup.state in ("button", "menu")
              and abs(moved[1] - rect[1] - 120 * scale) < 4 * scale and tell(one, "read")[0] == "drag over these words",
              (rect, moved, app.popup.state, tell(one, "read")))
        app.popup.dismiss(); focus(one)
        frame = win32gui.GetWindowRect(hwnd)
        x, y = (frame[0] + frame[2]) // 2, top - int(14 * scale)
        drag(x, y, x + int(60 * scale), y)
        check("Dragging a window shows nothing", app.popup.state == "hidden"
              and win32gui.GetWindowRect(hwnd)[0] != frame[0], app.popup.state)
        win32api.SetCursorPos(mouse_home)

        # Command bar, with real key presses
        tell(one, "set some text"); focus(one); hotkey(0x84); pump(0.4)
        check("Shortcut opens the bar with the text", app.command_bar.isVisible() and not app.command_bar.writing
              and "some text" in app.command_bar._preview.text())
        type_keys("\r"); pump(1.2)
        text = tell(one, "read")[0]
        check("Empty bar + Enter polishes", text == "AI(some text)" and "text polisher" in FakeAI.prompt, (text, message()))
        tell(one, "set hola"); focus(one); hotkey(0x84); pump(0.4)
        type_keys("TRANSLATE TO ENGLISH\r"); pump(1.2)
        text = tell(one, "read")[0]
        check("A typed command is applied to the text", text == "AI(hola)"
              and "translate to english" in plain(FakeAI.prompt), (text, FakeAI.prompt[:120], message()))
        tell(one, "set twice"); focus(one); hotkey(0x84); pump(0.4); hotkey(0x84); pump(1.2)
        text = tell(one, "read")[0]
        check("Pressing the shortcut twice polishes", text == "AI(twice)", (text, message()))
        calls = FakeAI.calls
        tell(one, "set leave me"); focus(one); hotkey(0x84); pump(0.4)
        type_keys("\x26"); recalled = app.command_bar.input.text()
        type_keys("\x1b"); pump(0.3)
        check("Up arrow recalls the last command", plain(recalled) == "translate to english", recalled)
        check("Esc returns to the window with the text still selected", not app.command_bar.isVisible()
              and FakeAI.calls == calls and app.text_manager.read_selection(winapi.foreground_window()) == "leave me")
        tell(one, "set own action"); focus(one); hotkey(0x86); pump(1.2)
        text = tell(one, "read")[0]
        check("An action's own shortcut works", text == "AI(own action)" and FakeAI.prompt.startswith("Make a list"), (text, message()))
        tell(one, "set x"); focus(one); hotkey(0x84); pump(0.4); focus(two); pump(0.2)
        check("Clicking elsewhere closes the bar", not app.command_bar.isVisible())

        FakeAI.delay = 0.8
        tell(one, "set first"); tell(two, "set second"); focus(one)
        app.run_action("polish"); pump(0.1); focus(two); pump(1.5)
        texts = tell(one, "read")[0], tell(two, "read")[0]
        check("Switching windows pastes nothing", texts == ("first", "second"), texts)
        check("Switching windows offers the result", "nothing was pasted" in message(), message())

        focus(one); tell(one, "set same window"); app.run_action("polish"); pump(0.1)
        tell(one, "none"); pump(1.8)
        text = tell(one, "read")[0]
        check("Losing the selection pastes nothing", text == "same window", text)

        tell(one, "set cancel me"); focus(one); app.run_action("polish"); pump(0.1)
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
        hotkey(0x84); pump(0.4)
        check("Nothing selected: the bar opens for writing, clipboard untouched",
              app.command_bar.isVisible() and app.command_bar.writing and winapi.clipboard_sequence() == sequence)
        type_keys("A POEM\r"); pump(1.6)
        text = tell(one, "read")[0]
        check("Written text lands in the window", text.lower() == "ai(a poem)", (text, message()))
        check("Copied text is given back", winapi.text_from(winapi.clipboard_snapshot() or {}) == "keep me")

        calls = FakeAI.calls
        app.config_manager.config["apps"][winapi.app_name(winapi.foreground_window())] = "off"
        tell(one, "set ignored"); focus(one); polish(0.5)
        check("Ignored apps are left alone", FakeAI.calls == calls and " is off in " in message(), message())

        app.config_manager.config["apps"].clear()
        entries = app.history.search()
        check("History has the changes, with app and action", {"Polish", "Bullets", "Shorten"} <= {e.label for e in entries}
              and any(e.kind == "command" for e in entries) and all(e.app.startswith("python") for e in entries),
              [(e.app, e.kind, e.label) for e in entries])
        app.config_manager.config["apps"][entries[0].app] = "custom-1"
        tell(one, "set app default"); focus(one); hotkey(0x84); pump(0.4); type_keys("\r"); pump(0.8)
        check("The default action for an app comes first", FakeAI.prompt.startswith("Make a list"), FakeAI.prompt[:60])
        app.set_paused(True)
        focus(one); hotkey(0x84); pump(0.4)
        paused = not app.command_bar.isVisible()
        app.set_paused(False)
        focus(one); hotkey(0x84); pump(0.6)
        check("Pause silences the shortcuts and resume brings them back", paused and app.command_bar.isVisible())
        app.command_bar.cancel()
    finally:
        one.kill(); two.kill()
        if original_clipboard is not None:
            winapi.clipboard_write(original_clipboard)
        app.hotkey_manager.unregister_all(); app.mouse_hook.stop(); app.tray_icon.hide()
        pump(0.2)
    print(f"{sum(results)} of {len(results)} passed")
    app.history.close()
    home.cleanup()
    os._exit(0 if all(results) else 1)


if __name__ == "__main__":
    main()
