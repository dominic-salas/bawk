"""The window of the small bar at the bottom of the screen while Bawk listens. It never takes
the keyboard or the mouse, and screen recordings and shared screens do not show it."""

import ctypes
import logging
import threading
import time
from copy import copy
from ctypes import wintypes
from dataclasses import replace

from PIL import Image

from bawk import NAME
from bawk.bar import APPEAR, HEIGHT, Bar, View

log = logging.getLogger("bawk")

_ABOVE_TASKBAR = 72
_SHOWN = 1.4  # seconds a note stays
_SHOWN_PROBLEM = 4.0
_SHOWN_DONE = 0.25
_FRAME = 33  # milliseconds between pictures, only while something moves

_user32 = ctypes.WinDLL("user32", use_last_error=True)
_gdi32 = ctypes.WinDLL("gdi32")
_shcore = ctypes.WinDLL("shcore")
_LRESULT = ctypes.c_ssize_t
_PROC = ctypes.WINFUNCTYPE(_LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
_NO_FOCUS = 0x08000000 | 0x80 | 0x80000 | 0x20 | 0x8  # noactivate tool layered through topmost
_POPUP = 0x80000000
_REFRESH, _TIMER, _CLOSE, _DESTROY = 0x8001, 0x113, 0x10, 0x2
_NOT_IN_CAPTURES = 0x11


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


class _BitmapInfo(ctypes.Structure):
    _fields_ = [
        ("size", wintypes.DWORD),
        ("width", wintypes.LONG),
        ("height", wintypes.LONG),
        ("planes", wintypes.WORD),
        ("bits", wintypes.WORD),
        ("rest", wintypes.DWORD * 6),
    ]


class _Blend(ctypes.Structure):
    _fields_ = [(name, ctypes.c_ubyte) for name in ("op", "flags", "alpha", "format")]


class _MonitorInfo(ctypes.Structure):
    _fields_ = [
        ("size", wintypes.DWORD),
        ("all", wintypes.RECT),
        ("work", wintypes.RECT),
        ("flags", wintypes.DWORD),
    ]


for _function, _result, _arguments in (
    (_user32.CreateWindowExW, wintypes.HWND, None),
    (_user32.GetForegroundWindow, wintypes.HWND, None),
    (_user32.MonitorFromWindow, wintypes.HANDLE, (wintypes.HWND, wintypes.DWORD)),
    (_user32.GetMonitorInfoW, wintypes.BOOL, (wintypes.HANDLE, ctypes.c_void_p)),
    (
        _user32.DefWindowProcW,
        _LRESULT,
        (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM),
    ),
    (_user32.GetDC, wintypes.HDC, (wintypes.HWND,)),
    (_user32.ReleaseDC, ctypes.c_int, (wintypes.HWND, wintypes.HDC)),
    (_gdi32.CreateCompatibleDC, wintypes.HDC, (wintypes.HDC,)),
    (_gdi32.CreateDIBSection, wintypes.HANDLE, None),
    (_gdi32.SelectObject, wintypes.HANDLE, (wintypes.HDC, wintypes.HANDLE)),
    (_gdi32.DeleteObject, wintypes.BOOL, (wintypes.HANDLE,)),
    (_gdi32.DeleteDC, wintypes.BOOL, (wintypes.HDC,)),
):
    _function.restype = _result
    if _arguments:
        _function.argtypes = _arguments


class Panel:
    def __init__(self, animated: bool = True) -> None:
        self._bar = Bar(animated)
        self._lock = threading.Lock()
        self._window = 0
        self._ready = threading.Event()
        self._hiding: threading.Timer | None = None
        self._proc = _PROC(self._handle)  # kept, or Windows would call freed memory

    def start(self) -> None:
        threading.Thread(target=self._run, name="panel", daemon=True).start()
        self._ready.wait(5)

    def animate(self, on: bool) -> None:
        with self._lock:
            self._bar.animated = on

    def close(self) -> None:
        if self._window:
            _user32.PostMessageW(wintypes.HWND(self._window), _CLOSE, 0, 0)

    def state(self, state: str, level: int, label: str = "") -> None:
        with self._lock:
            if state == "off":
                # A note stays for its time.
                if self._bar.view.state in ("done", "note", "failed"):
                    return
                self._show(View())
            else:
                self._stop_hiding()
                old = self._bar.view
                if old.state not in ("listening", "working"):
                    old = View()
                self._show(View(state, level, old.text, label or old.label))
        self._refresh()

    def hide(self) -> None:
        with self._lock:
            self._stop_hiding()
            if self._bar.view.state != "off":
                self._show(View())
        self._refresh()

    def words(self, text: str) -> None:
        with self._lock:
            if self._bar.view.state != "listening":
                return
            self._show(replace(self._bar.view, text=text))
        self._refresh()

    def done(self) -> None:
        """The words are typed."""
        with self._lock:
            if self._bar.view.state in ("listening", "working"):
                self._show_for(replace(self._bar.view, state="done"), _SHOWN_DONE)
        self._refresh()

    def note(self, text: str, problem: bool = False) -> None:
        with self._lock:
            view = View("failed" if problem else "note", 0, text)
            self._show_for(view, _SHOWN_PROBLEM if problem else _SHOWN)
        self._refresh()

    def _show(self, view: View) -> None:
        self._bar.show(view, time.monotonic())

    def _show_for(self, view: View, seconds: float) -> None:
        self._stop_hiding()
        self._show(view)
        self._hiding = threading.Timer(seconds, self._hide)
        self._hiding.daemon = True
        self._hiding.start()

    def _hide(self) -> None:
        with self._lock:
            if self._hiding is not threading.current_thread():
                return  # something newer is shown
            self._hiding = None
            self._show(View())
        self._refresh()

    def _stop_hiding(self) -> None:
        if self._hiding:
            self._hiding.cancel()
            self._hiding = None

    def _refresh(self) -> None:
        if self._window:
            _user32.PostMessageW(wintypes.HWND(self._window), _REFRESH, 0, 0)

    def _run(self) -> None:
        _user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))  # each screen's own scale
        ready = Bar()  # the first picture takes 10 times as long as the others
        ready.show(View("listening", 0, "ready"), 0)
        ready.picture(APPEAR / 2)
        kind = _Class(proc=self._proc, name=f"{NAME}Panel")
        _user32.RegisterClassW(ctypes.byref(kind))
        window = _user32.CreateWindowExW(
            _NO_FOCUS, f"{NAME}Panel", NAME, _POPUP, 0, 0, 1, 1, None, None, None, None
        )
        if not window:
            log.warning("no panel: %d", ctypes.get_last_error())
            self._ready.set()
            return
        self._window = int(window)
        _user32.SetWindowDisplayAffinity(wintypes.HWND(window), _NOT_IN_CAPTURES)
        self._ready.set()
        message = wintypes.MSG()
        while _user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            _user32.DispatchMessageW(ctypes.byref(message))

    def _handle(self, window: int, message: int, w: int, l: int) -> int:  # noqa: E741
        if message in (_REFRESH, _TIMER):
            try:
                self._paint(window)
            except Exception:
                _user32.KillTimer(wintypes.HWND(window), 1)  # or it would fail 30 times a second
                log.exception("the bar could not be drawn")
            return 0
        if message == _DESTROY:
            _user32.PostQuitMessage(0)
            return 0
        return int(_user32.DefWindowProcW(window, message, w, l))

    def _paint(self, window: int) -> None:
        info = _MonitorInfo(ctypes.sizeof(_MonitorInfo))
        monitor = _user32.MonitorFromWindow(_user32.GetForegroundWindow(), 1)
        _user32.GetMonitorInfoW(monitor, ctypes.byref(info))
        dpi = wintypes.UINT(96)
        _shcore.GetDpiForMonitor(
            wintypes.HANDLE(monitor), 0, ctypes.byref(dpi), ctypes.byref(wintypes.UINT())
        )
        scale = dpi.value / 96
        with self._lock:
            now = time.monotonic()
            bar = copy(self._bar)  # drawn without the lock, which the dictation may be waiting for
        image, moving = bar.picture(now, scale), bar.moving(now)
        if moving:
            _user32.SetTimer(wintypes.HWND(window), 1, _FRAME, None)
        else:
            _user32.KillTimer(wintypes.HWND(window), 1)
        if image is None:
            _user32.ShowWindow(wintypes.HWND(window), 0)
            return
        work = info.work
        x = (work.left + work.right - image.width) // 2
        y = work.bottom - image.height - round((_ABOVE_TASKBAR - HEIGHT) * scale)
        _show_image(window, image, x, y)
        _user32.ShowWindow(wintypes.HWND(window), 8)  # shown without the focus


def _show_image(window: int, image: Image.Image, x: int, y: int) -> None:
    # Windows wants blue first, and each colour already multiplied by its opacity.
    raw = image.convert("RGBa").tobytes("raw", "BGRa")
    header = _BitmapInfo(40, image.width, -image.height, 1, 32)
    bits = ctypes.c_void_p()
    screen = _user32.GetDC(None)
    memory = _gdi32.CreateCompatibleDC(screen)
    bitmap = _gdi32.CreateDIBSection(
        wintypes.HDC(memory), ctypes.byref(header), 0, ctypes.byref(bits), None, 0
    )
    ctypes.memmove(bits, raw, len(raw))
    old = _gdi32.SelectObject(memory, bitmap)
    size, at = wintypes.SIZE(image.width, image.height), wintypes.POINT(x, y)
    blend = _Blend(0, 0, 255, 1)
    _user32.UpdateLayeredWindow(
        wintypes.HWND(window),
        wintypes.HDC(screen),
        ctypes.byref(at),
        ctypes.byref(size),
        wintypes.HDC(memory),
        ctypes.byref(wintypes.POINT()),
        0,
        ctypes.byref(blend),
        2,
    )
    _gdi32.SelectObject(memory, old)
    _gdi32.DeleteObject(bitmap)
    _gdi32.DeleteDC(memory)
    _user32.ReleaseDC(None, screen)
