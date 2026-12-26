"""What was typed, for the History page. Kept on this PC only, and only when that is switched on."""

import time
from pathlib import Path
from typing import Any

from bawk.settings import locked, read_json, write_json

_KEPT = 500


class Record:
    def __init__(self, folder: Path) -> None:
        self._folder = folder
        self._file = folder / "history.json"

    def all(self) -> list[dict[str, Any]]:
        """The newest first."""
        try:
            return self._read()
        except OSError:  # something else holds the file for now
            return []

    def _read(self) -> list[dict[str, Any]]:
        found = read_json(self._file)
        return [e for e in found if isinstance(e, dict)] if isinstance(found, list) else []

    def add(self, text: str, program: str) -> None:
        entry = {"id": time.time_ns(), "text": text, "program": program}
        self._change(lambda entries: [entry, *entries][:_KEPT])

    def remove(self, entry_id: int) -> None:
        self._change(lambda entries: [e for e in entries if e.get("id") != entry_id])

    def clear(self) -> None:
        with locked(self._folder):
            self._file.unlink(missing_ok=True)

    def _change(self, change: Any) -> None:
        with locked(self._folder):
            write_json(self._file, change(self._read()))
