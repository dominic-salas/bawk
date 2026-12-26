"""Finds words the person fixed by hand after they were typed."""

import re
from collections.abc import Callable, Collection, Mapping
from difflib import SequenceMatcher
from functools import cache
from pathlib import Path
from typing import NamedTuple

_WORD = re.compile(r"[^\W_][\w'+-]*")
_ORDINARY = set(
    "a i am an and any are as at be but by can did do for get go got had has he her him his how if"
    " in is it its me my no not of off oh on one or our out so the they this to too two up us was"
    " we who why yes you".split()
)
_SKIPPED = {"a", "an", "the", "of", "per", "to", "and", "in", "for"}
_LONGEST_PHRASE, _LONGEST_FIX = 8, 3  # words

Fix = tuple[str, str]  # what was typed, what the person made of it


class Fixes(NamedTuple):
    names: tuple[Fix, ...] = ()
    words: tuple[Fix, ...] = ()  # ordinary ones that were misheard
    shorts: tuple[Fix, ...] = ()
    lengthened: tuple[Fix, ...] = ()  # short forms the person did not want
    reverted: tuple[Fix, ...] = ()  # what was learned before, and is wrong


class Known(NamedTuple):
    """What tells a misheard word from other wording."""

    names: Mapping[str, str] = {}  # by how they look in small letters
    common: Collection[str] = ()  # everyday words; without them only known names are learned
    undoes: Callable[[str, str], bool] = lambda short, said: False
    learned: Callable[[str, str], bool] = lambda heard, meant: False


@cache
def common_words() -> frozenset[str]:
    file = Path(__file__).with_name("data") / "common_words.txt"
    return frozenset(file.read_text(encoding="utf-8").split())


def fixes(typed: str, now: str, known: Known) -> Fixes | None:
    """`now` is the field's text, which may hold more than was typed. None when it no longer holds
    what was typed."""
    old, new = _WORD.findall(typed.replace("’", "'")), _WORD.findall(now.replace("’", "'"))
    if not old or not new or len(old) > 400 or len(new) > 2000:
        return None
    match = SequenceMatcher(None, [w.lower() for w in old], [w.lower() for w in new], False)
    kept = sum(block.size for block in match.get_matching_blocks())
    found: dict[str, list[Fix]] = {kind: [] for kind in Fixes._fields}

    def sort(a: int, b: int, c: int, d: int) -> bool:
        nonlocal kept
        heard = " ".join(old[a:b])
        # Next to an edge there can be other text, which is no part of the fix.
        spans = [(c, d)] if 0 < a and b < len(old) else []
        for size in range(min(d - c, _LONGEST_PHRASE), 0, -1):
            spans += [(d - size, d)] * (a == 0) + [(c, c + size)] * (b == len(old))
        for start, end in spans:
            meant = " ".join(new[start:end])
            kind = _kind(
                heard, meant, known, end - start == min(b - a, d - c) or 0 < a < b < len(old)
            )
            if kind:
                name = known.names.get(meant.lower(), meant) if kind == "names" else meant
                found[kind].append((heard, name))
                kept += b - a if kind in ("shorts", "lengthened") else 0
                return True
        return False

    for kind, a, b, c, d in match.get_opcodes():
        if kind != "replace" or b - a > _LONGEST_PHRASE:
            continue
        pairs = [(a + n, c + n) for n in range(b - a)] if b - a == d - c > 1 else []
        if pairs and all(_kind(old[i], new[j], known, True) for i, j in pairs):
            pass  # neighbours, each fixed by itself
        elif sort(a, b, c, d):
            continue
        for i, j in pairs:
            sort(i, i + 1, j, j + 1)
    # A field without most of these words was sent, cleared or rewritten.
    return Fixes(*map(tuple, found.values())) if kept * 2 >= len(old) else None


def _kind(heard: str, meant: str, known: Known, whole: bool) -> str | None:
    """Which of the Fixes this is. Not `whole` when `meant` may be part of more."""
    if is_short_form(heard, meant, known.common):
        return "shorts"
    if known.undoes(heard, meant):
        return "lengthened"
    if known.learned(meant, heard):
        return "reverted"
    if not whole or max(heard.count(" "), meant.count(" ")) >= _LONGEST_FIX:
        return None
    if _is_name(heard, meant, known):
        return "names"
    return "words" if _is_misheard(heard, meant, known.common) else None


class Watch:
    """Looks at the field again and again. Only what was the same twice counts: a look can come
    halfway through a word, and the text can be sent before the next one."""

    def __init__(self, compare: Callable[[str], Fixes | None]) -> None:
        self._compare = compare
        self._last = self._compared = ""
        self.found = Fixes()

    def see(self, now: str) -> bool:
        """False when the text was sent or cleared."""
        if not now.strip():
            return False
        if now == self._last != self._compared:
            self._compared = now
            self.found = self._compare(now) or self.found
        self._last = now
        return True


def is_short_form(said: str, short: str, common: Collection[str] = ()) -> bool:
    """True for "for your information" and "fyi", or "tomorrow" and "tmr"."""
    said, short = said.lower().replace("'", ""), short.lower()
    if not re.fullmatch(r"[a-z][a-z0-9]{1,5}", short) or short in _ORDINARY:
        return False
    words = said.split()
    if not all(word.isalpha() for word in words):
        return False
    if len(words) == 1:
        # "Asked" to "ask" and "playing" to "play" are other wording. Dropped vowels are not.
        return (
            len(short) * 3 <= len(said) * 2
            and not said.startswith(short)
            and not set(short[1:]) & set("aeiou")
            and _covers(words, short)
        )
    telling = [word for word in words if word not in _SKIPPED]
    if short in ("".join(w[0] for w in words), "".join(w[0] for w in telling)):
        return True
    # "The shops" to "shop" is other wording too.
    return (
        len(telling) > 1
        and short not in common
        and sum(map(len, words)) > len(short) + 1
        and _covers(words, short)
    )


def _covers(words: list[str], short: str) -> bool:
    """Every word gives its first letter, and may give more of its letters in order."""
    if not words:
        return not short
    word, rest = words[0], words[1:]
    if rest and word in _SKIPPED and _covers(rest, short):
        return True
    if not short or short[0] != word[0]:
        return False
    at = 0
    for taken in range(1, len(short) + 1):
        if taken > 1:
            at = word.find(short[taken - 1], at + 1)
        if at < 0:
            return False
        if _covers(rest, short[taken:]):
            return True
    return False


def _is_name(heard: str, meant: str, known: Known) -> bool:
    """A name that sounds alike, not another choice of words. A capital alone does not tell: it can
    open a sentence."""
    if heard.lower() == meant.lower() or len(meant) < 3 or _alike(heard, meant) < 0.5:
        return False
    if _is_common(heard, known):
        return False
    if meant.lower() in known.names:
        return True
    return bool(known.common) and meant[0].isupper() and not _is_common(meant.split()[0], known)


def _is_common(word: str, known: Known) -> bool:
    """One everyday word: "mark" may not become "Marc" everywhere. "Cath rin" may be "Kathryn"."""
    small = word.lower()
    return small in _ORDINARY or small in known.common


def _is_misheard(heard: str, meant: str, common: Collection[str]) -> bool:
    """An ordinary word that sounds alike. What was heard may not be an everyday word:
    "quod" can always be "quad", but "their" is not always "there"."""
    words = heard.lower().split()
    if not common or all(word in common or word in _ORDINARY for word in words):
        return False
    if not re.fullmatch(r"[a-z' -]{3,}", meant) or not re.fullmatch(r"[a-z' ]{3,}", heard.lower()):
        return False
    if heard.lower().startswith(meant) or meant.startswith(heard.lower()):
        return False  # "older" to "old"
    return _alike(heard, meant) >= 0.7


def _alike(heard: str, meant: str) -> float:
    return SequenceMatcher(None, _plain(heard), _plain(meant)).ratio()


def _plain(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())
