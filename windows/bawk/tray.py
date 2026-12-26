"""The icon near the clock, with a small menu."""

import ctypes
import logging
import time
from collections.abc import Callable
from ctypes import wintypes
from pathlib import Path

from bawk import NAME
from bawk.window import own_window

log = logging.getLogger("bawk")

WINDOW = f"{NAME}Tray"
_user32 = ctypes.WinDLL("user32", use_last_error=True)
_shell32 = ctypes.WinDLL("shell32")
_LRESULT = ctypes.c_ssize_t
_PROC = ctypes.WINFUNCTYPE(_LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
_CLICKED, _CLOSE, _DESTROY, _END_SESSION = 0x8002, 0x10, 0x2, 0x16
_LEFT_UP, _RIGHT_UP = 0x202, 0x205
_ADD, _MODIFY, _DELETE = 0, 1, 2
_SEPARATOR = 0x800


class _Class(ctypes.Structure):
    _fields_ = [
        ("style", wintypes.UINT),
        ("proc", _PROC),
        ("extra", ctypes.c_int),
        ("window_extra", ctypes.c_int),
        ("instance", wintypes.HINSTANCE),
        ("icon", wintypes.HANDLE),
        ("cursor", wintypes.HANDLE),
        ("background", wintypes.HANDLE),
        ("menu", wintypes.LPCWSTR),
        ("name", wintypes.LPCWSTR),
    ]


class _Icon(ctypes.Structure):
    _fields_ = [
        ("size", wintypes.DWORD),
        ("window", wintypes.HWND),
        ("id", wintypes.UINT),
        ("flags", wintypes.UINT),
        ("message", wintypes.UINT),
        ("icon", wintypes.HANDLE),
        ("tip", wintypes.WCHAR * 128),
        ("state", wintypes.DWORD),
        ("state_mask", wintypes.DWORD),
        ("info", wintypes.WCHAR * 256),
        ("version", wintypes.UINT),
        ("info_title", wintypes.WCHAR * 64),
        ("info_flags", wintypes.DWORD),
        ("guid", ctypes.c_byte * 16),
        ("balloon", wintypes.HANDLE),
    ]


_user32.CreateWindowExW.restype = wintypes.HWND
_user32.FindWindowW.restype = wintypes.HWND
_user32.FindWindowW.argtypes = (wintypes.LPCWSTR, wintypes.LPCWSTR)
_user32.PostMessageW.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
_user32.LoadImageW.restype = wintypes.HANDLE
_user32.LoadImageW.argtypes = (
    wintypes.HINSTANCE,
    wintypes.LPCWSTR,
    wintypes.UINT,
    ctypes.c_int,
    ctypes.c_int,
    wintypes.UINT,
)
_user32.CreatePopupMenu.restype = wintypes.HMENU
_user32.AppendMenuW.argtypes = (
    wintypes.HMENU,
    wintypes.UINT,
    ctypes.c_size_t,
    wintypes.LPCWSTR,
)
_user32.TrackPopupMenu.argtypes = (
    wintypes.HMENU,
    wintypes.UINT,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    wintypes.HWND,
    ctypes.c_void_p,
)
_user32.DestroyMenu.argtypes = (wintypes.HMENU,)
_user32.SetForegroundWindow.argtypes = (wintypes.HWND,)
_user32.DestroyWindow.argtypes = (wintypes.HWND,)
_user32.DefWindowProcW.restype = _LRESULT
_user32.DefWindowProcW.argtypes = (
    wintypes.HWND,
    wintypes.UINT,
    wintypes.WPARAM,
    wintypes.LPARAM,
)
_shell32.Shell_NotifyIconW.argtypes = (wintypes.DWORD, ctypes.POINTER(_Icon))


def quit_and_wait(seconds: float = 10.0) -> bool:
    """Ends Bawk and its window, for an update or the uninstaller. False when it goes on."""
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        there = [w for w in (_user32.FindWindowW(WINDOW, None), own_window()) if w]
        if not there:
            time.sleep(0.5)  # the files are let go a moment after the window
            return True
        for window in there:
            _user32.PostMessageW(window, _CLOSE, 0, 0)
        time.sleep(0.3)
    return False


class Tray:
    """run() returns when Bawk should end. `items` are the lines of the menu; None is a divider."""

    def __init__(
        self,
        icon: Path,
        opened: Callable[[], None],
        items: list[tuple[str, Callable[[], None]] | None],
    ) -> None:
        self._opened, self._items = opened, items
        self._taskbar_started = -1  # not known while the window is being made
        self._proc = _PROC(self._handle)  # kept, or Windows would call freed memory
        kind = _Class(proc=self._proc, name=WINDOW)
        _user32.RegisterClassW(ctypes.byref(kind))
        self._window = _user32.CreateWindowExW(
            0, WINDOW, None, 0, 0, 0, 0, 0, None, None, None, None
        )
        # Windows tells when the taskbar started again, which loses the icon.
        self._taskbar_started = _user32.RegisterWindowMessageW("TaskbarCreated")
        size = _user32.GetSystemMetrics(49)  # of a small icon
        self._icon = _Icon(
            size=ctypes.sizeof(_Icon),
            window=self._window,
            id=1,
            flags=0x1 | 0x2 | 0x4,  # message, icon and tip
            message=_CLICKED,
            icon=_user32.LoadImageW(None, str(icon), 1, size, size, 0x10),
            tip=NAME,
        )
        if not _shell32.Shell_NotifyIconW(_ADD, ctypes.byref(self._icon)):
            log.warning("no icon near the clock")

    def tip(self, text: str) -> None:
        self._icon.tip = text[:127]
        _shell32.Shell_NotifyIconW(_MODIFY, ctypes.byref(self._icon))

    def quit(self) -> None:
        _user32.PostMessageW(self._window, _CLOSE, 0, 0)

    def run(self) -> None:
        message = wintypes.MSG()
        while _user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            _user32.TranslateMessage(ctypes.byref(message))
            _user32.DispatchMessageW(ctypes.byref(message))

    def _handle(self, window: int, message: int, w: int, l: int) -> int:  # noqa: E741
        if message == _CLICKED:
            if l & 0xFFFF == _LEFT_UP:
                self._opened()
            elif l & 0xFFFF == _RIGHT_UP:
                self._menu()
            return 0
        if message == self._taskbar_started:
            _shell32.Shell_NotifyIconW(_ADD, ctypes.byref(self._icon))
            return 0
        if message == _CLOSE or (message == _END_SESSION and w):
            _shell32.Shell_NotifyIconW(_DELETE, ctypes.byref(self._icon))
            _user32.DestroyWindow(window)
            return 0
        if message == _DESTROY:
            _user32.PostQuitMessage(0)
            return 0
        return int(_user32.DefWindowProcW(window, message, w, l))

    def _menu(self) -> None:
        menu = _user32.CreatePopupMenu()
        for n, item in enumerate(self._items, 1):
            _user32.AppendMenuW(menu, 0 if item else _SEPARATOR, n, item[0] if item else None)
        at = wintypes.POINT()
        _user32.GetCursorPos(ctypes.byref(at))
        _user32.SetForegroundWindow(self._window)  # or the menu would stay open
        chosen = _user32.TrackPopupMenu(menu, 0x100 | 0x20, at.x, at.y, 0, self._window, None)
        _user32.DestroyMenu(menu)
        if chosen and (item := self._items[chosen - 1]):
            item[1]()
