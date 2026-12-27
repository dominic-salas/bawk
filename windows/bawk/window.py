"""The window in front: which program it is, whether it is a game, and whether keys reach it.

A game is only looked at from outside, through Windows' own lists. Nothing is opened, so an
anti-cheat has nothing to object to."""

import ctypes
import re
from collections.abc import Callable, Mapping
from ctypes import wintypes
from dataclasses import dataclass

from bawk import NAME
from bawk.rules.style import Category

_user32 = ctypes.WinDLL("user32", use_last_error=True)
_kernel32 = ctypes.WinDLL("kernel32")
_advapi32 = ctypes.WinDLL("advapi32")
_ntdll = ctypes.WinDLL("ntdll")
_comctl32 = ctypes.WinDLL("comctl32")
_dwmapi = ctypes.WinDLL("dwmapi")
_user32.GetForegroundWindow.restype = wintypes.HWND
_user32.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
_user32.FindWindowExW.restype = wintypes.HWND
_user32.FindWindowExW.argtypes = (wintypes.HWND, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR)
_user32.GetClassNameW.argtypes = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
_user32.GetWindowTextW.argtypes = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
_kernel32.OpenProcess.restype = wintypes.HANDLE
_kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
_dwmapi.DwmSetWindowAttribute.argtypes = (
    wintypes.HWND,
    wintypes.DWORD,
    ctypes.c_void_p,
    wintypes.DWORD,
)
_advapi32.OpenProcessToken.argtypes = (
    wintypes.HANDLE,
    wintypes.DWORD,
    ctypes.POINTER(wintypes.HANDLE),
)
_FOLLOW = ctypes.WINFUNCTYPE(
    ctypes.c_ssize_t,
    wintypes.HWND,
    wintypes.UINT,
    wintypes.WPARAM,
    wintypes.LPARAM,
    ctypes.c_size_t,
    ctypes.c_size_t,
)
_comctl32.SetWindowSubclass.argtypes = (
    wintypes.HWND,
    _FOLLOW,
    ctypes.c_size_t,
    ctypes.c_size_t,
)
_comctl32.RemoveWindowSubclass.argtypes = (wintypes.HWND, _FOLLOW, ctypes.c_size_t)
_comctl32.DefSubclassProc.restype = ctypes.c_ssize_t
_comctl32.DefSubclassProc.argtypes = (
    wintypes.HWND,
    wintypes.UINT,
    wintypes.WPARAM,
    wintypes.LPARAM,
)
_user32.SetWindowPos.argtypes = (wintypes.HWND, wintypes.HWND, *(ctypes.c_int,) * 4, wintypes.UINT)
_user32.IsZoomed.argtypes = _user32.GetDpiForWindow.argtypes = (wintypes.HWND,)
_user32.PostMessageW.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)

# What the buttons of a title bar tell a window, and a press on its top edge.
_BUTTONS = {"minimize": 0xF020, "maximize": 0xF030, "restore": 0xF120, "close": 0xF060}
_SIZE_FROM_TOP = 0xF003

OFF_HERE = "off"
_PROGRAMS = {
    Category.EMAIL: "olk.exe outlook.exe hxoutlook.exe thunderbird.exe betterbird.exe"
    " mailspring.exe",
    Category.PERSONAL: "discord.exe discordptb.exe discordcanary.exe vesktop.exe whatsapp.exe"
    " whatsapp.root.exe telegram.exe signal.exe messenger.exe phoneexperiencehost.exe",
    Category.WORK: "slack.exe ms-teams.exe teams.exe zoom.exe webexmta.exe",
}
_KIND = {name: kind for kind, names in _PROGRAMS.items() for name in names.split()}
_TERMINALS = set(
    "windowsterminal.exe conhost.exe openconsole.exe cmd.exe powershell.exe pwsh.exe"
    " wezterm-gui.exe alacritty.exe mintty.exe putty.exe".split()
)
_BROWSERS = {"chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe", "vivaldi.exe"}
_MAIL_SITES = {"Gmail", "Outlook", "Proton Mail", "Yahoo Mail", "iCloud Mail"}
_CHAT_SITES = re.compile(
    r"(?:\(\d+\) )?(?:Discord|WhatsApp(?: Web)?|Telegram(?: Web)?|Messenger|Google Messages.*"
    r"|Messages for web|Chats|Instagram • (?:Messages|Chats|Direct))"
)
_WORK_SITES = re.compile(r"(?:\(\d+\) )?(?:Slack|Microsoft Teams|Google Chat)")
_BETWEEN = re.compile(r"\s+[-\u2013\u2014|]\s+")  # the parts of a browser's title

_GAME_FOLDERS = re.compile(
    r"\\(?:steamapps\\common|riot games|xboxgames|epic games|ea games|roblox\\versions"
    r"|gog galaxy\\games|gog games|ubisoft game launcher\\games)\\"
)
_NOT_THE_GAME = ("wallpaper_engine", "riot client", "launcher", "steamworks shared", "robloxstudio")
_GAME_FILES = set(
    "valorant-win64-shipping.exe fortniteclient-win64-shipping.exe minecraft.windows.exe"
    " robloxplayerbeta.exe overwatch.exe r5apex.exe gta5.exe rocketleague.exe cs2.exe dota2.exe"
    " genshinimpact.exe wow.exe".split()
) | {"league of legends.exe"}
_CALL_OF_DUTY = re.compile(r"cod([-\d][-\w]*)?\.exe")
_MINECRAFT = ("minecraft", "microsoft.4297127d64ec6", "prismlauncher", "modrinth", "multimc")


@dataclass(frozen=True)
class Front:
    """A window, by its handle, the file of its program in small letters, and its title."""

    handle: int = 0
    path: str = ""
    title: str = ""
    games_too: bool = False  # the person wants Bawk in games as well

    @property
    def program(self) -> str:
        return self.path.rpartition("\\")[2]

    @property
    def game(self) -> bool:
        # A program that Windows will not name is treated as one.
        unknown = bool(self.handle and not self.path)
        return not self.games_too and (unknown or _is_game(self.path))

    def category(self, chosen: Mapping[str, str]) -> Category:
        """What the person chose for this program, or else what it is known as."""
        if (mine := chosen.get(self.program)) in list(Category):
            return Category(mine)
        if self.program in _BROWSERS:
            parts = _BETWEEN.split(self.title)
            if _MAIL_SITES.intersection(parts):
                return Category.EMAIL
            for kind, sites in ((Category.PERSONAL, _CHAT_SITES), (Category.WORK, _WORK_SITES)):
                # Slack puts its name last, Discord first.
                if any(sites.fullmatch(part.strip()) for part in [*parts[:2], *parts[-2:]]):
                    return kind
        return _KIND.get(self.program, Category.OTHER)

    @property
    def terminal(self) -> bool:
        return self.program in _TERMINALS


def _is_game(path: str) -> bool:
    name = path.rpartition("\\")[2]
    if name in _GAME_FILES or _CALL_OF_DUTY.fullmatch(name):
        return True
    if name.startswith("java") and any(part in path for part in _MINECRAFT):
        return True
    found = _GAME_FOLDERS.search(path)
    return bool(found) and not any(part in path for part in _NOT_THE_GAME)


def game_running() -> bool:
    """Whether any program is a game, in front or not."""
    running, size = (wintypes.DWORD * 4096)(), wintypes.DWORD()
    if not _kernel32.K32EnumProcesses(running, ctypes.sizeof(running), ctypes.byref(size)):
        return False
    count = size.value // ctypes.sizeof(wintypes.DWORD)
    return any(_is_game(_image_path(pid).lower()) for pid in running[:count] if pid)


def in_front(games_too: bool = False) -> Front:
    handle = int(_user32.GetForegroundWindow() or 0)
    if not handle:
        return Front()
    title = ctypes.create_unicode_buffer(512)
    _user32.GetWindowTextW(handle, title, 512)
    return Front(handle, _image_path(_process_of(handle)).lower(), title.value, games_too)


def handle_in_front() -> int:
    return int(_user32.GetForegroundWindow() or 0)


def own_window() -> int:
    """Bawk's settings window. A folder named Bawk can be open under the same title."""
    found, kind = 0, ctypes.create_unicode_buffer(64)
    while found := int(_user32.FindWindowExW(None, found or None, None, NAME) or 0):
        _user32.GetClassNameW(found, kind, 64)
        if kind.value.startswith("WindowsForms"):
            return found
    return 0


def paint_title_bar(handle: int, light: bool) -> None:
    """In the colours of the page: the window's edge, and the title bar if Windows draws it.
    Windows 10 knows only light and dark."""
    dark, ground = ctypes.c_int(not light), ctypes.c_uint(0xF2F4F4 if light else 0x121212)
    for what, value in ((20, dark), (35, ground)):
        _dwmapi.DwmSetWindowAttribute(handle, what, ctypes.byref(value), 4)


class Frame:
    """A window that draws its own title bar and keeps the rest of Windows' frame, so that
    snapping, the borders to size it by, its shadow and its animations stay. It also keeps its
    size to the eye on a screen with another scale. To be made by the window's own thread, and
    kept for as long as the window is there."""

    def __init__(self, handle: int, scaled: Callable[[float], None]) -> None:
        self._handle, self._scaled = handle, scaled
        self._title_bar = False  # Windows' own
        self._answer = _FOLLOW(self._follow)
        _comctl32.SetWindowSubclass(handle, self._answer, 1, 0)
        self._measure()

    @property
    def state(self) -> str:
        """windows (which draws the title bar), maximized or normal."""
        if self._title_bar:
            return "windows"
        return "maximized" if _user32.IsZoomed(self._handle) else "normal"

    def give_back(self) -> None:
        """Windows draws the title bar again."""
        self._title_bar = True
        self._measure()

    def press(self, name: str) -> None:
        """A button of the title bar, or its top edge. Windows does the rest, as with its own."""
        if name == "maximize" and _user32.IsZoomed(self._handle):
            name = "restore"
        what = _SIZE_FROM_TOP if name == "top" else _BUTTONS[name]
        _user32.PostMessageW(self._handle, 0x112, what, 0)

    def _measure(self) -> None:
        # The frame has changed; size, place and order have not.
        _user32.SetWindowPos(self._handle, None, 0, 0, 0, 0, 0x37)

    def _follow(self, window: int, message: int, w: int, l: int, *_: int) -> int:  # noqa: E741
        if message == 0x83 and w and not self._title_bar:  # how much of it is the page's
            room = wintypes.RECT.from_address(l)
            top = room.top
            answer = int(_comctl32.DefSubclassProc(window, message, w, l))
            room.top = top + (_overhang(window) if _user32.IsZoomed(window) else 0)
            return answer
        if message == 0x02E0:  # another scale, and where Windows wants the window now
            self._scaled((w & 0xFFFF) / 96)
            to = wintypes.RECT.from_address(l)
            _user32.SetWindowPos(
                window, None, to.left, to.top, to.right - to.left, to.bottom - to.top, 0x14
            )
            return 0
        if message == 0x112 and w == _SIZE_FROM_TOP:
            if not any(_user32.GetAsyncKeyState(button) & 0x8000 for button in (1, 2)):
                return 0  # let go already: the window would stick to the mouse
            _user32.ReleaseCapture()  # the page has the mouse, since the press was on it
        if message == 0x82:  # the window is gone
            _comctl32.RemoveWindowSubclass(window, self._answer, 1)
        return int(_comctl32.DefSubclassProc(window, message, w, l))


def _overhang(window: int) -> int:
    """How far a maximized window reaches over the top of the screen."""
    dpi = _user32.GetDpiForWindow(window)
    return sum(_user32.GetSystemMetricsForDpi(part, dpi) for part in (33, 92))


def takes_keys(handle: int) -> bool:
    """False for the window of a program run as administrator: Windows drops keys sent to it
    by a normal program, and does not say so."""
    process = _kernel32.OpenProcess(0x1000, False, _process_of(handle))  # to ask what it is
    if not process:
        return False
    token = wintypes.HANDLE()
    readable = bool(_advapi32.OpenProcessToken(process, 0x8, ctypes.byref(token)))
    if readable:
        _kernel32.CloseHandle(token)
    _kernel32.CloseHandle(process)
    return readable


class _LastInput(ctypes.Structure):
    _fields_ = [("size", wintypes.UINT), ("tick", wintypes.DWORD)]


def last_input() -> int:
    """When a key or the mouse was last used, in Windows' own milliseconds."""
    info = _LastInput(ctypes.sizeof(_LastInput), 0)
    _user32.GetLastInputInfo(ctypes.byref(info))
    return int(info.tick)


def _process_of(handle: int) -> int:
    pid = wintypes.DWORD()
    _user32.GetWindowThreadProcessId(handle, ctypes.byref(pid))
    return int(pid.value)


class _Name(ctypes.Structure):
    _fields_ = [
        ("length", wintypes.USHORT),
        ("room", wintypes.USHORT),
        ("text", ctypes.c_void_p),
    ]


class _ImageOf(ctypes.Structure):
    _fields_ = [("pid", ctypes.c_void_p), ("name", _Name)]


def is_terminal(pid: int) -> bool:
    return _image_path(pid).lower().rpartition("\\")[2] in _TERMINALS


def _image_path(pid: int) -> str:
    """A program's file, from Windows' own list: the program itself is not touched. It starts
    with the disk's device name, which is enough here."""
    text = ctypes.create_unicode_buffer(1024)
    ask = _ImageOf(pid, _Name(0, ctypes.sizeof(text), ctypes.addressof(text)))
    # 88: the image of a process id
    if _ntdll.NtQuerySystemInformation(88, ctypes.byref(ask), ctypes.sizeof(ask), None):
        return ""
    return ctypes.wstring_at(text, ask.name.length // 2)
