"""Every popup, at every edge of the screen. Nothing becomes visible."""
import unittest
from unittest import mock

from PyQt6.QtCore import QPoint, QRect, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QScrollArea

from polish_ai.actions import built_ins, new_action
from polish_ai.ui.command_bar import CommandBar
from polish_ai.ui.diff_card import DiffCard
from polish_ai.ui.popup import Popup, text_around
from polish_ai.ui.widgets import usable_area

app = QApplication.instance() or QApplication([])
LONG = "This is a longer message that has to wrap, because it explains what went wrong and what to do next. " * 2


def many_actions(extra):
    actions = built_ins()
    for i in range(extra):
        action = new_action()
        action.name, action.prompt = f"Mine {i}", "x"
        actions.append(action)
    return actions


class PopupTests(unittest.TestCase):
    def setUp(self):
        self.area = usable_area(QPoint(200, 200))
        # The real mouse may be anywhere, so hovering is left out
        patch = mock.patch.object(Popup, "_mouse_inside", return_value=False)
        patch.start()
        self.addCleanup(patch.stop)

    def make(self, cls, *args):
        card = cls(*args)
        card.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        self.addCleanup(card.hide)
        return card

    def spots(self):
        a = self.area
        for x in (a.left(), a.center().x(), a.right()):
            for y in (a.top() + 2, a.top() + 60, a.center().y(), a.bottom() - 60, a.bottom() - 2):
                yield QPoint(x, y)

    def settle(self):
        for _ in range(4):
            app.processEvents()

    def inside(self, card, note):
        self.settle()
        self.assertTrue(self.area.contains(card.card()), (note, card.card(), self.area))

    def test_always_on_screen_and_clear_of_the_text(self):
        popup = self.make(Popup, many_actions(3))
        steps = {
            "button": lambda: popup.show_button(spot, 0, text),
            "menu": popup._expand,
            "more": popup._toggle_extra,
            "working": lambda: popup.show_working("Polishing"),
            "done": lambda: popup.show_done("Polished", 0, True),
            "message": lambda: popup.show_message(LONG, 0, "error", "retry"),
        }
        for spot in self.spots():
            for lines in (0, 60, -60):
                text = text_around(spot, spot - QPoint(100, lines))
                pen = None
                for name, step in steps.items():
                    step()
                    self.inside(popup, (name, spot, lines))
                    self.assertFalse(popup.card().intersects(text), (name, spot, lines, popup.card(), text))
                    if name == "menu":
                        pen = popup._main_button.mapToGlobal(QPoint(0, 0))
                    elif name == "more":  # The row must not jump away from the mouse
                        self.assertEqual(popup._main_button.mapToGlobal(QPoint(0, 0)), pen, (spot, lines))

    def test_too_many_actions_scroll(self):
        popup = self.make(Popup, many_actions(40))
        for spot in self.spots():
            popup.show_button(spot, 0)
            popup._expand()
            popup._toggle_extra()
            self.inside(popup, spot)
            self.assertIsNotNone(popup.findChild(QScrollArea))

    def test_text_filling_the_screen(self):
        popup = self.make(Popup, built_ins())
        popup.show_button(self.area.bottomRight(), 0, QRect(self.area))
        self.inside(popup, "full")

    def test_changes_card(self):
        card = self.make(DiffCard)
        for spot in self.spots():
            row = QRect(spot, QRect(0, 0, 300, 40).size())
            row.moveLeft(min(row.left(), self.area.right() - 300))
            row.moveTop(min(row.top(), self.area.bottom() - 40))
            for above in (True, False):
                card.show_changes("some old words " * 80, "a few new words " * 80, row, above)
                self.inside(card, (spot, above))
                card.hide()

    def test_command_bar(self):
        bar = self.make(CommandBar)
        for spot in self.spots():
            bar.open(spot, text_around(spot), many_actions(10), "hello")
            self.inside(bar, spot)
            bar.hide()
        line = QPoint(self.area.center().x(), self.area.bottom() - 20)
        bar.open(line, text_around(line), built_ins(), "hello")
        self.inside(bar, "low")
        self.assertFalse(bar.card().intersects(text_around(line)))

    def drag(self, widget, by):
        start = widget.rect().center()
        QTest.mousePress(widget, Qt.MouseButton.LeftButton, pos=start)
        # The widget moves with the mouse, so each step is measured from where it is now
        goal = widget.mapToGlobal(start) + by
        for _ in range(2):
            QTest.mouseMove(widget, widget.mapFromGlobal(goal))
            self.settle()
        QTest.mouseRelease(widget, Qt.MouseButton.LeftButton, pos=widget.mapFromGlobal(goal))
        self.settle()

    def test_drag_is_not_a_click_and_is_remembered(self):
        popup = self.make(Popup, built_ins())
        clicks = []
        popup.sig_action.connect(clicks.append)
        popup.show_button(self.area.center(), 0)
        self.settle()
        before = popup.card().topLeft()
        self.drag(popup._main_button, QPoint(60, 50))
        self.assertEqual((popup.card().topLeft() - before, clicks), (QPoint(60, 50), []))
        popup.show_working("Polishing")
        self.settle()
        self.assertEqual(popup.card().topLeft() - before, QPoint(60, 50))
        popup.show_done("Polished", 0, True)
        self.drag(popup, QPoint(5000, 5000))  # Thrown off the screen, it comes back
        self.inside(popup, "thrown")
        popup.show_button(self.area.center(), 0)  # New text, so the usual place again
        self.settle()
        self.assertEqual(popup.card().topLeft(), before)
        QTest.mouseClick(popup._main_button, Qt.MouseButton.LeftButton)
        self.assertEqual(clicks, ["polish"])


if __name__ == "__main__":
    unittest.main()
