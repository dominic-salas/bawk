"""Getting the speech model, from a small server that stands in for the real one."""

import hashlib
import io
import sys
import tarfile
import threading
import time
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from bawk import model
from bawk.model import Download

FILES = (*model._NEEDED, "tokens.txt", "test_wavs/0.wav")


def _archive() -> bytes:
    made = io.BytesIO()
    with tarfile.open(fileobj=made, mode="w:bz2") as files:
        for name in FILES:
            info = tarfile.TarInfo(f"{model.NAME}/{name}")
            data = hashlib.sha512(name.encode()).digest() * 50
            info.size = len(data)
            files.addfile(info, io.BytesIO(data))
    return made.getvalue()


ARCHIVE = _archive()


class Server(BaseHTTPRequestHandler):
    ranges = True
    ends_at: int | None = None
    asked: list[str | None] = []

    def do_GET(self) -> None:
        wanted = self.headers["Range"]
        Server.asked.append(wanted)
        start = int(wanted[6:-1]) if wanted and self.ranges else 0
        self.send_response(206 if start else 200)
        self.end_headers()
        self.wfile.write(ARCHIVE[start : self.ends_at])

    def log_message(self, *_: object) -> None: ...


@pytest.fixture
def url() -> Iterator[str]:
    Server.ranges, Server.ends_at, Server.asked = True, None, []
    server = ThreadingHTTPServer(("127.0.0.1", 0), Server)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/model"
    server.shutdown()


def run(
    data: Path,
    url: str,
    sha256: str = hashlib.sha256(ARCHIVE).hexdigest(),
    size: int = len(ARCHIVE),
) -> Download:
    download = Download(data, url, sha256, size)
    download.start()
    until = time.monotonic() + 10
    while download.state in ("loading", "unpacking"):
        assert time.monotonic() < until
        time.sleep(0.01)
    return download


def test_downloads_checks_and_unpacks(tmp_path: Path, url: str) -> None:
    assert not model.installed(tmp_path)
    assert run(tmp_path, url).state == "done" and model.installed(tmp_path)
    assert [p.name for p in (tmp_path / "speech").iterdir()] == ["parakeet"]
    assert not (model.folder(tmp_path) / "test_wavs").exists()
    assert Download(tmp_path).state == "done"


@pytest.mark.parametrize("ranges", [True, False])
def test_goes_on_where_it_stopped(tmp_path: Path, url: str, ranges: bool) -> None:
    Server.ranges, Server.ends_at = ranges, 100
    stopped = run(tmp_path, url)
    assert stopped.state == "missing" and "internet" in stopped.problem
    Server.ends_at = None
    assert run(tmp_path, url).state == "done"
    assert Server.asked == [None, "bytes=100-"]


def test_a_damaged_download_is_thrown_away(tmp_path: Path, url: str) -> None:
    damaged = run(tmp_path, url, "0" * 64)
    assert damaged.state == "missing" and "damaged" in damaged.problem
    assert not (tmp_path / "speech" / "model.part").exists() and not model.installed(tmp_path)


def test_a_download_that_is_no_archive(
    tmp_path: Path, url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sys.modules[__name__], "ARCHIVE", b"not an archive")
    ended = run(tmp_path, url, hashlib.sha256(b"not an archive").hexdigest(), 14)
    assert ended.state == "missing" and "unpacked" in ended.problem
    assert not (tmp_path / "speech" / "model.part").exists()


def test_without_the_internet(tmp_path: Path) -> None:
    assert "internet" in run(tmp_path, "http://127.0.0.1:1/model").problem


def test_without_room(tmp_path: Path, url: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(model, "_ROOM", 1 << 60)
    assert "room" in run(tmp_path, url).problem and not Server.asked
