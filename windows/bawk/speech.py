"""The speech model, kept in another program: it takes 1 GB of memory, which only ending a program
surely gives back, and nothing that stops it can stop Bawk."""

import json
import logging
import queue
import subprocess
import sys
import threading
from collections.abc import Iterable
from pathlib import Path

import numpy as np

from bawk.sound import RATE, SILENT_PEAK, Samples, even, peak

log = logging.getLogger("bawk")

# The packed program has no Python beside it, so it starts itself.
READER = [sys.executable, *([] if getattr(sys, "frozen", False) else ["-m", "bawk"]), "--reader"]


class SpeechStuck(Exception):
    """The model gives no answer. Another tool may have paused it."""


class Speech:
    """Loads the model when first needed; load() does not wait for it."""

    def __init__(self, folder: Path, names: Path, patience: float = 20.0) -> None:
        self._folder = folder
        self._names = names  # a file with a name on each line, for the model to listen for
        self._patience = patience  # seconds; loading takes 2 to 3, reading far less
        self._program: subprocess.Popen[bytes] | None = None
        self._answers: queue.SimpleQueue[bytes] = queue.SimpleQueue()
        self._lock = threading.Lock()
        self._closed = False

    @property
    def installed(self) -> bool:
        return (self._folder / "tokens.txt").is_file()

    def load(self) -> None:
        with self._lock:
            self._running()

    def unload(self) -> None:
        with self._lock:
            self._end()

    def close(self) -> None:
        """Ends it for good, also in the middle of reading."""
        self._closed = True
        if program := self._program:
            program.kill()

    def know(self, names: Iterable[str]) -> None:
        """Listens for these names. The model starts again if they changed."""
        wanted = "\n".join(sorted(names))
        with self._lock:
            known = self._names.read_text(encoding="utf-8") if self._names.is_file() else ""
            if wanted != known:
                self._names.write_text(wanted, encoding="utf-8")
                self._end()

    def read(self, samples: Samples) -> str:
        if samples.size < RATE // 5 or peak(samples) < SILENT_PEAK:
            return ""
        sound = even(samples).astype(np.float32).tobytes()
        with self._lock:
            for _ in range(2):  # once more if it ended by itself
                program = self._running()
                # From a thread, since a paused program would never take it all in.
                threading.Thread(target=_give, args=(program, sound), daemon=True).start()
                try:
                    line = self._answers.get(timeout=self._patience)
                except queue.Empty:
                    self._end()
                    raise SpeechStuck from None
                if line:
                    return str(json.loads(line))
                self._end()
            raise RuntimeError("the speech program ended")

    def _running(self) -> subprocess.Popen[bytes]:
        if self._program and self._program.poll() is None:
            return self._program
        if self._closed:
            raise RuntimeError("closed")
        self._program = subprocess.Popen(
            [*READER, str(self._folder), str(self._names)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        self._answers = queue.SimpleQueue()
        threading.Thread(target=_listen, args=(self._program, self._answers), daemon=True).start()
        if self._closed:  # just now
            self._program.kill()
        return self._program

    def _end(self) -> None:
        program, self._program = self._program, None
        if program:
            program.kill()


def _give(program: subprocess.Popen[bytes], sound: bytes) -> None:
    assert program.stdin
    try:
        program.stdin.write(len(sound).to_bytes(4, "little") + sound)
        program.stdin.flush()
    except (OSError, ValueError) as error:  # it ended, and _listen says so
        log.warning("speech program not reached: %s", type(error).__name__)


def _listen(program: subprocess.Popen[bytes], answers: "queue.SimpleQueue[bytes]") -> None:
    """Each answer as it comes, and an empty one when the program has ended."""
    assert program.stdout
    for line in program.stdout:
        answers.put(line)
    answers.put(b"")
