"""The part that is always there: the shortcut, the icon near the clock, the bar and dictation."""

import ctypes
import logging
import os
import queue
import subprocess
import sys
import threading
import webbrowser
from collections.abc import Iterable
from ctypes import wintypes
from logging.handlers import RotatingFileHandler
from pathlib import Path

from bawk import NAME, VERSION, com, hotkey, links, model
from bawk.field import Fields
from bawk.hotkey import Hotkey
from bawk.keyboard import Keyboard, escape_pressed
from bawk.panel import Panel
from bawk.record import Record
from bawk.room import Room
from bawk.rules.style import Category
from bawk.session import LISTENING, Session
from bawk.settings import NAMES, Settings, Store, write_json
from bawk.sound import Microphone
from bawk.speech import Speech
from bawk.tray import Tray
from bawk.window import Front, in_front, last_input

log = logging.getLogger("bawk")
_ALREADY_RUNNING = 183
_LOOK_EVERY = 0.7  # seconds between looks at the settings
_REST_EVERY = 30.0  # seconds between looks for a game or too little memory
_LABELS = {Category.PERSONAL: "chat", Category.WORK: "work", Category.EMAIL: "email"}


def log_to(folder: Path, name: str) -> None:
    """What went wrong, without any words that were said. It never leaves this PC."""
    folder.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(folder / name, maxBytes=200_000, backupCount=1)
    logging.basicConfig(
        level=logging.INFO, handlers=[handler], format="%(asctime)s %(levelname)s %(message)s"
    )
    logging.getLogger("comtypes").setLevel(logging.WARNING)


def only_one(name: str) -> int:
    """Something to keep for as long as this runs, or 0 when another one already does."""
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    mutex = kernel32.CreateMutexW(None, False, f"Local\\{name}")
    if ctypes.get_last_error() != _ALREADY_RUNNING:
        return int(mutex)
    kernel32.CloseHandle(wintypes.HANDLE(mutex))
    return 0


def start(arguments: Iterable[str]) -> None:
    program = [sys.executable] if getattr(sys, "frozen", False) else [sys.executable, "-m", "bawk"]
    subprocess.Popen([*program, *arguments])


class _Watcher:
    """Passes what happens on to the bar and to the history."""

    def __init__(self, folder: Path) -> None:
        self.settings = Settings()
        self._panel = Panel()
        self._panel.start()
        self._record = Record(folder)
        self._before = "off"

    def use(self, settings: Settings) -> None:
        self.settings = settings
        self._panel.animate(settings.animations)

    def front(self) -> Front:
        return in_front(games_too=not self.settings.off_in_games)

    def look(self) -> None:
        """A game can come in front while the bar is there."""
        if self._before != "off" and in_front().game:
            self._panel.hide()

    def state(self, state: str, level: int) -> None:
        # The microphone takes half a second to wake. The bar appears when it hears.
        waking = state == LISTENING and self._before != state
        self._before = state
        if waking or not self.settings.bar and state != "off":
            return
        if in_front().game:  # nothing may be in its way
            self._panel.hide()
            return
        label = ""
        if state == LISTENING:
            label = _LABELS.get(self.front().category(self.settings.programs), "")
        self._panel.state(state, level, label)

    def words(self, text: str) -> None:
        if self.settings.preview and not in_front().game:
            self._panel.words(text)

    def typed(self, text: str, front: Front) -> None:
        if self.settings.keep_history and text.strip():
            try:
                self._record.add(text.strip(), front.program)
            except OSError as error:
                log.warning("not in the history: %s", type(error).__name__)

    def done(self, note: str) -> None:
        if note:
            self._panel.note(note)
        else:
            self._panel.done()

    def failed(self, title: str, why: str) -> None:
        log.info("%s: %s", title, why)
        # Also without the bar: a problem has to be seen. But never over a game.
        if not in_front().game:
            self._panel.note(f"{title}. {why}", problem=True)

    def close(self) -> None:
        self._panel.close()


def _muted() -> bool:
    """Whether Windows has the microphone muted. It is never unmuted from here."""
    com.load()
    import comtypes
    from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume

    comtypes.CoInitialize()  # type: ignore[no-untyped-call]
    try:
        microphone = AudioUtilities.GetMicrophone()
        if microphone is None:
            return False  # opening it says what is wrong
        volume = microphone.Activate(IAudioEndpointVolume._iid_, comtypes.CLSCTX_ALL, None)
        return bool(volume.QueryInterface(IAudioEndpointVolume).GetMute())
    except Exception as error:  # COM has errors of its own kind
        log.warning("mute not readable: %s", type(error).__name__)
        return False


def main(folder: Path, opens_window: bool) -> int:
    window = ["--window", "--data", str(folder)]
    log_to(folder, "bawk.log")
    mutex = only_one(NAME)
    if not mutex:
        if opens_window:
            start(window)
        return 0
    log.info("Bawk %s", VERSION)

    store = Store(folder)
    watcher = _Watcher(folder)
    watcher.use(store.load())
    fields = Fields()
    session = Session(
        store,
        Speech(model.folder(folder), folder / NAMES),
        fields,
        Keyboard(),
        watcher,
        watcher.front,
        lambda: not watcher.settings.microphone and _muted(),
        last_input,
        escape_pressed,
    )
    # Before the first use, or that one would miss the first words.
    warming = [threading.Thread(target=warm) for warm in (_muted, Microphone.warm, fields.warm)]
    for thread in warming:
        thread.start()
    for thread in warming:
        thread.join()

    def released(held: float) -> None:
        if held >= hotkey.HELD and session.state == LISTENING:
            session.stop()

    keys = Hotkey(session.toggle, released)
    ending, room = threading.Event(), Room()

    def rest() -> None:
        while not ending.is_set():
            try:
                session.rest(room.enough() and watcher.settings.stay_ready)
            except Exception as error:  # such as no memory left: the next look may go well
                log.warning("not made ready: %s", type(error).__name__)
            ending.wait(_REST_EVERY)

    def follow_settings() -> None:
        """The window changes them in the file."""
        used, there = "", None
        while not ending.is_set():
            watcher.look()
            try:
                now = (folder / "settings.json").stat().st_mtime_ns
            except OSError:
                now = 0
            if now != there:
                there, settings = now, store.load()
                watcher.use(settings)
                if settings.hotkey != used:
                    try:
                        problem = keys.use(settings.hotkey)
                        write_json(folder / "status.json", {"pid": os.getpid(), "hotkey": problem})
                    except (OSError, queue.Empty):  # the old keys are still held down, or so
                        there = None
                    else:
                        used = settings.hotkey
                        tray.tip(f"Bawk: {problem or used.replace('+', ' + ')}")
            ending.wait(_LOOK_EVERY)

    tray = Tray(
        Path(__file__).with_name("bawk.ico"),
        lambda: start(window),
        [
            ("Open Bawk", lambda: start(window)),
            ("Report a bug", lambda: _open(links.BUG)),
            None,
            ("Quit", lambda: tray.quit()),
        ],
    )
    following = threading.Thread(target=follow_settings, name="settings", daemon=True)
    following.start()
    threading.Thread(target=rest, name="rest", daemon=True).start()
    if opens_window:
        start(window)
    log.info("ready")
    tray.run()
    ending.set()
    session.close()
    keys.close()
    watcher.close()
    (folder / "status.json").unlink(missing_ok=True)
    return 0


def _open(link: str) -> None:
    webbrowser.open(link)
