"""Bawk's window: first steps, settings, words and history. A program of its own, so that its
memory is free again once it is closed. It and the part in the background share only files."""

import ctypes
import logging
import os
import threading
import time
import webbrowser
from collections.abc import Callable
from contextlib import suppress
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any

from bawk import NAME, VERSION, hotkey, links, model, startup
from bawk.program import log_to, only_one
from bawk.record import Record
from bawk.rules.style import Category
from bawk.settings import STYLES, Settings, Store, read_json
from bawk.sound import Meter, Microphone, microphones
from bawk.style.shorts import BUILT_IN
from bawk.text import Place, write
from bawk.window import Frame, own_window, paint_title_bar

log = logging.getLogger("bawk")

_SIMPLE = ("hotkey microphone bar animations learn keep_history off_in_games spelling theme"
           " very_short set_up").split()  # fmt: skip
_MAPS = ("styles", "programs", "snippets", "shorts")
_SAMPLE = {
    Category.PERSONAL: "I don't know yet, but I will let you know tomorrow.",
    Category.WORK: "Thanks for the update, I will look at it at three thirty.",
    Category.EMAIL: "Hi Sarah, thank you for the file. I will read it soon. Best regards, Alex.",
    Category.OTHER: "Remember to order two lamps, no, three lamps.",
}


class Api:
    """What the page can call. Each answer is plain data."""

    def __init__(self, folder: Path) -> None:
        self._folder = folder
        self._store, self._record = Store(folder), Record(folder)
        self._download = model.Download(folder)
        self._meter: _Listening | None = None
        self._frame: Frame | None = None

    # ---- the title bar, which the page draws ----

    def frame(self) -> str:
        return self._frame.state if self._frame else "windows"

    def press(self, name: str) -> None:
        if self._frame and name in ("minimize", "maximize", "close", "top"):
            self._frame.press(name)

    # ---- settings ----

    def state(self) -> dict[str, Any]:
        settings = self._store.load()
        try:
            status = read_json(self._folder / "status.json")
        except OSError:
            status = None
        return {
            "settings": asdict(settings),
            "version": VERSION,
            "store": startup.from_store(),
            "startup": startup.starts_with_windows(),
            "running": isinstance(status, dict),
            "hotkeyProblem": status.get("hotkey", "") if isinstance(status, dict) else "",
            "model": self.model(),
            "styles": {kind: [str(s) for s in styles] for kind, styles in STYLES.items()},
            "examples": _examples(settings),
            "builtIn": BUILT_IN,
            "known": sorted({e["program"] for e in self._record.all() if e.get("program")}),
        }

    def save(self, name: str, value: Any) -> dict[str, Any]:
        if name not in _SIMPLE or type(value) is not type(getattr(Settings(), name)):
            return {"problem": "This can't be saved."}
        if name == "hotkey" and not hotkey.parse(value):
            return {"problem": hotkey.UNKNOWN}
        return self._change(lambda now: replace(now, **{name: value}))

    def _change(
        self, change: Callable[[Settings], Settings], erase: bool = False
    ) -> dict[str, Any]:
        try:
            self._store.change(change)
            if erase:
                self._store.forget_unreadable()
        except OSError as error:
            log.warning("settings not changed: %s", type(error).__name__)
            return {"problem": "The settings file is in use. Nothing was changed, so try again."}
        self._paint(own_window())
        return self.state()

    def _paint(self, window: int) -> None:
        theme = self._store.load().theme
        if window:
            light = theme == "light" or (theme == "system" and startup.windows_is_light())
            paint_title_bar(window, light)

    def put(self, kind: str, key: str, value: str | None) -> dict[str, Any]:
        """Adds or changes one line of a list, or removes it when there is no value."""
        key = key.strip()
        if kind not in _MAPS or not key:
            return {"problem": "Fill in both boxes."}

        def change(now: Settings) -> Settings:
            if kind == "shorts" and value:
                return now.with_short(key, value.strip())
            rest = {k: v for k, v in getattr(now, kind).items() if k.lower() != key.lower()}
            changed: Any = {**rest, key: value} if value else rest
            return replace(now, **{kind: changed})

        return self._change(change)

    def put_word(self, word: str, heard: list[str] | None, old: str = "") -> dict[str, Any]:
        """A name with what it sounds like. None removes it."""
        word = word.strip()
        if not word:
            return {"problem": "Type the word first."}

        def change(now: Settings) -> Settings:
            words = {w: h for w, h in now.words.items() if w not in (word, old)}
            if heard is not None:
                sounds = dict.fromkeys(h.strip() for h in heard if h.strip())
                words[word] = tuple(h for h in sounds if h != word)
            kept = tuple(n for n in now.learned if n not in (f"words:{word}", f"words:{old}"))
            return replace(now, words=words, learned=kept).tidy()

        return self._change(change)

    def forget(self, heard: str) -> dict[str, Any]:
        """An ordinary word that Bawk learned to change."""

        def change(now: Settings) -> Settings:
            left = {h: m for h, m in now.misheard.items() if h != heard}
            kept = tuple(n for n in now.learned if n != f"misheard:{heard}")
            return replace(now, misheard=left, learned=kept)

        return self._change(change)

    def forget_all(self) -> dict[str, Any]:
        return self._change(Settings.forget_all, erase=True)

    def switch_short(self, said: str, on: bool) -> dict[str, Any]:
        def change(now: Settings) -> Settings:
            off = [s for s in now.without_shorts if s != said]
            kept = tuple(n for n in now.learned if n != f"off:{said}")
            return replace(now, without_shorts=tuple(off if on else [*off, said]), learned=kept)

        return self._change(change)

    def start_with_windows(self, on: bool) -> dict[str, Any]:
        if startup.from_store():
            webbrowser.open(links.STARTUP)
        else:
            startup.start_with_windows(on)
        return self.state()

    # ---- the speech model ----

    def model(self) -> dict[str, Any]:
        load = self._download
        return {"state": load.state, "part": load.part, "problem": load.problem}

    def download(self, on: bool) -> dict[str, Any]:
        if on:
            self._download.start()
        else:
            self._download.stop()
        return self.model()

    # ---- the microphone ----

    def microphones(self) -> list[str]:
        try:
            return microphones()
        except Exception as error:
            log.warning("microphones not listed: %s", type(error).__name__)
            return []

    def listen(self, on: bool) -> str:
        """For the level on the page. Nothing is kept. Says what is wrong, or ""."""
        if self._meter:
            self._meter.stop()
            self._meter = None
        if not on:
            return ""
        try:
            self._meter = _Listening(self._store.load().microphone)
        except Exception as error:
            log.warning("microphone not opened: %s", type(error).__name__)
            return "Windows did not let Bawk use a microphone."
        return ""

    def level(self) -> dict[str, Any]:
        if not self._meter:
            return {"level": 0, "heard": False}
        return {"level": self._meter.level, "heard": self._meter.heard}

    # ---- history and links ----

    def history(self) -> list[dict[str, Any]]:
        # As text, since a page can't hold numbers this long exactly.
        return [{**e, "id": str(e.get("id"))} for e in self._record.all()]

    def forget_entry(self, entry_id: str) -> list[dict[str, Any]]:
        with suppress(OSError):  # in use for now: the page shows that it is still there
            self._record.remove(int(entry_id))
        return self.history()

    def clear_history(self) -> list[dict[str, Any]]:
        with suppress(OSError):
            self._record.clear()
        return self.history()

    def open(self, name: str) -> None:
        known = ("HOME", "BUG", "REQUEST", "VERSIONS", "PRIVACY", "MICROPHONE")
        if name in known:
            webbrowser.open(getattr(links, name))

    def open_folder(self) -> None:
        os.startfile(self._folder)

    def notices(self) -> str:
        file = Path(__file__).with_name("data") / "notices.txt"
        return file.read_text(encoding="utf-8") if file.is_file() else ""

    def _close(self) -> None:
        self.listen(False)
        self._download.stop()


def _examples(settings: Settings) -> dict[str, dict[str, str]]:
    """The same sentence in each style, written by the same rules as when dictating."""
    return {
        kind: {style: write(_SAMPLE[kind], settings, Place(kind, style)) for style in styles}
        for kind, styles in STYLES.items()
    }


class _Listening:
    def __init__(self, name: str) -> None:
        self.level, self.heard = 0, False
        self._stopped = threading.Event()
        self._microphone = Microphone(name)
        self._microphone.start()
        self._thread = threading.Thread(target=self._run, name="level", daemon=True)
        self._thread.start()

    def _run(self) -> None:
        meter = Meter()
        while not self._stopped.is_set():
            new = self._microphone.read(0.1)
            self.level = meter.level(new)
            self.heard = self.heard or self.level > 2

    def stop(self) -> None:
        self._stopped.set()
        self._thread.join(2)
        self._microphone.stop()


def _first(patience: float = 10) -> bool:
    """False when the window is open already: then it comes to the front. One that was just
    closed takes a moment to go away, and one that got stuck is not waited for any longer."""
    until = time.monotonic() + patience
    while not only_one(f"{NAME}Window"):
        if window := own_window():
            user32 = ctypes.WinDLL("user32")
            user32.ShowWindow(window, 9)
            user32.SetForegroundWindow(window)
            return False
        if time.monotonic() > until:
            break
        time.sleep(0.2)
    return True


_SIZE, _SMALLEST = (1040, 740), (720, 520)


def _prepare(form: Any, api: Api) -> None:
    """Called by the window when it is made, and again when Windows' colours change."""
    from System.Drawing import Point, Size
    from System.Windows.Forms import FormStartPosition, Screen

    api._paint(form.Handle.ToInt32())
    if api._frame:
        return

    def scaled(scale: float) -> None:
        form.MinimumSize = Size(*(round(side * scale) for side in _SMALLEST))

    api._frame = frame = Frame(form.Handle.ToInt32(), scaled)
    _keep_size(form)

    def drag_by_page(view: Any, args: Any) -> None:
        if not args.IsSuccess:
            return
        try:
            view.CoreWebView2.Settings.IsNonClientRegionSupportEnabled = True
        except Exception as error:  # an old WebView2: the window could not be moved
            log.warning("Windows keeps the title bar: %s", type(error).__name__)
            frame.give_back()

    form.webview.CoreWebView2InitializationCompleted += drag_by_page
    room = Screen.FromHandle(form.Handle).WorkingArea
    wide, high = min(form.Width, room.Width), min(form.Height, room.Height)
    form.StartPosition = FormStartPosition.Manual
    form.Size = Size(wide, high)
    form.Location = Point(
        room.X + (room.Width - wide) // 2,
        room.Y + (room.Height - high) // 2,
    )


def _keep_size(form: Any) -> None:
    """After it was maximized or minimized, WinForms would size the window for a title bar from
    Windows, and it would grow each time. Windows remembers the size rightly by itself."""
    import clr
    from System import Enum
    from System.Reflection import BindingFlags
    from System.Windows.Forms import Form

    kind, hidden = clr.GetClrType(Form), BindingFlags.Instance | BindingFlags.NonPublic
    # The name in .NET Framework, and in the newer .NET.
    for name in ("restoredWindowBoundsSpecified", "_restoredWindowBoundsSpecified"):
        if field := kind.GetField(name, hidden):
            form.Resize += lambda *_: field.SetValue(form, Enum.ToObject(field.FieldType, 0))
            return


def main(folder: Path) -> int:
    import webview
    from webview.platforms.winforms import BrowserView

    log_to(folder, "window.log")
    if not _first():
        return 0
    api = Api(folder)
    # It would follow Windows' own look, at the start and whenever that changes.
    setattr(  # noqa: B010
        BrowserView.BrowserForm,
        "update_title_bar_theme",
        lambda form: _prepare(form, api),
    )
    page = Path(__file__).with_name("ui") / "index.html"
    webview.create_window(
        NAME,
        str(page),
        js_api=api,
        width=_SIZE[0],
        height=_SIZE[1],
        min_size=_SMALLEST,
        background_color="#121212",
        text_select=True,
    )
    try:
        webview.start(gui="edgechromium", private_mode=True)
    except Exception:
        log.exception("the window could not be opened")
        text = (
            "Bawk's window needs Microsoft Edge WebView2, which is missing on this PC.\n\n"
            "Get it from microsoft.com (search for WebView2), then open Bawk again."
        )
        ctypes.WinDLL("user32").MessageBoxW(None, text, NAME, 0x40)
        return 1
    finally:
        api._close()
    return 0
