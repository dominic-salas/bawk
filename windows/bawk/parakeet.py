"""The speech model: sound in, words with their times out.

It searches for the words itself. A library's search takes longer than the model's own work as
soon as it listens for names, and cannot be stopped halfway."""

import os
import threading
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import onnxruntime as ort
from numpy.typing import NDArray

RATE = 16_000
FRAME = 0.08  # seconds of sound that the model gives one answer for
THREADS = min(12, max(2, (os.cpu_count() or 4) // 2))  # one for each core; two share one
NAME_BOOST = 3.0  # makes names win over words that sound alike, with no more mistakes elsewhere
_BEAM, _MARGIN = 4, 6.0  # versions kept, and how much less likely than the best they may be
_SURE = -0.02  # so likely that nothing is said here that no other version is looked at
_AHEAD = 8  # frames looked at in one go, as most of them hold nothing new
_LONGEST_PIECE = 16  # characters
_KEPT = 4000  # states, of 10 KB each
_HOP, _FFT, _WINDOW = 160, 512, 400
_WORD = "▁"  # starts a piece that starts a word

Array = NDArray[np.float32]
Samples = Array
Heard = list[tuple[str, float]]  # pieces of words, and the second in which each was heard


def text_of(heard: Heard) -> str:
    return "".join(piece for piece, _ in heard).replace(_WORD, " ").strip()


def _mel_bands() -> Array:
    """How much each of 128 bands takes from each frequency, on the scale that ears use."""
    top = 15 + np.log(8.0) / (np.log(6.4) / 27)
    marks = np.linspace(0, top, 130)
    edges = np.where(marks < 15, marks * 200 / 3, 1000 * np.exp((marks - 15) * np.log(6.4) / 27))
    at, wide = np.linspace(0, RATE / 2, _FFT // 2 + 1), np.diff(edges)
    up = (at - edges[:-2, None]) / wide[:-1, None]
    down = (edges[2:, None] - at) / wide[1:, None]
    height = 2 / (edges[2:] - edges[:-2])
    bands: Array = (np.maximum(0, np.minimum(up, down)) * height[:, None]).T.astype(np.float32)
    return bands


_BANDS = _mel_bands()
_SHAPE = np.zeros(_FFT, np.float32)
_SHAPE[(_FFT - _WINDOW) // 2 : (_FFT + _WINDOW) // 2] = np.hanning(_WINDOW)


def features(samples: Samples) -> Array:
    """What the model was trained on: loudness in 128 bands, 100 times a second, evened out."""
    sharp = np.concatenate([samples[:1], samples[1:] - 0.97 * samples[:-1]]).astype(np.float32)
    frames = np.lib.stride_tricks.sliding_window_view(np.pad(sharp, _FFT // 2), _FFT)[::_HOP]
    power = np.abs(np.fft.rfft(frames[: samples.size // _HOP] * _SHAPE, axis=1)) ** 2
    bands = np.log(power.astype(np.float32) @ _BANDS + 2**-24)
    bands = (bands - bands.mean(0)) / (bands.std(0, ddof=1) + 1e-5)
    evened: Array = bands.T[None].astype(np.float32)
    return evened


class Names:
    """The names to listen for, as a tree of the pieces that the model writes them with."""

    def __init__(self, names: Iterable[str], pieces: list[str]) -> None:
        numbers = {piece: number for number, piece in enumerate(pieces)}
        self._next: list[dict[int, int]] = [{}]
        self._ends = [False]
        for name in names:
            at = 0
            for piece in _split(_WORD + name.strip().replace(" ", _WORD), numbers):
                if piece not in self._next[at]:
                    self._next[at][piece] = len(self._next)
                    self._next.append({})
                    self._ends.append(False)
                at = self._next[at][piece]
            self._ends[at] = at > 0

    def step(self, place: tuple[int, float], piece: int) -> tuple[float, tuple[int, float]]:
        """What this piece adds to the score, and the new place: where in the tree, and how much
        is taken back if the name goes no further."""
        at, lent = place
        if (to := self._next[at].get(piece)) is not None:
            return NAME_BOOST, (to, 0.0 if self._ends[to] else lent + NAME_BOOST)
        if (to := self._next[0].get(piece)) is not None:
            return NAME_BOOST - lent, (to, 0.0 if self._ends[to] else NAME_BOOST)
        return -lent, (0, 0.0)


def _split(word: str, numbers: dict[str, int]) -> list[int]:
    """The pieces with the lowest numbers, which are the most common ones."""
    best: list[tuple[int, list[int]] | None] = [(0, []), *[None] * len(word)]
    for start in range(len(word)):
        if (so_far := best[start]) is None:
            continue
        for end in range(start + 1, min(len(word), start + _LONGEST_PIECE) + 1):
            if (number := numbers.get(word[start:end])) is not None:
                cost, old = so_far[0] + number, best[end]
                if old is None or cost < old[0]:
                    best[end] = (cost, [*so_far[1], number])
    return best[-1][1] if best[-1] else []


@dataclass(slots=True)
class _Version:
    """One way to write down what was heard so far."""

    score: float
    pieces: tuple[int, ...]
    frames: tuple[int, ...]
    place: tuple[int, float]
    ready: Array  # the model's state after these pieces, as the next step wants it
    state: tuple[Array, Array]
    likely: Array | None = None  # of each piece, from this frame on
    since: int = 0


class Stopped(Exception):
    """There is something newer to read."""


class Stop:
    """Ends a read from another thread."""

    def __init__(self) -> None:
        self.options = ort.RunOptions()
        self._event = threading.Event()

    def set(self) -> None:
        self._event.set()
        self.options.terminate = True

    def is_set(self) -> bool:
        return self._event.is_set()


class Parakeet:
    def __init__(self, folder: Path, names: Iterable[str] = ()) -> None:
        many, one = ort.SessionOptions(), ort.SessionOptions()
        many.intra_op_num_threads, one.intra_op_num_threads = THREADS, 1
        many.log_severity_level = one.log_severity_level = 3
        # Smaller shares of the work, so that one slow thread holds up less.
        many.add_session_config_entry("session.dynamic_block_base", "4")

        def part(name: str, options: ort.SessionOptions) -> Any:
            # On the processor: the graphics card may be busy with a game or a render.
            path = str(folder / f"{name}.int8.onnx")
            return ort.InferenceSession(path, options, providers=["CPUExecutionProvider"])

        self._encoder = part("encoder", many)
        self._decoder, self._joiner = part("decoder", one), part("joiner", one)
        lines = (folder / "tokens.txt").read_text(encoding="utf-8").splitlines()
        self._pieces = [line.rsplit(" ", 1)[0] for line in lines]
        self._blank = len(self._pieces) - 1  # nothing more is said in this frame
        self._names = Names(names, self._pieces)
        self._asks = [given.name for given in self._decoder.get_inputs()]
        zero = np.zeros((2, 1, 640), np.float32)
        self._first = self._after(self._blank, (zero, zero))
        self._known: dict[tuple[int, ...], tuple[Array, tuple[Array, Array]]] = {}

    def read(self, samples: Samples, stop: Stop | None = None) -> Heard:
        stop = stop or Stop()
        bands = features(samples)
        given = {"audio_signal": bands, "length": np.array([bands.shape[2]], np.int64)}
        try:
            encoded = self._encoder.run(["outputs"], given, stop.options)[0]
        except Exception:
            if stop.is_set():
                raise Stopped from None
            raise
        best = self._search(encoded, stop)
        times = zip(best.pieces, best.frames, strict=True)
        return [(self._pieces[piece], frame * FRAME) for piece, frame in times]

    def _after(self, piece: int, state: tuple[Array, Array]) -> tuple[Array, tuple[Array, Array]]:
        given = [np.array([[piece]], np.int32), np.array([1], np.int32), *state]
        out, _, one, two = self._decoder.run(None, dict(zip(self._asks, given, strict=True)))
        return out[:, :, -1:], (one, two)

    def _next(self, pieces: tuple[int, ...], state: tuple[Array, Array]) -> Any:
        """Kept, as the same words are read again while more are said."""
        if pieces not in self._known:
            if len(self._known) >= _KEPT:
                self._known.clear()
            self._known[pieces] = self._after(pieces[-1], state)
        return self._known[pieces]

    def _likely(self, version: _Version, encoded: Array, frame: int) -> Array:
        if version.likely is None or frame - version.since >= len(version.likely):
            given = {
                "encoder_outputs": encoded[:, :, frame : frame + _AHEAD],
                "decoder_outputs": version.ready,
            }
            raw = self._joiner.run(None, given)[0][0, :, 0]
            raw = raw - raw.max(1, keepdims=True)
            version.likely = raw - np.log(np.exp(raw).sum(1, keepdims=True))
            version.since = frame
        likely: Array = version.likely[frame - version.since]
        return likely

    def _search(self, encoded: Array, stop: Stop) -> _Version:
        versions = [_Version(0.0, (), (), (0, 0.0), *self._first)]
        for frame in range(encoded.shape[2]):
            if stop.is_set():
                raise Stopped
            done: dict[tuple[int, ...], tuple[float, _Version]] = {}
            going = versions
            for _ in range(5):  # pieces in one frame
                more: list[tuple[float, _Version, int, tuple[int, float]]] = []
                for version in going:
                    likely = self._likely(version, encoded, frame)
                    nothing = float(likely[self._blank])
                    score = version.score + nothing
                    if same := done.get(version.pieces):
                        done[version.pieces] = (float(np.logaddexp(score, same[0])), same[1])
                    else:
                        done[version.pieces] = (score, version)
                    if nothing > _SURE:
                        continue
                    for piece in np.argpartition(likely[: self._blank], -_BEAM)[-_BEAM:]:
                        added, place = self._names.step(version.place, int(piece))
                        score = version.score + float(likely[piece]) + added
                        more.append((score, version, int(piece), place))
                least = max(score for score, _ in done.values()) - _MARGIN
                more.sort(key=lambda one: -one[0])
                going = [
                    _Version(
                        score,
                        (*old.pieces, piece),
                        (*old.frames, frame),
                        place,
                        *self._next((*old.pieces, piece), old.state),
                    )
                    for score, old, piece, place in more[:_BEAM]
                    if score > least
                ]
                if not going:
                    break
            best = sorted(done.values(), key=lambda one: -one[0])[:_BEAM]
            versions = [version for score, version in best if score > best[0][0] - _MARGIN]
            for score, version in best[: len(versions)]:
                version.score = score
        return max(versions, key=lambda version: version.score - version.place[1])
