"""Whether the speech model can stay in memory while nobody dictates, so that the next words come at
once. Not on a small PC, not while a game runs, and not when memory is nearly gone."""

import ctypes
from collections.abc import Callable

from bawk.window import game_running

_GB = 1024**3
_SMALL = 7 * _GB  # a PC sold with 8 GB shows a little less
_NEARLY_OUT, _ENOUGH = 1 * _GB, 3 * _GB  # far apart, or the model would come and go
_LOOKS = 2  # in a row, so that a short peak does not count


class _Memory(ctypes.Structure):
    _fields_ = [
        ("size", ctypes.c_uint32),
        ("load", ctypes.c_uint32),
        ("total", ctypes.c_uint64),
        ("free", ctypes.c_uint64),
        ("rest", ctypes.c_uint64 * 5),
    ]


def memory() -> tuple[int, int]:
    """All of it, and what is free, in bytes. Nothing when Windows does not say."""
    found = _Memory(size=ctypes.sizeof(_Memory))
    ctypes.WinDLL("kernel32").GlobalMemoryStatusEx(ctypes.byref(found))
    return int(found.total), int(found.free)


class Room:
    def __init__(
        self,
        game: Callable[[], bool] = game_running,
        memory: Callable[[], tuple[int, int]] = memory,
    ) -> None:
        self._game, self._memory = game, memory
        self._short, self._looks = False, 0

    def enough(self) -> bool:
        """Called now and then."""
        total, free = self._memory()
        if total < _SMALL:
            return False
        turns = free > _ENOUGH if self._short else free < _NEARLY_OUT
        self._looks = self._looks + 1 if turns else 0
        if self._looks == _LOOKS:
            self._short, self._looks = not self._short, 0
        return not self._short and not self._game()
