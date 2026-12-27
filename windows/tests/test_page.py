"""The window's page, as files. That it works in the window is seen by package/try.py."""

import re
from pathlib import Path

import pytest

from bawk import app

UI = Path(__file__).parent.parent / "bawk/ui"


def test_everything_it_loads_is_beside_it() -> None:
    # The window can only reach this folder.
    style, page = (UI / "style.css").read_text(), (UI / "index.html").read_text()
    used = re.findall(r"url\(([^)]+)\)", style) + re.findall(r'(?:src|href)="([^"#]+)"', page)
    assert len(used) >= 7
    assert all((UI / name).is_file() and ".." not in name for name in used)


def test_its_names_stay_its_own() -> None:
    # The bridge to the program runs scripts with names like "keys" and "value" beside it.
    assert re.findall(r"<script[^>]*>", (UI / "index.html").read_text()) == [
        '<script type="module" src="app.js">'
    ]


def test_its_title_bar_can_be_used(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    pressed: list[str] = []

    class Frame:
        state = "normal"
        press = staticmethod(pressed.append)

    api = app.Api(tmp_path)
    assert api.frame() == "windows"  # nothing to press yet
    api.press("close")
    monkeypatch.setattr(api, "_frame", Frame)
    names = re.findall(r'<button type="button" name="(\w+)"', (UI / "index.html").read_text())
    for name in [*names, "restart"]:
        api.press(name)
    assert api.frame() == "normal"
    assert pressed == names == ["minimize", "maximize", "close"]


def test_opening_waits_for_the_last_window_to_end(monkeypatch: pytest.MonkeyPatch) -> None:
    ending = iter([0, 0, 7])
    monkeypatch.setattr(app, "only_one", lambda _: next(ending))
    monkeypatch.setattr(app, "own_window", lambda: 0)
    assert app._first()


def test_opening_twice_shows_the_same_window(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(app, "only_one", lambda _: 0)
    monkeypatch.setattr(app, "own_window", lambda: 5)
    assert not app._first()
