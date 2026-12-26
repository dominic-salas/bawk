"""The texts Bawk typed, for undo and for changing their tone. Only in memory: never saved, and
gone when Bawk ends."""

from collections.abc import Iterator
from dataclasses import dataclass, replace
from itertools import pairwise

_KEPT = 60
_SURE = 3  # words: a shorter text may as well have been typed by hand somewhere


@dataclass(frozen=True, eq=False)
class Typed:
    text: str
    window: int
    tick: int = 0  # the last key or mouse use then, which was the typing itself
    raw: str = ""  # what was heard, so that each tone starts from the words themselves
    was: "Typed | None" = None  # what these words took the place of
    follows: bool = False  # typed right behind the one before it
    own: bool = True  # typed by Bawk: only then may undo remove it


class History:
    """In the order in which the texts were first typed. `last` is the one the cursor was left
    behind, which can be an earlier one that was changed since."""

    def __init__(self) -> None:
        self._texts: list[Typed] = []
        self.last: Typed | None = None
        self._gone: set[Typed] = set()  # sent, or in another chat of the same window

    def swap(self, old: Typed | None, new: Typed) -> None:
        """Puts `new` in the place of `old`. New words come right behind the text they follow, or
        at the end."""
        kept = new.own and bool(new.text.strip())
        at = self._at(old)
        if at is None:
            before = self._at(self.last) if new.follows else None
            at = len(self._texts) if before is None else before + 1
        elif kept:
            self._texts[at] = new
        else:
            self._drop(at)
        if kept and self._at(new) is None:
            self._texts.insert(at, new)
        self._texts = self._texts[-_KEPT:]
        self.last = new if kept else None

    def undone(self, old: Typed, tick: int) -> None:
        """Without `old` the cursor is behind the text it followed."""
        at, self.last = self._at(old), None
        if at is None:
            return
        if at and old.follows:
            self._texts[at - 1] = self.last = replace(self._texts[at - 1], tick=tick)
        self._drop(at)

    def sent(self, window: int) -> None:
        self._texts = [text for text in self._texts if text.window != window]
        self.last = None

    def left(self, window: int) -> None:
        """The box in this window was seen empty. The same words can be typed by hand later."""
        self._gone = {text for text in self._texts if text.window == window or text in self._gone}
        if self.last in self._gone:
            self.last = None

    def _at(self, typed: Typed | None) -> int | None:
        return next((n for n, text in enumerate(self._texts) if text is typed), None)

    def _drop(self, at: int) -> None:
        """What followed it now follows what it followed itself."""
        old = self._texts.pop(at)
        if at < len(self._texts) and self._texts[at].follows and not old.follows:
            self._texts[at] = replace(self._texts[at], follows=False)

    def highlighted(self, window: int, selected: str) -> Typed | None:
        """The text that is exactly what is selected, whatever its spaces look like. In another
        window, or a box that was empty since, a short one may as well be typed by hand."""
        words = selected.split()
        same = [t for t in reversed(self._texts) if words and t.text.split() == words]
        here = [t for t in same if t.window == window and t not in self._gone]
        if len({t.was and t.was.text for t in here}) > 1:
            return None  # each goes back to something else, and nothing says which one this is
        return next(iter(here), None) or next((t for t in same if _sure(t)), None)

    def touching(
        self, window: int, before: str, selected: str, after: str, whole: str
    ) -> Iterator[Typed]:
        """Texts that are part of what is selected, or that it is part of."""
        chosen = _bounded(selected)
        for typed in self._in(window, whole):
            text = _bounded(typed.text)
            if len(min(text, chosen, key=len).split()) < 2 or _times(typed.text, whole) != 1:
                continue
            head, found, tail = text.partition(chosen)
            if text in chosen or found and _joins(before, head) and _joins(tail, after, True):
                yield typed

    def before_cursor(self, window: int, before: str, untouched: bool) -> Typed | None:
        for typed in self._in(window):
            if typed is self.last and untouched and _same(before, typed.text):
                return typed
            if (typed is self.last or _sure(typed)) and _ends_with(before, typed.text):
                return typed
        return None

    def elsewhere(self, window: int, before: str, whole: str) -> Iterator[Typed]:
        """Texts that are in the rest of the box, newest first. When the same words are there more
        often than Bawk typed them, some were typed by hand."""
        for typed in self._in(window, whole):
            same = sum(t.text.split() == typed.text.split() for t in self._in(window, whole))
            if not 1 <= _times(typed.text, whole) <= same:
                continue
            spaces_added = typed is self.last and _ends_with(before.rstrip(), typed.text.rstrip())
            if _sure(typed) or spaces_added:
                yield typed

    def _in(self, window: int, whole: str = "") -> Iterator[Typed]:
        """The last one first, then the others, newest first. Those that are gone only count when
        there is nothing else in the whole box."""
        here = [typed for typed in reversed(self._texts) if typed.window == window]
        rest = _bounded(whole)
        for typed in sorted(self._gone.intersection(here), key=lambda typed: -len(typed.text)):
            rest = rest.replace(_bounded(typed.text), " ")
        if rest.strip() or not whole.strip():
            here = [typed for typed in here if typed not in self._gone]
        return iter(sorted(here, key=lambda typed: typed is not self.last))


def _sure(typed: Typed) -> bool:
    return len(typed.text.split()) >= _SURE


def _bounded(text: str) -> str:
    return f" {' '.join(text.split())} "


def _times(text: str, whole: str) -> int:
    """0 also when it is inside other words, as "the match" is in "the matches"."""
    words, bounded = " ".join(text.split()), _bounded(whole)
    parts = bounded.split(words) if words else []
    if any(a[-1:].isalnum() or b[:1].isalnum() for a, b in pairwise(parts)):
        return 0
    return max(len(parts) - 1, 0)


def _joins(one: str, other: str, start: bool = False) -> bool:
    """Both end, or start, with the same, as far as both are known."""
    a, b = "".join(one.split()), "".join(other.split())
    length = min(len(a), len(b))
    return not length or (a[:length] == b[:length] if start else a[-length:] == b[-length:])


def _same(before: str, typed: str) -> bool:
    """The text left of the cursor ends with what was typed, whatever its spaces look like."""
    here, there = "".join(before.split()), "".join(typed.split())
    spaces_added = len(before) - len(before.rstrip()) > len(typed) - len(typed.rstrip())
    return bool(there) and here.endswith(there[-150:]) and not spaces_added


def _ends_with(before: str, typed: str) -> bool:
    """Exactly, for when keys were used since: that many backspaces must not take anything else,
    and "ok" is not the end of "book"."""
    left = before[: len(before) - len(typed)]
    inside = left[-1:].isalnum() and typed[:1].isalnum()
    return bool(typed.strip()) and before.endswith(typed) and not inside
