"""The microphone, and what can be told from sound alone."""

import queue
import threading
from typing import Any

import numpy as np
from numpy.typing import NDArray

RATE = 16_000
_BLOCK = RATE // 20
SILENT_PEAK = 0.0015  # below this the microphone gave nothing: switched off or blocked
_SILENCE = 10 ** (-75 / 20)
_LOUDEST_QUIET, _SOFTEST_VOICE = -45.0, -36.0  # decibels, until this recording tells better
_ABOVE_QUIET = 5.0  # noise wavers by less

Samples = NDArray[np.float32]

_library = threading.RLock()
_open: set[int] = set()  # the microphones in use here


class Microphone:
    """The named microphone, or Windows' default, from start() to stop(). One that nothing used
    for 2 s takes 0.4 s to wake, by any route, so the first sound comes 0.5 s after start()."""

    def __init__(self, name: str = "") -> None:
        self._name = name
        self._stream: Any = None
        self._blocks: queue.SimpleQueue[Samples] = queue.SimpleQueue()

    @staticmethod
    def warm() -> None:
        """Loads what the first start() needs, which takes most of a second."""
        import sounddevice

        sounddevice.query_hostapis()

    def start(self) -> None:
        import sounddevice

        self._blocks = queue.SimpleQueue()

        def take(data: Any, _frames: int, _time: Any, _status: Any) -> None:
            self._blocks.put(np.array(data[:, 0], dtype=np.float32))

        def begin(**options: Any) -> None:
            with _library:
                self._stream = sounddevice.InputStream(
                    samplerate=RATE,
                    channels=1,
                    dtype="float32",
                    blocksize=_BLOCK,
                    callback=take,
                    **options,
                )
                _open.add(id(self))
            try:
                self._stream.start()
            except Exception:
                self.stop()
                raise

        with _library:
            _look_again()
            number = _number_of(self._name)
            direct = _direct() if number is None else None
        if direct:
            try:
                begin(**direct)
                return
            except Exception:  # then the usual way
                pass
        begin(device=number)

    def read(self, wait: float) -> Samples:
        """What came in, waiting up to this many seconds for it."""
        blocks: list[Samples] = []
        try:
            blocks.append(self._blocks.get(timeout=wait))
            while True:
                blocks.append(self._blocks.get_nowait())
        except queue.Empty:
            pass
        return np.concatenate(blocks) if blocks else np.zeros(0, np.float32)

    def wake(self) -> None:
        """Ends the wait in read()."""
        self._blocks.put(np.zeros(0, np.float32))

    def stop(self) -> None:
        stream, self._stream = self._stream, None
        if stream:
            try:
                stream.stop()  # waits for what is still on its way
            finally:
                with _library:
                    stream.close()
                    _open.discard(id(self))


def microphones() -> list[str]:
    """The names of those that are connected now."""
    with _library:
        _look_again()
        return list(dict.fromkeys(name for _, name in _inputs()))


def _look_again() -> None:
    """The library lists the devices once. This finds new ones and the one that is the default.
    Not while a microphone is in use, which would lose the library under it."""
    import sounddevice

    if _open:
        return
    if sounddevice._initialized:
        sounddevice._terminate()
    sounddevice._initialize()


def _inputs() -> list[tuple[int, str]]:
    import sounddevice

    usual = sounddevice.query_hostapis()[sounddevice.default.hostapi]
    devices = [(n, sounddevice.query_devices(n)) for n in usual["devices"]]
    return [(n, str(device["name"])) for n, device in devices if device["max_input_channels"]]


def _number_of(name: str) -> int | None:
    """None, for the default one, when there is no such microphone now."""
    return next((n for n, known in _inputs() if name and known == name), None)


def _direct() -> dict[str, Any] | None:
    """Straight from Windows' mixer: the usual way holds sound back for 60 ms."""
    import sounddevice

    for way in sounddevice.query_hostapis():
        if "WASAPI" in way["name"] and way["default_input_device"] >= 0:
            return {
                "device": way["default_input_device"],
                "latency": "low",
                "extra_settings": sounddevice.WasapiSettings(auto_convert=True),
            }
    return None


def peak(samples: Samples) -> float:
    return float(np.abs(samples).max()) if samples.size else 0.0


class Meter:
    """How loud it is between this room's quiet and this voice: microphones differ by 40 dB."""

    def __init__(self) -> None:
        self._quiet = _LOUDEST_QUIET
        self._loud = _SOFTEST_VOICE

    def level(self, samples: Samples) -> int:
        """0 to 9, for the columns in the bar; from 2 on someone is talking."""
        if not samples.size:
            return 0
        loud = float(np.sqrt(np.mean(np.square(samples, dtype=np.float64))))
        decibels = 20 * float(np.log10(max(loud, _SILENCE)))
        self._quiet = min(self._quiet, decibels)
        self._loud = max(self._loud, decibels)
        base = self._quiet + _ABOVE_QUIET
        return int(np.clip(round(9 * (decibels - base) / (self._loud - base)), 0, 9))


def even(samples: Samples) -> Samples:
    """Quiet speech, such as a whisper, raised to a normal level. Never lowered."""
    loud = float(np.percentile(np.abs(samples), 99.5))
    if loud <= 0:
        return samples
    louder: Samples = np.clip(samples * min(30.0, max(1.0, 0.35 / loud)), -1, 1).astype(np.float32)
    return louder
