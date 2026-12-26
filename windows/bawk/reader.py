"""The speech model in a program of its own, started by speech.py.

Takes from standard input a number and then, if it is above 0, that many bytes of 32-bit samples.
Below 0 it is an order: begin, finish or drop. Answers with lines of JSON that say which dictation
they are about, counted from 1. Ends when its input does."""

import ctypes
import json
import os
import threading
from pathlib import Path

import numpy as np

from bawk.follow import Follower
from bawk.parakeet import RATE, Parakeet
from bawk.speech import BEGIN, FINISH

_ABOVE_NORMAL = 0x8000


def main(folder: Path, names: Path) -> None:
    answers = os.fdopen(os.dup(1), "w", encoding="ascii")
    os.dup2(2, 1)  # whatever a library prints stays out of the answers
    # Someone waits for every read, and there is none while nobody talks.
    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.SetPriorityClass(ctypes.c_void_p(kernel32.GetCurrentProcess()), _ABOVE_NORMAL)
    listed = names.read_text(encoding="utf-8").splitlines() if names.is_file() else []
    model = Parakeet(folder, filter(None, listed))
    lock, number = threading.Lock(), 0

    def answer(what: str, text: str, about: int) -> None:
        with lock:
            answers.write(json.dumps({"about": about, what: text}) + "\n")
            answers.flush()

    def begin(about: int) -> Follower:
        return Follower(model.read, lambda text: answer("so far", text, about))

    def wake() -> None:
        """The first read is slow, also when Windows has moved an idle model out of memory."""
        model.read(np.zeros(RATE, np.float32))

    wake()
    source = os.fdopen(0, "rb")  # sys.stdin is missing in a program without a console
    follower: Follower | None = None
    while head := source.read(4):
        order = int.from_bytes(head, "little", signed=True)
        if order > 0:
            sound = np.frombuffer(source.read(order), np.float32)
            if follower:
                follower.add(sound)
        elif order == BEGIN:
            if follower:
                follower.drop()
            number += 1
            wake()
            follower = begin(number)
        elif follower:
            if order == FINISH:
                answer("all", follower.finish(), number)
            else:
                follower.drop()
            follower = None
