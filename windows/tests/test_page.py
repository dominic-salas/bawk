"""The window's page, as files. That it works in the window is seen by package/try.py."""

import re
from pathlib import Path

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
