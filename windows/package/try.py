"""The part of try.ps1 that uses Bawk: the real model, keyboard, text boxes and windows, and a
recording instead of a microphone."""

import ctypes
import os
import re
import shutil
import subprocess
import sys
import time
import traceback
import wave
from collections.abc import Callable
from ctypes import wintypes
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np
from PIL import ImageGrab

from bawk import VERSION, model, speech
from bawk.field import Fields
from bawk.keyboard import Keyboard
from bawk.record import Record
from bawk.rules.style import Category, Style
from bawk.session import OFF, Session
from bawk.settings import Store, read_json
from bawk.sound import RATE, Samples
from bawk.speech import Speech
from bawk.window import Front, in_front, last_input, own_window

user32 = ctypes.WinDLL("user32")
user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))  # to see real sizes on any scale
program, out, cache = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
data = Path(os.environ["LOCALAPPDATA"]) / "Bawk"


class Failed(Exception):
    pass


def check(name: str, right: object) -> None:
    print("ok  " if right else "FAIL", name, flush=True)
    if not right:
        picture(f"failed {name}")
        raise Failed(name)


def wait_for(name: str, true: Callable[[], object], seconds: float) -> None:
    until = time.monotonic() + seconds
    while not true() and time.monotonic() < until:
        time.sleep(0.1)
    check(name, true())


def picture(name: str) -> None:
    ImageGrab.grab().save(out / f"{re.sub(r'\W+', '-', name)}.png")


class Recording:
    def __init__(self, name: str, quiet_after: float = 1.0) -> None:
        with wave.open(str(out / f"{name}.wav")) as file:
            sound = np.frombuffer(file.readframes(file.getnframes()), np.int16) / 32768
        spoken = np.flatnonzero(np.abs(sound) > 0.01)
        sound = sound[: spoken[-1] + 1]
        quiet = np.random.default_rng(1).normal(0, 0.0004, RATE)
        after = quiet[: int(quiet_after * RATE)]
        self._sound = np.concatenate([quiet[: RATE // 2], sound, after]).astype(np.float32)
        self._at = 0
        self.over = False

    def start(self) -> None: ...
    def wake(self) -> None: ...
    def stop(self) -> None: ...

    def read(self, wait: float) -> Samples:
        time.sleep(wait)
        piece = self._sound[self._at : self._at + RATE // 10]
        self._at += piece.size
        self.over = self._at >= self._sound.size
        return piece


class Told:
    def __init__(self) -> None:
        self.failures: list[str] = []
        self.shown: list[str] = []

    def state(self, state: str, level: int) -> None: ...
    def words(self, text: str) -> None:
        self.shown.append(text)

    def typed(self, text: str, front: Front) -> None: ...
    def done(self, note: str) -> None: ...
    def failed(self, title: str, why: str) -> None:
        self.failures.append(f"{title}. {why}")


def get_model() -> None:
    kept = cache / "parakeet"
    if kept.is_dir():
        shutil.copytree(kept, model.folder(data))
        return
    download = model.Download(data)
    download.start()
    wait_for("the model downloads and unpacks", lambda: download.state == "done", 900)
    shutil.copytree(model.folder(data), kept)


def dictate() -> None:
    speech.READER = [str(program), "--reader"]  # the packed one
    store, told, fields = Store(data), Told(), Fields()
    fields.warm()
    store.change(lambda now: replace(now, learn=False))
    recording = Recording("first")
    session = Session(
        store,
        Speech(model.folder(data), data / "names.txt"),
        fields,
        Keyboard(),
        told,
        in_front,
        lambda: False,
        last_input,
        recorder=lambda _: recording,
    )
    notepad = subprocess.Popen(["notepad.exe"])
    wait_for("Notepad is in front", lambda: in_front().program == "notepad.exe", 20)
    time.sleep(2)

    def say(name: str, quiet_after: float = 1.0) -> float:
        nonlocal recording
        recording = Recording(name, quiet_after)
        session.toggle()
        while not recording.over and session.state != OFF:
            time.sleep(0.05)
        began = time.monotonic()
        session.toggle()
        while session.state != OFF and time.monotonic() - began < 60:
            time.sleep(0.005)
        took = time.monotonic() - began
        check(f"'{name}' is worked out", session.state == OFF)
        return took

    took = say("first")
    text = fields.text()
    print(f"     typed {text!r} {took:.2f} s after the last tap; problems: {told.failures}")
    picture("notepad")
    check("the words are in Notepad", text and "order three lamps on Friday" in text)
    say("second")
    print(f"     after undo {fields.text()!r}; problems: {told.failures}")
    check("undo takes them back", not (fields.text() or "").strip())
    say("counted")
    text = fields.text() or ""
    print(f"     typed {text!r}")
    check("one two three is one number", "123" in text)
    say("second")
    for quiet_after in (0.0, 0.3, 1.0):  # the last one is a slow hand
        told.shown.clear()
        took = say("long", quiet_after)
        text = fields.text() or ""
        shown = len(told.shown)
        print(f"     {quiet_after} s of quiet, then the tap: {took:.2f} s; shown {shown} times")
        whole = "looked at the numbers" in text and "summer" in text
        check("all of a long text is there", whole)
        check("its words were shown while they were spoken", len(told.shown) >= 5)
        say("second")
        check("undo takes it all back", not (fields.text() or "").strip())
    print(f"     the last text was {text!r}")
    session.close()
    notepad.kill()
    subprocess.run(["taskkill", "/f", "/im", "notepad.exe"], capture_output=True)


BOXES = """
Add-Type -AssemblyName System.Windows.Forms
$form = New-Object Windows.Forms.Form -Property @{ Width = 400; Height = 200; TopMost = $true }
$plain = New-Object Windows.Forms.TextBox -Property @{ Top = 10; Width = 300 }
$secret = New-Object Windows.Forms.TextBox -Property @{ Top = 60; Width = 300 }
$secret.UseSystemPasswordChar = $true
$tell = { $form.Text = "boxes $($plain.TextLength) $($secret.TextLength)" }
$plain.Add_TextChanged($tell); $secret.Add_TextChanged($tell)
$pin = New-Object Windows.Forms.TextBox -Property @{ Top = 110; Width = 300 }
$pin.AccessibleName = 'PINCode'
$form.Controls.AddRange(@($plain, $secret, $pin)); & $tell
$form.Add_Shown({ $form.Activate(); $plain.Focus() })
[void]$form.ShowDialog()
"""


def password_box() -> None:
    """A window with an ordinary box and a password box, which says how much is in each."""
    told, fields = Told(), Fields()
    fields.warm()
    recording, opened = Recording("first"), 0

    def recorder(_: str) -> Recording:
        nonlocal opened
        opened += 1
        return recording

    session = Session(
        Store(data),
        Speech(model.folder(data), data / "names.txt"),
        fields,
        Keyboard(),
        told,
        in_front,
        lambda: False,
        last_input,
        recorder=recorder,
    )
    shown = subprocess.Popen(["powershell", "-NoProfile", "-Command", BOXES])
    wait_for("the test boxes are in front", lambda: in_front().title.startswith("boxes"), 30)
    time.sleep(1)
    # Asked again when it did not answer in time, as Bawk does.
    wait_for("an ordinary box is not taken for a password box", lambda: fields.secret() is False, 5)
    session.toggle()
    while not recording.over:
        time.sleep(0.05)
    user32.keybd_event(0x09, 0, 0, 0)  # Tab, to the password box
    user32.keybd_event(0x09, 0, 2, 0)
    time.sleep(0.5)
    session.toggle()
    wait_for("the words are worked out", lambda: session.state == OFF, 60)
    print(f"     {in_front().title!r}; problems: {told.failures}")
    check("a password box is seen", fields.secret() is True)
    check("nothing is typed in it", in_front().title == "boxes 0 0")
    session.cancel()
    told.failures.clear()
    session.toggle()
    wait_for("Bawk does not start there", lambda: session.state == OFF and told.failures, 10)
    check("the microphone stays off", opened == 1)
    user32.keybd_event(0x09, 0, 0, 0)  # Tab, to the box for a PIN
    user32.keybd_event(0x09, 0, 2, 0)
    time.sleep(0.5)
    check("a box for a PIN is seen by its label", fields.secret() is True)
    session.close()
    shown.kill()


def windows() -> None:
    subprocess.Popen([str(program)])
    status = data / "status.json"
    wait_for("Bawk starts and has its shortcut", lambda: read_json(status), 30)
    check("the shortcut is free", read_json(status)["hotkey"] == "")
    wait_for("the window opens", own_window, 40)
    wait_for("the first page says what to do", lambda: "Three steps, then talk" in shown(), 60)
    check("the version is on it", VERSION in shown())
    time.sleep(1)
    user32.SetForegroundWindow(own_window())
    picture("window")
    Record(data).add("Remember to order three lamps.", "notepad.exe")
    subprocess.run([str(program)], check=True)
    ended = subprocess.run([str(program), "--quit"])
    check("--quit ends Bawk and its window", ended.returncode == 0 and not own_window())
    for name in ("bawk.log", "window.log"):
        if (data / name).is_file():
            shutil.copy(data / name, out)
            print(name, (data / name).read_text(encoding="utf-8"))


def press(page: str) -> bool:
    """Opens one of the window's pages, the way a screen reader does."""

    def link(automation: Any) -> bool:
        from comtypes.gen.UIAutomationClient import IUIAutomationInvokePattern

        named = automation.CreatePropertyCondition(30005, page)
        a_link = automation.CreatePropertyCondition(30003, 50005)
        window = automation.ElementFromHandle(own_window())
        found = window.FindFirst(4, automation.CreateAndCondition(named, a_link))
        if found:
            found.GetCurrentPattern(10000).QueryInterface(IUIAutomationInvokePattern).Invoke()
        return bool(found)

    return bool(fields_of_window._ask(link, patience=20))


def shown() -> str:
    """All text of the window, the way a screen reader gets it."""

    def names(automation: Any) -> str:
        window = automation.ElementFromHandle(own_window())
        found = window.FindAll(4, automation.CreateTrueCondition())
        return "\n".join(found.GetElement(i).CurrentName or "" for i in range(found.Length))

    return str(fields_of_window._ask(names, patience=20) or "")


def pages() -> None:
    """Pictures of every page with something on it, for the project page and the Store."""
    store, record = Store(data), Record(data)
    texting = {Category.PERSONAL: Style.TEXTING}
    store.change(
        lambda now: (
            replace(now, set_up=True, learn=True, styles=texting, programs={"slack.exe": "work"})
            .with_word("Kathryn", "Catherine", learned=True)
            .with_word("Zanzibar")
            .with_short("tomorrow", "tmrw", learned=True)
        )
    )
    record.clear()
    for program_name, text in SAMPLES:
        record.add(text, program_name)
    subprocess.Popen([str(program)])
    wait_for("the window opens again", own_window, 40)
    time.sleep(5)
    window, frame = own_window(), wintypes.RECT()
    for size, (width, height) in {"window": (1040, 740), "store": (1440, 900)}.items():
        user32.SetWindowPos(window, wintypes.HWND(-1), 40, 40, width, height, 0)
        check(f"the window takes the size {width} x {height}", size_of(window) == (width, height))
        for page, says in PAGES.items():
            wait_for(f"the page {page} opens", lambda page=page: press(page), 20)
            wait_for(f"it says: {says}", lambda says=says: says in shown(), 20)
            time.sleep(1)
            ctypes.WinDLL("dwmapi").DwmGetWindowAttribute(window, 9, ctypes.byref(frame), 16)
            edges = (frame.left, frame.top, frame.right, frame.bottom)
            ImageGrab.grab(edges).save(out / f"{size}-{page.lower()}.png")
    print(f"     the screen is {ImageGrab.grab().size}, the last picture {edges}")
    subprocess.run([str(program), "--quit"])


def size_of(window: int) -> tuple[int, int]:
    place = wintypes.RECT()
    user32.GetWindowRect(window, ctypes.byref(place))
    return place.right - place.left, place.bottom - place.top


class Scale:
    """The scale of the screen, as set in Windows' display settings, in steps from the one that
    Windows recommends."""

    class _Request(ctypes.Structure):
        _fields_ = [
            ("type", ctypes.c_int),
            ("size", wintypes.UINT),
            ("adapter", wintypes.DWORD * 2),
            ("screen", wintypes.UINT),
            ("steps", ctypes.c_int * 3),
        ]

    def __init__(self) -> None:
        paths, modes = wintypes.UINT(), wintypes.UINT()
        user32.GetDisplayConfigBufferSizes(2, ctypes.byref(paths), ctypes.byref(modes))
        path, mode = (
            (ctypes.c_uint32 * (18 * paths.value))(),
            (ctypes.c_uint64 * (8 * modes.value))(),
        )
        user32.QueryDisplayConfig(2, ctypes.byref(paths), path, ctypes.byref(modes), mode, None)
        self._screen = path[0:3]
        asked = self._ask(-3, 32)
        self.lowest, self.now, self.highest = asked.steps

    def _ask(self, what: int, size: int, step: int = 0) -> _Request:
        one, two, screen = self._screen
        request = self._Request(what, size, (one, two), screen, (step, 0, 0))
        call = (
            user32.DisplayConfigGetDeviceInfo if what == -3 else user32.DisplayConfigSetDeviceInfo
        )
        problem = call(ctypes.byref(request))
        check(f"Windows answers about the scale ({problem})", not problem)
        return request

    def set(self, step: int) -> None:
        self._ask(-4, 24, step)


def scales() -> None:
    """The same as moving the window to a screen with another scale: Windows sends the same
    message for both."""
    scale = Scale()
    print(f"     steps of the scale: {scale.lowest} to {scale.highest}, now {scale.now}")
    subprocess.Popen([str(program)])
    wait_for("the window opens", own_window, 40)
    wait_for("the page is there", lambda: "Talk instead of typing" in shown(), 60)
    window = own_window()
    user32.SetForegroundWindow(window)
    before = size_of(window)

    def right_size() -> bool:
        ratio = user32.GetDpiForWindow(window) / 96
        return all(
            abs(is_ - was * ratio) < 4 for is_, was in zip(size_of(window), before, strict=True)
        )

    def tell(name: str) -> None:
        time.sleep(1)
        picture(name)
        print(f"     {name}: {user32.GetDpiForWindow(window)} dpi, {size_of(window)}")

    tell("scale at first")
    try:
        scale.set(scale.now + 1)
        wait_for("the window has the new scale", lambda: user32.GetDpiForWindow(window) == 120, 20)
        tell("scale 125")
        wait_for("it grows with the scale", right_size, 5)
        subprocess.run([str(program), "--quit"])
        subprocess.Popen([str(program)])
        wait_for("the window opens on a scaled screen", own_window, 40)
        window = own_window()
        wait_for("its page is there", lambda: "Talk instead of typing" in shown(), 60)
        user32.SetForegroundWindow(window)
        tell("scale 125 opened")
        wait_for("it opens in the right size", right_size, 5)
        scale.set(scale.now)
        wait_for("the window has the old scale", lambda: user32.GetDpiForWindow(window) == 96, 20)
        tell("scale 100 again")
        wait_for("it shrinks with the scale", right_size, 5)
        user32.SetWindowPos(window, None, 0, 0, 100, 100, 2)
        check("its smallest size shrank too", size_of(window) == (720, 520))
        subprocess.run([str(program), "--quit"])
        if scale.now + 2 <= scale.highest:
            scale.set(scale.now + 2)
            subprocess.Popen([str(program)])
            wait_for("the window opens at 150 percent", own_window, 40)
            window = own_window()
            wait_for("the page is there too", lambda: "Talk instead of typing" in shown(), 60)
            tell("scale 150")
            place, taskbar = wintypes.RECT(), wintypes.RECT()
            user32.GetWindowRect(window, ctypes.byref(place))
            user32.GetWindowRect(user32.FindWindowW("Shell_TrayWnd", None), ctypes.byref(taskbar))
            print(f"     from {place.top} to {place.bottom}, the taskbar begins at {taskbar.top}")
            check("all of it is on the screen", 0 <= place.top < place.bottom <= taskbar.top)
    finally:
        scale.set(scale.now)
        subprocess.run([str(program), "--quit"])


PAGES = {
    "Home": "Talk instead of typing",
    "Style": "I will let you know",
    "Words": "Zanzibar",
    "Learned": "What Bawk learned",
    "History": "bring the blue one",
    "Settings": "Shortcut",
    "Help": "Report a bug",
}
SAMPLES = (
    ("winword.exe", "The meeting moved to Thursday at 2:30 p.m., so there is time for lunch."),
    ("discord.exe", "see you tmrw, bring the blue one"),
    ("outlook.exe", "Hi Kathryn,\n\nThanks for the photos. Could you send the last two again?"),
    ("notepad.exe", "- milk\n- eggs\n- 3 lemons"),
)
fields_of_window = Fields()

get_model()
failed = False
for part in (dictate, password_box, windows, pages, scales):
    try:
        part()
    except Exception:  # the other parts can still be looked at
        traceback.print_exc()
        failed = True
sys.exit(failed)
