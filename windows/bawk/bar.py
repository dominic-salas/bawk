"""What the bar looks like at any moment: digital, with a short glitch when something changes.

Every picture follows from the times of the last changes, so nothing runs in between them."""

import random
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
from numpy.typing import NDArray
from PIL import Image, ImageDraw, ImageFont

WIDTH, HEIGHT = 520, 48
_FONTS = Path(__file__).with_name("ui") / "fonts"

# The ground is see-through; what is on it is not.
_GROUND, _LINE, _TITLE, _TEXT, _QUIET = "#121212C0", "#454545C0", "#F2F2F0", "#D0D0CD", "#A3A3A0"
_LIVE, _GOOD, _BAD, _BAR = "#FF4D38", "#8FC48A", "#EF8773", "#454545"


@dataclass(frozen=True)
class View:
    """What the bar says."""

    state: str = "off"  # off, listening, working, done, note or failed
    level: int = 0
    text: str = ""
    label: str = ""


@lru_cache(maxsize=16)
def _font(name: str, size: int, weight: int) -> ImageFont.FreeTypeFont:
    font = ImageFont.truetype(_FONTS / name, size)
    axes = font.get_variation_axes()
    font.set_variation_by_axes(
        [weight if axis["name"] in (b"Weight", "Weight") else axis["default"] or 0 for axis in axes]
    )
    return font


# Seconds. Short enough that the state can be read at once.
APPEAR, CHANGE, FAIL, CLOSE, WORDS = 0.20, 0.12, 0.30, 0.18, 0.16
_STEP = 0.06  # between the positions of the working light
_CELL = 4  # everything breaks up along this grid
_MOST = 200  # characters, more than the bar has room for
_NOISE = "01<>/=+#_"
_COLUMNS, _DOTS = 9, 6  # of the level

Pixels = NDArray[np.uint8]


class Bar:
    """Knows what changed and when. Not for use by two threads at once."""

    def __init__(self, animated: bool = True) -> None:
        self.view = View()
        self.animated = animated
        self._last = View()  # what was shown before it closed
        self._opened = self._changed = self._closed = self._worded = -10.0
        self._kept = 0  # characters of the words that were already there

    def show(self, view: View, now: float) -> None:
        old, self.view = self.view, view
        if view.state == "off":
            if old.state != "off":
                self._last, self._closed = old, now
            return
        if old.state == "off":
            self._opened = self._changed = now
        elif view.state != old.state:
            self._changed = now
        if view.text != old.text:
            self._worded, self._kept = now, _same_start(old.text, view.text)

    def moving(self, now: float) -> bool:
        """Whether the next picture differs without anything being told."""
        if not self.animated:
            return False
        if self.view.state == "off":
            return now - self._closed < CLOSE
        long = FAIL if self.view.state == "failed" else CHANGE
        return (
            self.view.state == "working"
            or now - self._opened < APPEAR
            or now - self._changed < long
            or now - self._worded < WORDS
        )

    def text(self, now: float) -> str:
        read = (now - self._worded) / WORDS
        if read >= 1 or self.view.state == "failed":
            return self.view.text
        return _scrambled(self.view.text, self._kept, read, now)

    def picture(self, now: float, scale: float = 1.0) -> Image.Image | None:
        """None when there is nothing to show."""
        view = self.view
        if view.state == "off":
            gone = (now - self._closed) / CLOSE
            if gone >= 1 or not self.animated:
                return None
            return _broken(_draw(self._last, scale), 1 - gone, 0.6 * gone, scale, now)
        if not self.animated:
            return _draw(view, scale)

        image = _draw(view, scale, self.text(now), int(now / _STEP))
        there = min(1.0, (now - self._opened) / APPEAR)
        long = FAIL if view.state == "failed" else CHANGE
        calm = min(1.0, there, (now - self._changed) / long)
        if calm >= 1:
            return image
        strength = 1.0 if view.state == "failed" else 0.5
        return _broken(image, there, strength * (1 - calm), scale, now)


def _same_start(old: str, new: str) -> int:
    n = 0
    while n < min(len(old), len(new)) and old[n] == new[n]:
        n += 1
    return n


def _scrambled(text: str, kept: int, read: float, now: float) -> str:
    """New characters are noise at first and become readable from left to right."""
    clear = kept + int((len(text) - kept) * read)
    dice = random.Random(int(now * 30))
    return text[:clear] + "".join(c if c == " " else dice.choice(_NOISE) for c in text[clear:])


def _broken(image: Image.Image, there: float, off: float, scale: float, now: float) -> Image.Image:
    """The picture with only a part of its cells there, and rows of it knocked sideways."""
    cell = max(1, round(_CELL * scale))
    pixels: Pixels = np.array(image)
    high, wide = pixels.shape[:2]
    dice = np.random.default_rng(int(now * 30))  # a new pattern 30 times a second at most
    if there < 1:
        # The same cells at any time, so that they fill in and do not flicker.
        order = np.random.default_rng(7).random((high // cell + 1, wide // (cell * 4) + 1))
        shown = np.repeat(np.repeat(order < there, cell, 0), cell * 4, 1)[:high, :wide]
        pixels[~shown] = 0
    row = 0
    while off > 0 and row < high:
        rows = cell * int(dice.integers(1, 4))
        if dice.random() < 0.2 + 0.6 * off:
            by = cell * int(dice.integers(-6, 7) * off)
            moved = np.zeros_like(pixels[row : row + rows])
            if by > 0:
                moved[:, by:] = pixels[row : row + rows, :-by]
            elif by < 0:
                moved[:, :by] = pixels[row : row + rows, -by:]
            else:
                moved = pixels[row : row + rows].copy()
            pixels[row : row + rows] = moved
        row += rows
    return Image.fromarray(pixels)


def _draw(view: View, scale: float, text: str = "", step: int = 0) -> Image.Image:
    """At rest. `text` is the view's own text, or that on its way to being readable."""

    def px(size: float) -> int:
        return round(size * scale)

    image = Image.new("RGBA", (px(WIDTH), px(HEIGHT)))
    pen = ImageDraw.Draw(image)
    box = (0, 0, image.width - 1, image.height - 1)
    pen.rounded_rectangle(box, px(4), _GROUND, _LINE, max(1, px(1)))
    middle = image.height // 2
    pen.text((px(16), middle), "bawk", _TITLE, _font("doto.ttf", px(24), 900), "lm")

    left = px(88)
    if view.state in ("listening", "working", "done"):
        # Columns of square dots, taller to the right.
        for column in range(_COLUMNS):
            tall = 1 + column * _DOTS // _COLUMNS
            colour = _BAR
            if view.state == "listening" and column < view.level:
                colour = _LIVE
            elif view.state == "working" and (step - column) % _COLUMNS < 3:
                colour = _TITLE
            elif view.state == "done":
                colour = _GOOD
            x = left + column * px(6)
            for dot in range(tall):
                y = middle + px(12) - (dot + 1) * px(4)
                pen.rectangle((x, y, x + px(4) - 1, y + px(3) - 1), colour)
        left += px(_COLUMNS * 6 + 12)

    right = image.width - px(16)
    small, body = _font("sofia_sans.ttf", px(14), 500), _font("sofia_sans.ttf", px(16), 500)
    if view.label:
        pen.text((right, middle), view.label, _QUIET, small, "rm")
        right -= round(small.getlength(view.label)) + px(16)
    colour = {"failed": _BAD, "note": _GOOD, "off": _QUIET}.get(view.state, _TEXT)
    text = text or view.text or {"listening": "Listening", "working": "Typing"}.get(view.state, "")
    if not view.text:
        colour = _QUIET
    ahead = view.state in ("listening", "working", "done")  # of live words the last ones matter
    pen.text((left, middle), _fitting(text, body, right - left, ahead), colour, body, "lm")
    return image


def _fitting(text: str, font: ImageFont.FreeTypeFont, room: int, keep_end: bool) -> str:
    text = text[-_MOST:] if keep_end else text[:_MOST]
    if font.getlength(text) <= room:
        return text
    fits, too_long = 0, len(text)  # characters; halved each time, as a dictation can be long
    while too_long - fits > 1:
        half = (fits + too_long) // 2
        if font.getlength("…" + (text[-half:] if keep_end else text[:half])) > room:
            too_long = half
        else:
            fits = half
    text = text[len(text) - fits :] if keep_end else text[:fits]
    # Whole words only, unless it is all one word.
    text = (text.partition(" ")[2] if keep_end else text.rpartition(" ")[0]) or text
    return f"…{text}" if keep_end else f"{text}…"
