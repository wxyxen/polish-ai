"""Small wrappers around the Windows calls the app needs."""
import ctypes
import os
import time
from ctypes import wintypes
from typing import Dict, Optional

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)


def _sig(func, restype, *argtypes):
    func.restype = restype
    func.argtypes = argtypes


_sig(user32.GetForegroundWindow, wintypes.HWND)
_sig(user32.GetWindowThreadProcessId, wintypes.DWORD, wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
_sig(user32.GetWindowTextW, ctypes.c_int, wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
_sig(user32.WindowFromPoint, wintypes.HWND, wintypes.POINT)
_sig(user32.GetAsyncKeyState, ctypes.c_short, ctypes.c_int)
_sig(user32.OpenClipboard, wintypes.BOOL, wintypes.HWND)
_sig(user32.GetClipboardData, wintypes.HANDLE, wintypes.UINT)
_sig(user32.SetClipboardData, wintypes.HANDLE, wintypes.UINT, wintypes.HANDLE)
_sig(user32.IsClipboardFormatAvailable, wintypes.BOOL, wintypes.UINT)
_sig(user32.RegisterClipboardFormatW, wintypes.UINT, wintypes.LPCWSTR)
_sig(user32.GetClipboardSequenceNumber, wintypes.DWORD)
_sig(user32.LoadCursorW, wintypes.HANDLE, wintypes.HINSTANCE, ctypes.c_void_p)
_sig(user32.RegisterHotKey, wintypes.BOOL, wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT)
_sig(user32.UnregisterHotKey, wintypes.BOOL, wintypes.HWND, ctypes.c_int)
_sig(kernel32.GlobalAlloc, wintypes.HGLOBAL, wintypes.UINT, ctypes.c_size_t)
_sig(kernel32.GlobalLock, ctypes.c_void_p, wintypes.HGLOBAL)
_sig(kernel32.GlobalUnlock, wintypes.BOOL, wintypes.HGLOBAL)
_sig(kernel32.GlobalSize, ctypes.c_size_t, wintypes.HGLOBAL)
_sig(kernel32.GlobalFree, wintypes.HGLOBAL, wintypes.HGLOBAL)
_sig(kernel32.OpenProcess, wintypes.HANDLE, wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
_sig(kernel32.CloseHandle, wintypes.BOOL, wintypes.HANDLE)
_sig(kernel32.QueryFullProcessImageNameW, wintypes.BOOL, wintypes.HANDLE, wintypes.DWORD,
     wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD))

# --- Windows and apps -------------------------------------------------------


def foreground_window() -> int:
    return user32.GetForegroundWindow() or 0


def window_pid(hwnd: int) -> int:
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


def is_own_window(hwnd: int) -> bool:
    return bool(hwnd) and window_pid(hwnd) == os.getpid()


def is_own_point(x: int, y: int) -> bool:
    """True if the window under this screen point (in real pixels) is ours."""
    return is_own_window(user32.WindowFromPoint(wintypes.POINT(int(x), int(y))) or 0)


def window_title(hwnd: int) -> str:
    buf = ctypes.create_unicode_buffer(512)
    user32.GetWindowTextW(hwnd, buf, 512)
    return buf.value


def app_name(hwnd: int) -> str:
    """The program behind a window, such as 'notepad.exe'. Empty if unknown."""
    handle = kernel32.OpenProcess(0x1000, False, window_pid(hwnd))  # QUERY_LIMITED_INFORMATION
    if not handle:
        return ""
    try:
        size = wintypes.DWORD(1024)
        buf = ctypes.create_unicode_buffer(size.value)
        if not kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
            return ""
        return os.path.basename(buf.value).lower()
    finally:
        kernel32.CloseHandle(handle)


def open_apps() -> list:
    """Programs that have a window open now, such as ['discord.exe', 'winword.exe']."""
    import win32gui
    found = set()

    def visit(hwnd, _):
        if win32gui.IsWindowVisible(hwnd) and win32gui.GetWindowText(hwnd) and not is_own_window(hwnd):
            found.add(app_name(hwnd))
        return True

    win32gui.EnumWindows(visit, None)
    return sorted(found - {"", "explorer.exe", "textinputhost.exe", "applicationframehost.exe"})


# --- Mouse cursor -----------------------------------------------------------


class _CURSORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("flags", wintypes.DWORD),
                ("hCursor", wintypes.HANDLE), ("pt", wintypes.POINT)]


_sig(user32.GetCursorInfo, wintypes.BOOL, ctypes.POINTER(_CURSORINFO))
# Arrow, wait, cross, up, resize x5, no, hand, busy arrow, help
_NON_TEXT_CURSORS = {user32.LoadCursorW(None, i) for i in
                     (32512, 32514, 32515, 32516, 32642, 32643, 32644, 32645, 32646, 32648, 32649, 32650, 32651)}


_TEXT_CURSOR = user32.LoadCursorW(None, 32513)


def cursor_may_be_text() -> bool:
    """True if the mouse pointer is one that selects text. Apps may bring their own pointers:
    Word has its own text cursor, browsers their own grabbing hand and magnifier. Those are told apart by shape."""
    info = _CURSORINFO(cbSize=ctypes.sizeof(_CURSORINFO))
    if not user32.GetCursorInfo(ctypes.byref(info)):
        return True
    if not info.hCursor or info.hCursor in _NON_TEXT_CURSORS:
        return False
    return info.hCursor == _TEXT_CURSOR or looks_like_text_cursor(info.hCursor)


def looks_like_text_cursor(cursor: int) -> bool:
    """A text cursor is a thin upright line: only its ends may be wide.
    Arrows for resizing columns or scrolling can also be thin, but not along their whole middle."""
    try:
        rows = _cursor_row_widths(cursor)
    except Exception:
        return True  # Can't tell, for example because the app just removed it
    middle = rows[len(rows) // 4:len(rows) - len(rows) // 4]
    return bool(middle) and max(middle) <= len(rows) * 0.25


def _cursor_row_widths(cursor: int, size: int = 64) -> list:
    """How wide the drawing is on each row, from top to bottom."""
    import win32con
    import win32gui
    import win32ui
    screen = win32gui.GetDC(0)
    source = win32ui.CreateDCFromHandle(screen)
    canvas = source.CreateCompatibleDC()
    bitmap = win32ui.CreateBitmap()
    try:
        bitmap.CreateCompatibleBitmap(source, size, size)
        previous = canvas.SelectObject(bitmap)
        pictures = []
        try:
            # On black and on white: whatever differs from the background is part of the cursor
            for background in (win32con.BLACKNESS, win32con.WHITENESS):
                canvas.PatBlt((0, 0), (size, size), background)
                blank = bitmap.GetBitmapBits(True)
                win32gui.DrawIconEx(canvas.GetSafeHdc(), 0, 0, cursor, size, size, 0, None, win32con.DI_NORMAL)
                pictures.append((blank, bitmap.GetBitmapBits(True)))
        finally:
            canvas.SelectObject(previous)
    finally:
        win32gui.DeleteObject(bitmap.GetHandle())
        canvas.DeleteDC()
        win32gui.ReleaseDC(0, screen)
    step = len(pictures[0][0]) // (size * size)
    widths = []
    for y in range(size):
        # Faint pixels are soft shadows, not the shape
        seen = [x for x in range(size) for at in [(y * size + x) * step]
                if any(abs(blank[at + c] - drawn[at + c]) > 100
                       for blank, drawn in pictures for c in range(3))]
        widths.append(seen[-1] - seen[0] + 1 if seen else 0)
    # The longest unbroken part, as some cursors have a stray dot or a small mark beside them
    parts = [[]]
    for width in widths:
        if width:
            parts[-1].append(width)
        else:
            parts.append([])
    return max(parts, key=len)


# --- Keyboard ---------------------------------------------------------------

ULONG_PTR = ctypes.c_size_t


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class _MOUSEINPUT(ctypes.Structure):  # Only here so the structure has the size Windows expects
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("ki", _KEYBDINPUT), ("mi", _MOUSEINPUT)]


class _INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]


_sig(user32.SendInput, wintypes.UINT, wintypes.UINT, ctypes.POINTER(_INPUT), ctypes.c_int)
_MODIFIERS = (0xA0, 0xA1, 0xA2, 0xA3, 0xA4, 0xA5, 0x5B, 0x5C)  # Left/right Shift, Ctrl, Alt, Win
_EXTENDED = {0xA3, 0xA5, 0x5B, 0x5C, 0x25}


def _send(events) -> bool:
    array = (_INPUT * len(events))()
    for item, (vk, up) in zip(array, events):
        item.type = 1
        flags = (2 if up else 0) | (1 if vk in _EXTENDED else 0)
        item.u.ki = _KEYBDINPUT(vk, user32.MapVirtualKeyW(vk, 0), flags, 0, 0)
    return user32.SendInput(len(events), array, ctypes.sizeof(_INPUT)) == len(events)


def _held_modifiers():
    return [vk for vk in _MODIFIERS if user32.GetAsyncKeyState(vk) & 0x8000]


def select_backwards(count: int) -> bool:
    """Presses Shift+Left this many times."""
    return _send([(m, True) for m in _held_modifiers()] + [(0xA0, False)]
                 + [(0x25, False), (0x25, True)] * count + [(0xA0, True)])


def send_ctrl(letter: str) -> bool:
    """Presses Ctrl+letter, after the user has let go of the shortcut keys."""
    deadline = time.monotonic() + 0.4
    held = _held_modifiers()
    while held and time.monotonic() < deadline:
        time.sleep(0.01)
        held = _held_modifiers()
    vk = ord(letter.upper())
    return _send([(m, True) for m in held] + [(0xA2, False), (vk, False), (vk, True), (0xA2, True)])


# --- Clipboard --------------------------------------------------------------

CF_UNICODETEXT = 13


def _fmt(name: str) -> int:
    return user32.RegisterClipboardFormatW(name)


# Image (two kinds), files, then rich text
_SAVED_FORMATS = [CF_UNICODETEXT, 8, 17, 15] + [_fmt(n) for n in (
    "HTML Format", "Rich Text Format", "PNG", "Preferred DropEffect", "Chromium Web Custom MIME Data Format")]
_CHROMIUM_DATA = _fmt("Chromium Web Custom MIME Data Format")
_VS_LINE_COPY = _fmt("MSDEVLineSelect")
_HISTORY_OPT_OUT = {
    _fmt("ExcludeClipboardContentFromMonitorProcessing"): b"\0\0\0\0",
    _fmt("CanIncludeInClipboardHistory"): b"\0\0\0\0",
    _fmt("CanUploadToCloudClipboard"): b"\0\0\0\0",
}

Snapshot = Dict[int, bytes]


class _Clipboard:
    """Opens the clipboard, retrying briefly while another app is using it."""

    def __enter__(self) -> bool:
        self.opened = False
        for _ in range(15):
            if user32.OpenClipboard(None):
                self.opened = True
                break
            time.sleep(0.02)
        return self.opened

    def __exit__(self, *_):
        if self.opened:
            user32.CloseClipboard()


def _read_format(fmt: int) -> Optional[bytes]:
    if not user32.IsClipboardFormatAvailable(fmt):
        return None
    handle = user32.GetClipboardData(fmt)
    pointer = kernel32.GlobalLock(handle) if handle else None
    if not pointer:
        return None
    try:
        return ctypes.string_at(pointer, kernel32.GlobalSize(handle))
    finally:
        kernel32.GlobalUnlock(handle)


def _write_format(fmt: int, data: bytes) -> bool:
    handle = kernel32.GlobalAlloc(0x0002, max(1, len(data)))
    if not handle:
        return False
    ctypes.memmove(kernel32.GlobalLock(handle), data, len(data))
    kernel32.GlobalUnlock(handle)
    if not user32.SetClipboardData(fmt, handle):
        kernel32.GlobalFree(handle)
        return False
    return True


def clipboard_sequence() -> int:
    """A number that changes whenever anything is copied."""
    return user32.GetClipboardSequenceNumber()


def clipboard_snapshot() -> Optional[Snapshot]:
    """Everything worth giving back later. None means it could not be read."""
    with _Clipboard() as opened:
        if not opened:
            return None
        found = {fmt: _read_format(fmt) for fmt in _SAVED_FORMATS}
    return {fmt: data for fmt, data in found.items() if data is not None}


def clipboard_write(formats: Snapshot, private: bool = True) -> bool:
    """Replaces the clipboard. Private content stays out of the Win+V history."""
    with _Clipboard() as opened:
        if not opened or not user32.EmptyClipboard():
            return False
        ok = all([_write_format(fmt, data) for fmt, data in formats.items()])
        if private:
            for fmt, data in _HISTORY_OPT_OUT.items():
                _write_format(fmt, data)
        return ok


def text_format(text: str) -> Snapshot:
    text = text.replace("\r\n", "\n").replace("\n", "\r\n")
    return {CF_UNICODETEXT: (text + "\0").encode("utf-16-le", "surrogatepass")}


def text_from(snapshot: Snapshot) -> str:
    raw = snapshot.get(CF_UNICODETEXT, b"")
    raw = raw[:len(raw) - len(raw) % 2]
    return raw.decode("utf-16-le", "replace").split("\0", 1)[0].replace("\r\n", "\n")


def is_whole_line_copy(snapshot: Snapshot) -> bool:
    """Code editors copy the whole line when nothing is selected; that isn't a selection."""
    marker = '"isFromEmptySelection":true'.encode("utf-16-le")
    return marker in snapshot.get(_CHROMIUM_DATA, b"") or bool(user32.IsClipboardFormatAvailable(_VS_LINE_COPY))
