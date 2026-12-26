"""Gets the speech model, once. Everything after that works without the internet.

It comes from a copy on Bawk's own page, because the one at sherpa-onnx is replaced now and then."""

import hashlib
import logging
import shutil
import tarfile
import threading
import urllib.request
from pathlib import Path

log = logging.getLogger("bawk")

NAME = "sherpa-onnx-nemo-parakeet-unified-en-0.6b-int8-non-streaming"
URL = f"https://github.com/dominic-salas/bawk/releases/download/speech-model-1/{NAME}.tar.bz2"
SHA256 = "b27b56caa981ab573c6768ba1fb54a00775b34634ac69d8950059f0b3f790eeb"
SIZE = 501_143_838  # bytes
_NEEDED = ("encoder.int8.onnx", "encoder.int8.weights", "decoder.int8.onnx", "joiner.int8.onnx")
_ROOM = 760_000_000  # bytes, for the unpacked files and some to spare
_AT_ONCE = 1 << 18


class Problem(Exception):
    """Carries a sentence for the person."""


def folder(data: Path) -> Path:
    return data / "speech" / "parakeet"


def installed(data: Path) -> bool:
    return all((folder(data) / name).is_file() for name in (*_NEEDED, "tokens.txt"))


class Download:
    """One at a time, on a thread of its own. What was fetched before is not fetched again."""

    def __init__(self, data: Path, url: str = URL, sha256: str = SHA256, size: int = SIZE) -> None:
        self._data, self._url, self._sha256, self._size = data, url, sha256, size
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.state = "done" if installed(data) else "missing"
        self.part = 0.0
        self.problem = ""

    def start(self) -> None:
        if self._thread and self._thread.is_alive() or self.state == "done":
            return
        self._stop.clear()
        self.state, self.problem = "loading", ""
        self._thread = threading.Thread(target=self._run, name="download", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(5)

    def _run(self) -> None:
        try:
            self._get()
            self.state = "done"
        except Problem as problem:
            self.state, self.problem = "missing", str(problem)
        except OSError as error:
            log.warning("download failed: %s", error)
            self.state = "missing"
            self.problem = "The download stopped. Check your internet connection, then try again."
        except Exception as error:  # an archive that is not one
            log.warning("not unpacked: %s", type(error).__name__)
            self.state = "missing"
            self.problem = "The download could not be unpacked. Please try again."
            (self._data / "speech" / "model.part").unlink(missing_ok=True)

    def _get(self) -> None:
        archive = self._data / "speech" / "model.part"
        archive.parent.mkdir(parents=True, exist_ok=True)
        there = archive.stat().st_size if archive.is_file() else 0
        needed = _ROOM + max(0, self._size - there)
        if shutil.disk_usage(archive.parent).free < needed:
            raise Problem(f"There is not enough room. {needed / 1e9:.1f} GB must be free.")
        if there < self._size:
            self._fetch(archive, there)
        self.state, self.part = "unpacking", 1.0
        if _sha256(archive) != self._sha256:
            archive.unlink()
            raise Problem("The download was damaged. Please try again.")
        unpacked = archive.with_name("unpacking")
        shutil.rmtree(unpacked, ignore_errors=True)
        with tarfile.open(archive) as files:
            files.extractall(unpacked, filter="data")
        inside = next(unpacked.iterdir())
        shutil.rmtree(inside / "test_wavs", ignore_errors=True)
        target = folder(self._data)
        shutil.rmtree(target, ignore_errors=True)
        inside.rename(target)  # only now does it count as installed
        shutil.rmtree(unpacked, ignore_errors=True)
        archive.unlink()

    def _fetch(self, archive: Path, there: int) -> None:
        asked = urllib.request.Request(self._url, headers={"User-Agent": "Bawk"})
        if there:
            asked.add_header("Range", f"bytes={there}-")
        with urllib.request.urlopen(asked, timeout=30) as source:
            goes_on = there > 0 and source.status == 206
            there = there if goes_on else 0
            with archive.open("ab" if goes_on else "wb") as target:
                while block := source.read(_AT_ONCE):
                    target.write(block)
                    there += len(block)
                    self.part = min(1.0, there / self._size)
                    if self._stop.is_set():
                        raise Problem("Paused. It goes on where it stopped.")
        if there < self._size:
            raise OSError("ended early")


def _sha256(file: Path) -> str:
    with file.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()
