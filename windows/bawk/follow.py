"""Reads along while someone talks, so that hardly anything is left to read at the end.

What was said is read again and again as it grows, which also gives the words for the screen. A
read that starts in a short silence holds every word so far, and is the answer if nothing more is
said. Sentences that are over are not read again, so no read gets long."""

import re
import threading
from collections.abc import Callable
from dataclasses import dataclass
from itertools import pairwise

import numpy as np

from bawk.parakeet import Heard, Stop, Stopped, text_of
from bawk.sound import RATE, SILENT_PEAK, Meter, Samples, even, peak

_BLOCK = RATE // 20
_SILENCE = 3 * _BLOCK  # after this a word is over, and probably more than that
_A_WORD = 3 * _BLOCK  # sound that is shorter is a click or a tap
_EVERY = RATE * 2 // 5  # new sound that is worth another read while someone is talking
_LEAST = RATE // 5  # the model can do nothing with less
_AFTER = 1.5  # seconds of speech after a sentence that show that it was over
_GAP = 0.24  # seconds between the end of a sentence and the next word, or it was "3.5"
_LONG, _TOO_LONG = 12.0, 20.0  # seconds; then any pause will do, and then any word
_EARLY = 0.24  # seconds that a word may have begun before the model reports it

Read = Callable[[Samples, Stop], Heard]


@dataclass(frozen=True)
class Cut:
    """Where what is over ends."""

    pieces: int
    after: float  # seconds; the next piece was heard at `before`
    before: float


def over(heard: Heard, seconds: float) -> Cut | None:
    """The end of the last sentence that has enough speech after it."""
    places = [
        Cut(n, heard[n - 1][1], heard[n][1])
        for n in range(1, len(heard))
        if heard[n][0].startswith("▁") and heard[n][1] <= seconds - _AFTER
    ]
    ends = [c for c in places if heard[c.pieces - 1][0][-1:] in ".?!" and c.before - c.after > _GAP]
    if ends:
        return ends[-1]
    if seconds < _LONG:
        return None
    longest = max(places, key=lambda c: c.before - c.after, default=None)
    if longest and (longest.before - longest.after > 2 * _GAP or seconds > _TOO_LONG):
        return longest
    return None


def _words(heard: Heard) -> tuple[list[str], list[int]]:
    """The bare words, and the pieces they begin with."""
    begins = [n for n, (piece, _) in enumerate(heard) if piece.startswith("▁")] + [len(heard)]
    words = [text_of(heard[a:b]) for a, b in pairwise(begins)]
    return [re.sub(r"[^\w']", "", word).lower() for word in words], begins


def mended(heard: Heard, before: Heard, last: str) -> Heard:
    """A read that starts at a cut can miss the first words there, or hear the `last` word before
    it again. `before` is what was heard from there on when the sound was still whole."""
    (now, begins), (then, began) = _words(heard), _words(before)
    if len(now) < 2 or now[:2] == then[:2]:
        return heard
    for missed in (1, 2, 3):
        if both := then[missed : missed + 2]:
            count = len(both)
            if now[:count] == both:
                return before[: began[missed + count]] + heard[begins[count] :]
    if last.endswith(now[0]) and len(now) > 2 and now[1:3] == then[:2]:  # or the end of it
        return before[: began[2]] + heard[begins[3] :]
    return heard


def going_on(part: str) -> str:
    """The model starts everything with a capital, also the second half of a sentence."""
    first = part.split(" ", 1)[0].strip(".,!?")
    if first == "A" or first[1:].islower() and not first.startswith("I'"):
        return part[0].lower() + part[1:]
    return part


class Follower:
    """One dictation. add() and finish() are called from one thread, and reading is done in
    another, which also calls `say`."""

    def __init__(self, read: Read, say: Callable[[str], None]) -> None:
        self._read, self._say = read, say
        self._meter = Meter()
        self._changed = threading.Condition()
        self._sound = np.zeros(0, np.float32)  # what is not over yet
        self._waiting = np.zeros(0, np.float32)  # less than a block
        self._spoken = 0  # where the last sound ends
        self._unread = 0  # how much of what came after the last read was not silence
        self._parts: list[str] = []
        self._goes_on = False  # the last part ended in the middle of a sentence
        self._heard: Heard = []  # in the last read
        self._first: Heard = []  # what was heard after the last cut, before it was made
        self._last = ""  # the word before that cut
        self._reading: Stop | None = None
        self._reads_to = 0  # of the last read, or the one that is going on
        self._whole = True  # that one began in a silence, so no word was cut in two
        self._stopped = False  # the last read
        self._ended = self._dropped = False
        self._failed: Exception | None = None
        self._thread = threading.Thread(target=self._run, name="follow", daemon=True)
        self._thread.start()

    def add(self, samples: Samples) -> None:
        sound = np.concatenate([self._waiting, samples])
        whole = sound.size - sound.size % _BLOCK
        self._waiting = sound[whole:]
        self._take(sound[:whole])

    def finish(self) -> str:
        """All that was said."""
        self._take(self._waiting)
        with self._changed:
            self._ended = True
            self._hurry()
            self._changed.notify_all()
        self._thread.join()
        if self._failed:
            raise self._failed
        return self._text()

    def drop(self) -> None:
        with self._changed:
            self._dropped = True
            if self._reading:
                self._reading.set()
            self._changed.notify_all()

    def _take(self, sound: Samples) -> None:
        with self._changed:
            before = self._sound.size
            self._sound = np.concatenate([self._sound, sound])
            for start in range(0, sound.size, _BLOCK):
                block = sound[start : start + _BLOCK]
                if self._meter.level(block):  # even a soft one, or a quiet word would be lost
                    self._spoken = before + start + block.size
                    self._unread += block.size
            self._hurry()
            self._changed.notify_all()

    def _silent(self) -> bool:
        return self._ended or self._sound.size - self._spoken >= _SILENCE

    def _hurry(self) -> None:
        """A read that misses the last words is no longer worth the wait."""
        # A long one is stopped once at most: it has to end some time, or nothing is put away.
        may = self._ended or not self._stopped or self._sound.size < _LONG * RATE
        if self._reading and self._silent() and self._more() and may:
            self._reading.set()

    def _more(self) -> bool:
        """Whether words may have been said that no read holds."""
        if not self._reads_to:
            return self._spoken > 0
        if not self._whole and self._silent():
            return self._sound.size > self._reads_to  # the end of the last word
        return self._unread >= _A_WORD

    def _next(self) -> Samples | None:
        """What to read now, once there is something. None when it is over."""
        with self._changed:
            while not self._dropped:
                if self._more():
                    grown = self._sound.size - self._reads_to >= _EVERY
                    if self._silent() or grown:
                        self._reading, self._unread = Stop(), 0
                        self._whole = self._sound.size - self._spoken >= _SILENCE
                        self._reads_to = self._sound.size
                        return self._sound
                elif self._ended:
                    return None
                self._changed.wait(0.5)
            return None

    def _run(self) -> None:
        try:
            while (sound := self._next()) is not None:
                self._follow(sound)
        except Exception as error:
            self._failed = error

    def _follow(self, sound: Samples) -> None:
        assert self._reading
        try:
            heard: Heard = []
            if sound.size >= _LEAST and peak(sound) >= SILENT_PEAK:
                heard = self._read(even(sound), self._reading)
        except Stopped:
            with self._changed:
                self._reading, self._stopped = None, True
                self._unread += _A_WORD  # it still has to be read
            return
        with self._changed:
            if self._parts:
                heard = mended(heard, self._first, self._last)
            self._reading, self._heard, self._stopped = None, heard, False
            if not self._ended and (cut := over(heard, sound.size / RATE)):
                self._put_away(cut)
            text, ended = self._text(), self._ended
        if not ended:
            self._say(text)

    def _put_away(self, cut: Cut) -> None:
        self._parts.append(self._part(self._heard[: cut.pieces]))
        self._last = (_words(self._heard[: cut.pieces])[0] or [""])[-1]
        self._goes_on = text_of(self._heard[cut.pieces :])[:1].islower()
        start, end = int(cut.after * RATE), int((cut.before - _EARLY) * RATE)
        at = start + _quietest(self._sound[start : max(start, end)])
        self._heard = [(piece, when - at / RATE) for piece, when in self._heard[cut.pieces :]]
        self._first = self._heard
        self._sound = self._sound[at:]
        self._spoken, self._reads_to = self._spoken - at, self._reads_to - at

    def _text(self) -> str:
        return " ".join(filter(None, [*self._parts, self._part(self._heard)]))

    def _part(self, heard: Heard) -> str:
        text = text_of(heard)
        return going_on(text) if text and self._goes_on else text


def _quietest(sound: Samples) -> int:
    """The middle of the quietest tenth of a second."""
    wide = RATE // 10
    if sound.size <= wide:
        return int(sound.size) // 2
    total = np.concatenate(([0.0], np.cumsum(np.square(sound, dtype=np.float64))))
    return int(np.argmin(total[wide:] - total[:-wide])) + wide // 2
