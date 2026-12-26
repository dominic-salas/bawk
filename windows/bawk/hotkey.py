"""The key combination that starts and stops dictation. A short press switches; holding it down
listens for as long as it is held."""

import ctypes
import logging
import queue
import threading
import time
from collections.abc import Callable
from ctypes import wintypes

log = logging.getLogger("bawk")

_MODIFIERS = {"alt": 1, "ctrl": 2, "shift": 4, "win": 8}
_NO_REPEAT, _PRESSED, _CHANGE, _QUIT = 0x4000, 0x312, 0x8001, 0x12
_NAMED = {"space": 0x20, "insert": 0x2D, "pause": 0x13, "home": 0x24, "end": 0x23}
_ALONE = {"pause", *(f"f{n}" for n in range(1, 25))}  # these need no Ctrl or Alt beside them
HELD = 0.4  # seconds: longer than this was not just a press
TAKEN = "Another program already uses this shortcut. Pick a different one."
UNKNOWN = "Use Ctrl, Alt, Shift or Win together with one more key."


def parse(keys: str) -> tuple[int, int] | None:
    """The modifiers and key of "ctrl+alt+b" or "f9"."""
    *held, last = keys.lower().replace(" ", "").split("+")
    if any(key not in _MODIFIERS for key in held):
        return None
    if set(held) <= {"shift"} and last not in _ALONE:  # it would be missed when typing
        return None
    if len(last) == 1 and last.isascii() and last.isalnum():
        code = ord(last.upper())
    elif last in _NAMED:
        code = _NAMED[last]
    elif last[:1] == "f" and last[1:].isdigit() and 1 <= int(last[1:]) <= 24:
        code = 0x6F + int(last[1:])
    else:
        return None
    return sum({_MODIFIERS[key] for key in held}), code


def _try(work: Callable[..., None], *values: float) -> None:
    """One failure must not end the thread that waits for the shortcut."""
    try:
        work(*values)
    except Exception as error:
        log.error("shortcut failed: %s", type(error).__name__)


class Hotkey:
    """`pressed` and `released` are called from a thread of its own, and `released` gets how long
    the keys were down."""

    def __init__(self, pressed: Callable[[], None], released: Callable[[float], None]) -> None:
        self._pressed, self._released = pressed, released
        self._wanted: queue.SimpleQueue[tuple[str, queue.SimpleQueue[str]]] = queue.SimpleQueue()
        self._ready = threading.Event()
        self._id = 0
        threading.Thread(target=self._run, name="hotkey", daemon=True).start()
        self._ready.wait(5)

    def use(self, keys: str) -> str:
        """Says what is wrong with these keys, or "" when they work now. Raises queue.Empty
        when the old ones are held down too long to change them."""
        answer: queue.SimpleQueue[str] = queue.SimpleQueue()
        self._wanted.put((keys, answer))
        ctypes.WinDLL("user32").PostThreadMessageW(self._id, _CHANGE, 0, 0)
        return answer.get(timeout=5)

    def close(self) -> None:
        ctypes.WinDLL("user32").PostThreadMessageW(self._id, _QUIT, 0, 0)

    def _run(self) -> None:
        user32 = ctypes.WinDLL("user32")
        message = wintypes.MSG()
        user32.PeekMessageW(ctypes.byref(message), None, 0, 0, 0)  # makes the thread's queue
        self._id = ctypes.WinDLL("kernel32").GetCurrentThreadId()
        self._ready.set()
        code = 0
        while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            if message.message == _CHANGE:
                keys, answer = self._wanted.get()
                user32.UnregisterHotKey(None, 1)
                combination = parse(keys)
                if not combination:
                    answer.put(UNKNOWN)
                    continue
                code = combination[1]
                works = user32.RegisterHotKey(None, 1, combination[0] | _NO_REPEAT, code)
                answer.put("" if works else TAKEN)
            elif message.message == _PRESSED:
                began = time.monotonic()
                _try(self._pressed)
                while user32.GetAsyncKeyState(code) & 0x8000:
                    time.sleep(0.01)
                held = time.monotonic() - began
                _try(self._released, held)
        user32.UnregisterHotKey(None, 1)
