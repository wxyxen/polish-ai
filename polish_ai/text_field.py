"""Finds out whether the place with the keyboard focus is one you can type in.

Asks Windows' accessibility service (UI Automation), which screen readers use too. The answer can take a moment,
or never come if the other app hangs, so it is asked on a separate thread.
"""
import ctypes
import queue
import threading
import time
from ctypes import wintypes
from typing import Optional

from PyQt6.QtCore import QObject, pyqtSignal

_CONTROL_TYPE, _FRAMEWORK, _HAS_VALUE, _READ_ONLY, _ARIA = 30003, 30024, 30043, 30046, 30102
_EDIT = 50004
_WAIT = 0.4  # Seconds a browser gets to prepare its answer the first time

# Code editors are nearly all typing area, and may switch to a screen reader mode when asked
SKIP_APPS = {"code.exe", "code - insiders.exe", "vscodium.exe", "cursor.exe", "windsurf.exe",
             "antigravity.exe", "antigravity ide.exe"}


def is_editable(info: dict) -> Optional[bool]:
    """None if the app doesn't say."""
    if info["framework"] == "Chrome":  # Chrome, Edge, and apps built on them such as Discord
        if info["aria"]:
            return "readonly=true" not in info["aria"]
        return True if info["type"] == _EDIT else None
    if info["has_value"] is True and info["read_only"] is True:
        return False
    return True if info["type"] == _EDIT else None


class _GUID(ctypes.Structure):
    _fields_ = [("bytes", ctypes.c_byte * 16)]


class _VARIANT(ctypes.Structure):
    _fields_ = [("vt", ctypes.c_ushort), ("reserved", ctypes.c_ushort * 3),
                ("value", ctypes.c_void_p), ("extra", ctypes.c_void_p)]


def _call(obj, index: int, *args, types=()):
    """Calls a function of a Windows COM object by its place in the object's function table."""
    table = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
    return ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, *types)(table[index])(obj, *args)


def release(obj):
    if obj:
        ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(
            ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0][2])(obj)


def connect():
    """The accessibility service, for use on the current thread only."""
    ole = ctypes.OleDLL("ole32")
    ole.CoInitializeEx(None, 0)

    def guid(text):
        out = _GUID()
        ole.CLSIDFromString(ctypes.c_wchar_p(text), ctypes.byref(out))
        return ctypes.byref(out)

    service = ctypes.c_void_p()
    ole.CoCreateInstance(guid("{ff48dba4-60ef-4201-aa87-54103eef594e}"), None, 1,
                         guid("{30cbe57d-d9d0-452a-ab13-7ac5ac4825ee}"), ctypes.byref(service))
    return service


def _property(element, number: int):
    var = _VARIANT()
    _call(element, 10, number, ctypes.byref(var), types=(ctypes.c_int, ctypes.c_void_p))
    try:
        if var.vt == 8:  # Text
            return ctypes.wstring_at(var.value) if var.value else ""
        if var.vt == 11:  # Yes or no
            return bool((var.value or 0) & 0xFFFF)
        if var.vt == 3:  # Number
            return (var.value or 0) & 0xFFFFFFFF
        return None
    finally:
        ctypes.WinDLL("oleaut32").VariantClear(ctypes.byref(var))


def describe(element) -> dict:
    return {"type": _property(element, _CONTROL_TYPE), "framework": _property(element, _FRAMEWORK),
            "has_value": _property(element, _HAS_VALUE), "read_only": _property(element, _READ_ONLY),
            "aria": _property(element, _ARIA)}


def _focus_is_editable(service) -> Optional[bool]:
    element = ctypes.c_void_p()
    _call(service, 8, ctypes.byref(element), types=(ctypes.c_void_p,))
    if not element:
        return None
    try:
        return is_editable(describe(element))
    finally:
        release(element)


class TextFieldChecker(QObject):
    sig_answer = pyqtSignal(int, object)  # The number passed to ask(), then True, False or None

    def __init__(self):
        super().__init__()
        self._questions: queue.SimpleQueue = queue.SimpleQueue()
        self._latest = 0
        self._thread: Optional[threading.Thread] = None

    def ask(self, number: int):
        if self._thread is None:
            self._thread = threading.Thread(target=self._work, daemon=True)
            self._thread.start()
        self._latest = number
        self._questions.put(number)

    def _work(self):
        try:
            service = connect()
        except Exception as e:
            print(f"[TextFieldChecker] not available: {e}")
            service = None
        while True:
            number = self._questions.get()
            answer, end = None, time.monotonic() + _WAIT
            while service and number == self._latest:
                try:
                    answer = _focus_is_editable(service)
                except Exception:
                    answer = None  # The app closed or didn't reply
                if answer is not None or time.monotonic() > end:
                    break
                time.sleep(0.05)
            try:
                self.sig_answer.emit(number, answer)
            except RuntimeError:
                return  # The app is closing
