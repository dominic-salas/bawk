"""The speech model, kept in another program: nothing that stops it can stop Bawk, and only
ending a program surely gives its memory back."""

import json
import logging
import queue
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterable
from pathlib import Path

import numpy as np

from bawk.sound import RATE, Samples

log = logging.getLogger("bawk")

BEGIN, FINISH, DROP = -1, -2, -3  # what the program is told, beside the sound

# The packed program has no Python beside it, so it starts itself.
READER = [sys.executable, *([] if getattr(sys, "frozen", False) else ["-m", "bawk"]), "--reader"]


class SpeechStuck(Exception):
    """The model gives no answer. Another tool may have paused it."""


class Speech:
    """load() and listen() do not wait for the model."""

    def __init__(self, folder: Path, names: Path, patience: float = 20.0) -> None:
        self._folder = folder
        self._names = names  # a file with a name on each line, for the model to listen for
        self._patience = patience  # seconds; loading takes 2 to 3, the last read far less
        self._program: _Program | None = None
        self._lock = threading.Lock()
        self._closed = False

    @property
    def installed(self) -> bool:
        return (self._folder / "tokens.txt").is_file()

    def load(self) -> None:
        self._running()

    def unload(self) -> None:
        with self._lock:
            program, self._program = self._program, None
        if program:
            program.end()

    def close(self) -> None:
        """Ends it for good, also in the middle of reading."""
        self._closed = True
        self.unload()

    def know(self, names: Iterable[str]) -> None:
        """Listens for these names. The model starts again if they changed."""
        wanted = "\n".join(sorted(names))
        known = self._names.read_text(encoding="utf-8") if self._names.is_file() else ""
        if wanted != known:
            self._names.write_text(wanted, encoding="utf-8")
            self.unload()

    def listen(self, show: Callable[[str], None]) -> "Hearing":
        """For one dictation. `show` is told the words so far, from another thread."""
        return Hearing(self._running, self.unload, show, self._patience)

    def _running(self) -> "_Program":
        with self._lock:
            if self._closed:
                raise RuntimeError("closed")
            if not self._program or not self._program.alive:
                self._program = _Program(self._folder, self._names)
            return self._program


class Hearing:
    def __init__(
        self,
        running: "Callable[[], _Program]",
        end: Callable[[], None],
        show: Callable[[str], None],
        patience: float,
    ) -> None:
        self._running, self._end, self._show, self._patience = running, end, show, patience
        self._sound: list[bytes] = []  # all of it, in case the program ends halfway
        self._program = running()
        self._about = self._program.begin(show)

    def add(self, samples: Samples) -> None:
        if samples.size:
            self._sound.append(samples.astype(np.float32).tobytes())
            self._program.give(self._sound[-1])

    def words(self, over: Callable[[], bool] = lambda: False) -> str:
        """All that was said, or nothing when it is over before that is known."""
        patience = self._patience
        for _ in range(2):  # once more if it ended by itself
            self._program.order(FINISH)
            try:
                said = self._program.answer(self._about, patience, over)
            except queue.Empty:
                self._end()
                raise SpeechStuck from None
            if over():
                return ""
            if said is not None:
                return said
            self._program = self._running()
            self._about = self._program.begin(self._show)
            for sound in self._sound:
                self._program.give(sound)
            patience += sum(map(len, self._sound)) / 4 / RATE  # it has to read all of it again
        raise RuntimeError("the speech program ended")

    def drop(self) -> None:
        self._program.order(DROP)


class _Program:
    def __init__(self, folder: Path, names: Path) -> None:
        self._process = subprocess.Popen(
            [*READER, str(folder), str(names)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        self._begun = 0
        self._show: Callable[[str], None] = lambda _: None
        self._answers: queue.SimpleQueue[tuple[int, str] | None] = queue.SimpleQueue()
        self._orders: queue.SimpleQueue[bytes | None] = queue.SimpleQueue()
        # A thread each, since a paused program neither takes anything in nor answers.
        for work in (self._give, self._listen):
            threading.Thread(target=work, name="speech", daemon=True).start()

    @property
    def alive(self) -> bool:
        return self._process.poll() is None

    def begin(self, show: Callable[[str], None]) -> int:
        self._begun += 1
        self._show = show
        self.order(BEGIN)
        return self._begun

    def give(self, sound: bytes) -> None:
        self._orders.put(len(sound).to_bytes(4, "little", signed=True) + sound)

    def order(self, order: int) -> None:
        self._orders.put(order.to_bytes(4, "little", signed=True))

    def answer(self, about: int, patience: float, over: Callable[[], bool]) -> str | None:
        """None when the program ended, or when nobody waits any more."""
        until = time.monotonic() + patience
        while not over():
            try:
                found = self._answers.get(timeout=0.05)
            except queue.Empty:
                if time.monotonic() > until:
                    raise
                continue
            if found is None:
                return None
            if found[0] == about:
                return found[1]
        return None

    def end(self) -> None:
        self._process.kill()

    def _give(self) -> None:
        source = self._process.stdin
        assert source
        while (order := self._orders.get()) is not None:
            try:
                source.write(order)
                source.flush()
            except (OSError, ValueError) as error:  # it ended, and _listen says so
                log.warning("speech program not reached: %s", type(error).__name__)
                return

    def _listen(self) -> None:
        assert self._process.stdout
        try:
            for line in self._process.stdout:
                told = json.loads(line)
                if "all" in told:
                    self._answers.put((told["about"], str(told["all"])))
                elif told["about"] == self._begun:
                    self._tell(str(told["so far"]))
        except ValueError:  # it was ended in the middle of a line
            pass
        finally:
            self._process.kill()  # and is surely gone before anyone asks whether it is alive
            self._process.wait()
            self._orders.put(None)
            self._answers.put(None)

    def _tell(self, words: str) -> None:
        try:
            self._show(words)
        except Exception as error:  # the text matters more than the preview of it
            log.warning("words not shown: %s", type(error).__name__)
