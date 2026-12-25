"""Saves pictures of every popup state and window.  Run: python -m tests.gallery FOLDER light|dark"""
import os
import sys
import tempfile

home = tempfile.TemporaryDirectory()
os.environ["POLISH_AI_HOME"] = home.name

from PyQt6.QtCore import QPoint, Qt
from PyQt6.QtGui import QColor, QPainter, QPixmap
from PyQt6.QtWidgets import QApplication

from polish_ai.actions import load_actions
from polish_ai.api_client import APIClient
from polish_ai.config import ConfigManager
from polish_ai.ui.diff_card import DiffCard
from polish_ai.ui.command_bar import CommandBar
from polish_ai.ui.popup import Popup, text_around
from polish_ai.history import History
from polish_ai.ui.main_window import MainWindow
from polish_ai.ui.theme import font, theme
from polish_ai.ui.tray_icon import SystemTrayIcon

folder, mode = sys.argv[1], sys.argv[2]
app = QApplication([])
app.setFont(font())
app.styleHints().setColorScheme(Qt.ColorScheme.Dark if mode == "dark" else Qt.ColorScheme.Light)
theme.start()
shots = []


def shot(widget):
    for _ in range(5):
        app.processEvents()
    widget.setWindowOpacity(1)
    shots.append(widget.grab())


p = Popup(load_actions({}))
at = QPoint(500, 400)
p.show_button(at, 0); shot(p)
p._expand(); shot(p)
p._toggle_extra(); shot(p)
p.show_working("Polishing"); shot(p)
p.show_done("Polished", 0, True); shot(p)
p.show_message("Original restored.", 0, "ok"); shot(p)
p.show_message("Ready. Your selection changed, so nothing was pasted.", 0, button="Copy result"); shot(p)
p.show_message("Too many requests, or your AI account is out of credit (429).", 0, "error", "retry"); shot(p)
d = DiffCard()
d.show_changes("i wants to say that we are happy with this results and will schedule next meet on monday.\nthanks",
               "I want to say that we are happy with these results and will schedule our next meeting on Monday.\n\nThanks!", p.card(), False)
shot(d)
text = "i wants to say that we are happy with this results and will schedule next meet on monday"
acts = load_actions({}); acts[1].shortcut = "ctrl+alt+s"
b = CommandBar()
b.open(at, text_around(at), acts, ""); shot(b)
b.open(at, text_around(at), acts, text); shot(b)
b.open(at, text_around(at), acts, text); b.input.setText("translate to Spanish"); b._refresh(); shot(b)
b.open(at, text_around(at), acts, text); b.input.setText("pro"); b._refresh(); shot(b)
t = SystemTrayIcon(); t.menu.popup(at); shot(t.menu); t.menu.hide()

ratio = shots[0].devicePixelRatio()
width = 660
height = sum(int(s.height() / ratio) + 6 for s in shots)
sheet = QPixmap(int(width * ratio), int(height * ratio))
sheet.setDevicePixelRatio(ratio)
sheet.fill(QColor("#0E0F10" if mode == "dark" else "#E9ECEE"))
painter, y = QPainter(sheet), 0
for s in shots:
    painter.drawPixmap(4, y, s)
    y += int(s.height() / ratio) + 6
painter.end()
sheet.save(os.path.join(folder, f"popups-{mode}-{ratio:g}.png"))
m = ConfigManager()
m.is_autostart_enabled = lambda: True
m.config["apps"] = {"discord.exe": "friendly", "steam.exe": "off"}
h = History(m.config_dir)
h.add("winword.exe", "command", "make this a polite refusal", "no i cant come", "Thank you for the invitation. Unfortunately, I can't make it.")
h.add("discord.exe", "write", "short birthday wish", "", "Happy birthday! Hope it's a great one.")
h.add("chrome.exe", "action", "Polish", text, "I want to say that we are happy with these results and will schedule our next meeting on Monday.")
w = MainWindow(m, APIClient(), h)
for page in ("history", "actions", "settings", "setup"):
    w.open(page)
    for _ in range(5):
        app.processEvents()
    w.grab().save(os.path.join(folder, f"{page}-{mode}-{ratio:g}.png"))
    if page == "settings":
        from PyQt6.QtWidgets import QScrollArea
        bar = w.settings_page.findChild(QScrollArea).verticalScrollBar()
        for n, value in enumerate((bar.maximum() // 2, bar.maximum())):
            bar.setValue(value)
            app.processEvents()
            w.grab().save(os.path.join(folder, f"settings-{n + 2}-{mode}-{ratio:g}.png"))
os._exit(0)
