"""Types text into the window in front, as if it came from a keyboard.

The clipboard is left alone. It stops if another window comes in front, so that the rest
never ends up somewhere it was not meant for."""

import ctypes
import time
from collections.abc import Callable
from ctypes import wintypes

from bawk.window import handle_in_front, takes_keys

_KEYBOARD, _KEYUP, _UNICODE = 1, 0x2, 0x4
_SHIFT, _CTRL, _ALT, _LWIN, _RWIN = 0x10, 0x11, 0x12, 0x5B, 0x5C
_ENTER, _BACKSPACE, _ESCAPE = 0x0D, 0x08, 0x1B
_AT_ONCE = 16  # characters: more at a time and some programs drop a few
_PAUSE = 0.008
_BETWEEN_MESSAGES = 0.12
_LET_GO = 1.5  # seconds to wait for a held Shift, Ctrl, Alt or Windows key

Event = tuple[int, int, int]  # virtual key, scan code or character, flags
ENTER: list[Event] = [(_ENTER, 0x1C, 0), (_ENTER, 0x1C, _KEYUP)]
# Shift is let go on its own, a moment later: a program may ask about it only when it gets to
# the Enter.
NEW_LINE: list[Event] = [(_SHIFT, 0x2A, 0), *ENTER]
SHIFT_UP: list[Event] = [(_SHIFT, 0x2A, _KEYUP)]
BACK: list[Event] = [(_BACKSPACE, 0x0E, 0), (_BACKSPACE, 0x0E, _KEYUP)]


class _MouseInput(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class _KeyboardInput(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class _InputUnion(ctypes.Union):
    _fields_ = [("mi", _MouseInput), ("ki", _KeyboardInput)]


class _Input(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _InputUnion)]


_user32 = ctypes.WinDLL("user32", use_last_error=True)


def pieces(text: str) -> list[str]:
    """Groups of characters to send at once, with each new line on its own."""
    found: list[str] = []
    for n, line in enumerate(text.split("\n")):
        found += ["\n"] if n else []
        found += [line[i : i + _AT_ONCE] for i in range(0, len(line), _AT_ONCE)]
    return found


def events_for(piece: str) -> list[Event]:
    """A new line is Shift+Enter, which sends no chat message."""
    if piece == "\n":
        return NEW_LINE
    events: list[Event] = []
    for character in piece:
        coded = character.encode("utf-16-le")
        units = [int.from_bytes(coded[i : i + 2], "little") for i in range(0, len(coded), 2)]
        for flags in (_UNICODE, _UNICODE | _KEYUP):
            events += [(0, unit, flags) for unit in units]
    return events


def _send(events: list[Event]) -> bool:
    inputs = (_Input * len(events))()
    for item, (key, code, flags) in zip(inputs, events, strict=True):
        item.type = _KEYBOARD
        item.u.ki.wVk, item.u.ki.wScan, item.u.ki.dwFlags = key, code, flags
    return int(_user32.SendInput(len(inputs), inputs, ctypes.sizeof(_Input))) == len(events)


def _holding() -> bool:
    """A key is down that would turn letters into shortcuts."""
    return any(
        _user32.GetAsyncKeyState(key) & 0x8000 for key in (_SHIFT, _CTRL, _ALT, _LWIN, _RWIN)
    )


def escape_pressed() -> bool:
    return bool(_user32.GetAsyncKeyState(_ESCAPE) & 0x8000)


def _always() -> bool:
    return True


class Keyboard:
    def __init__(
        self,
        send: Callable[[list[Event]], bool] = _send,
        front: Callable[[], int] = handle_in_front,
        holding: Callable[[], bool] = _holding,
        allowed: Callable[[int], bool] = takes_keys,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._send, self._front, self._holding = send, front, holding
        self._allowed, self._sleep = allowed, sleep

    def type(
        self, text: str, window: int, messages: bool = False, safe: Callable[[], bool] = _always
    ) -> int:
        """How many characters went into this window: all, unless something came in between.
        With `messages` each line is sent as a chat message of its own. `safe` is asked before
        every few letters, since the cursor can go to a password box meanwhile."""
        if not self._ready(window):
            return 0
        typed = 0
        for piece in pieces(text):
            # The window is looked at last: the program can take a second to say what box it is.
            if not safe() or not self._still(window):
                return typed
            enter = messages and piece == "\n"
            sent = self._send(ENTER if enter else events_for(piece))
            self._sleep(_BETWEEN_MESSAGES if enter else _PAUSE)
            if piece == "\n" and not enter:
                self._send(SHIFT_UP)
                self._sleep(_PAUSE)
            if not sent:
                return typed
            typed += len(piece)
        if messages and safe() and self._still(window):
            self._send(ENTER)
        return typed

    def erase(self, count: int, window: int, safe: Callable[[], bool] = _always) -> int:
        """Takes back this many characters left of the cursor. Says how many it took: all,
        unless something came in between."""
        if not self._ready(window):
            return 0
        erased = 0
        while erased < count:
            some = min(count - erased, _AT_ONCE)
            if not safe() or not self._still(window) or not self._send(BACK * some):
                break
            self._sleep(_PAUSE)
            erased += some
        return erased

    def _ready(self, window: int) -> bool:
        if not window or not self._allowed(window):
            return False
        for _ in range(int(_LET_GO / 0.05)):
            if not self._holding():
                break
            self._sleep(0.05)
        return True

    def _still(self, window: int) -> bool:
        return self._front() == window and not self._holding()
