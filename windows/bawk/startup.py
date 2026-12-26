"""Starting with Windows. The version from the Microsoft Store has its own switch in Windows'
settings; the other one has a line in the person's own part of the registry."""

import ctypes
import os
import subprocess
import sys
from pathlib import Path

from bawk import NAME

_RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
_LOOK = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
_NO_PACKAGE = 15700


def from_store() -> bool:
    length = ctypes.c_uint32()
    kernel32 = ctypes.WinDLL("kernel32")
    return bool(kernel32.GetCurrentPackageFullName(ctypes.byref(length), None) != _NO_PACKAGE)


def store_folder() -> Path | None:
    """Where the version from the Store keeps things. Windows would quietly move files away from
    the usual place, where the person could not find them, and it removes these with Bawk."""
    if not from_store():
        return None
    size = ctypes.c_uint32(256)
    name = ctypes.create_unicode_buffer(size.value)
    if ctypes.WinDLL("kernel32").GetCurrentPackageFamilyName(ctypes.byref(size), name):
        return None
    return Path(os.environ["LOCALAPPDATA"]) / "Packages" / name.value / "LocalState"


def _command() -> str:
    program = [sys.executable] if getattr(sys, "frozen", False) else [sys.executable, "-m", "bawk"]
    return subprocess.list2cmdline([*program, "--background"])


def starts_with_windows() -> bool:
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN) as key:
            return bool(winreg.QueryValueEx(key, NAME)[0])
    except OSError:
        return False


def windows_is_light() -> bool:
    """Which of the two looks Windows gives to programs."""
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _LOOK) as key:
            return bool(winreg.QueryValueEx(key, "AppsUseLightTheme")[0])
    except OSError:
        return True


def start_with_windows(on: bool) -> None:
    import winreg

    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, _RUN) as key:
        if on:
            winreg.SetValueEx(key, NAME, 0, winreg.REG_SZ, _command())
        elif starts_with_windows():
            winreg.DeleteValue(key, NAME)
