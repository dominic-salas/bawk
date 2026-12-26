"""Bawk.exe               starts Bawk and opens its window; when it already runs, only the window
Bawk.exe --background  starts it without the window, as Windows does
Bawk.exe --quit        ends it
Bawk.exe --window      only the window (used by Bawk itself)
Bawk.exe --reader      only the speech model (used by Bawk itself)
Any of them takes --data FOLDER, for another place to keep everything."""

import ctypes
import os
import sys
from pathlib import Path

from bawk import NAME

OLDEST_BUILD = 17763
LEAST_MEMORY = 3_800_000  # kilobytes


def data_folder() -> Path:
    if "--data" in sys.argv:
        return Path(sys.argv[sys.argv.index("--data") + 1])
    from bawk.startup import store_folder

    return store_folder() or Path(os.environ["LOCALAPPDATA"]) / NAME


def _too_old() -> str:
    """Why Bawk can't run on this PC, in words for the person, or nothing."""
    if sys.getwindowsversion().build < OLDEST_BUILD:
        return "Bawk needs Windows 11, or Windows 10 version 1809 or newer."
    memory = ctypes.c_uint64()
    ctypes.WinDLL("kernel32").GetPhysicallyInstalledSystemMemory(ctypes.byref(memory))
    if 0 < memory.value < LEAST_MEMORY:
        return "Bawk needs at least 4 GB of memory for its speech model."
    return ""


def main() -> int:
    if sys.argv[1:2] == ["--reader"]:
        from bawk import reader

        reader.main(Path(sys.argv[2]), Path(sys.argv[3]))
        return 0
    if "--quit" in sys.argv:
        from bawk.tray import quit_and_wait

        return 0 if quit_and_wait() else 1
    if too_old := _too_old():
        ctypes.WinDLL("user32").MessageBoxW(None, too_old, NAME, 0x40)
        return 1
    if "--window" in sys.argv:
        from bawk import app

        return app.main(data_folder())

    from bawk import program

    # The Store's version starts with Windows through a program of its own: it takes no arguments.
    quiet = "--background" in sys.argv or Path(sys.executable).stem.lower() == "bawkbackground"
    return program.main(data_folder(), opens_window=not quiet)


if __name__ == "__main__":
    sys.exit(main())
