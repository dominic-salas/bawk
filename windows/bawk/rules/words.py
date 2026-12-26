"""Dictionary spellings, snippets, and names seen on the screen."""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from functools import lru_cache


@dataclass(frozen=True)
class Term:
    word: str
    sounds_like: tuple[str, ...] = field(default=())


@dataclass(frozen=True)
class Snippet:
    cue: str
    text: str


# Shorter words are not matched in two parts: "Todo" would catch "to do".
_SPLITTABLE = 8


def _pieces(word: str) -> list[str]:
    """Letter and digit groups: "OpenGL" -> Open, GL."""
    if not word.isalnum():
        return [word]
    return re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+", word) or [word]


@lru_cache(maxsize=8192)
def _pattern(phrase: str) -> re.Pattern[str]:
    """Matches the same letters whatever the capitals, spaces or hyphens between pieces."""

    def spelled(piece: str) -> str:
        # An acronym may be heard letter by letter: "H D M I", "N.A.S.A." Two letters are only joined
        # by a dot, since "plan A I think" is not about AI. A long word may be heard as two: "air table".
        letters = [re.escape(c) for c in piece]
        if piece.isupper() and len(piece) == 2 and not alone:
            return "[ .-]?".join(letters)
        if piece.isupper() and len(piece) == 2:
            return r"\.?".join(letters)
        if piece.isupper() and 2 < len(piece) <= 5:
            return "[ .-]?".join(letters)
        return "[ -]?".join(letters) if len(piece) >= _SPLITTABLE else re.escape(piece)

    pieces = [p for part in re.split(r"[\s_-]+", phrase.strip()) for p in _pieces(part)]
    alone = len(pieces) == 1
    # The last dot of "the U.S. office" goes too, unless it also ends the sentence.
    last_dot = r"(?:(?<=\.\w)\.(?=(?-i:\s+[a-z])|[,;:?!]))?"
    return re.compile(
        r"(?<![\w@/])(?<!\w\.)" + "[ .-]?".join(map(spelled, pieces)) + rf"(?!\w){last_dot}",
        re.IGNORECASE,
    )


# Everyday words that are also names or acronyms. In small letters they are the everyday word.
_EVERYDAY = set(
    (
        "it us or in is am as at an so do go no me we he be by my to up on of if who was can has all will"
        " mark may bill pat grace hope art rose sue jack drew rob chase frank faith joy summer"
        " dawn miles max ray"
        " pam app and the for are not but you now new one two tag led add ad ram rip sad sea see set tip"
    ).split()
)


_DIGIT_WORDS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]


def _number_twins(phrase: str) -> set[str]:
    """ "PodZero" may arrive as "Pod0" once numbers are written with digits, and the reverse."""
    twins = {phrase}
    for digit, name in enumerate(_DIGIT_WORDS):
        # The number must be a piece of its own, so "Tone" is not "T1".
        if (
            phrase.lower().endswith(name)
            and re.search(r"\w[ _-]?$", phrase[: -len(name)])
            and (phrase[-len(name)].isupper() or phrase[-len(name) - 1] in " _-")
        ):
            twins.add(phrase[: -len(name)] + str(digit))
        elif len(phrase) > 2 and phrase.endswith(str(digit)) and not phrase[:-1][-1:].isdigit():
            twins.add(f"{phrase[:-1]} {name}")
    return twins


def apply_dictionary(text: str, terms: Iterable[Term]) -> str:
    ordered = sorted(terms, key=lambda t: len(t.word), reverse=True)
    for term in ordered:
        for heard in {*_number_twins(term.word), *term.sounds_like}:
            if heard.strip():
                text = _pattern(heard).sub(
                    lambda m, w=term.word: m[0] if m[0] in _EVERYDAY else w,  # type: ignore[misc]
                    text,
                )
    return text


def swap(text: str, misheard: Mapping[str, str]) -> str:
    """Ordinary words, which keep the capital of what they replace."""
    for heard, meant in misheard.items():
        text = _whole(heard).sub(
            lambda m, w=meant: w[0].upper() + w[1:] if m[0][0].isupper() else w,  # type: ignore[misc]
            text,
        )
    return text


@lru_cache(maxsize=512)
def _whole(phrase: str) -> re.Pattern[str]:
    said = r"[\s-]+".join(map(re.escape, phrase.split()))
    return re.compile(rf"(?<![\w'@/.]){said}(?![\w'@/])", re.IGNORECASE)


_COMMON = set(
    [
        "I",
        "I'm",
        "I'll",
        "I've",
        "I'd",
        "The",
        "This",
        "That",
        "There",
        "They",
        "We",
        "You",
        "He",
        "She",
        "It",
        "And",
        "But",
        "So",
        "If",
        "What",
        "When",
        "Where",
        "Why",
        "How",
        "Monday",
        "Tuesday",
        "Wednesday",
        "Thursday",
        "Friday",
        "Saturday",
        "Sunday",
        "January",
        "February",
        "March",
        "April",
        "May",
        "June",
        "July",
        "August",
        "September",
        "October",
        "November",
        "December",
        "Yes",
        "No",
        "Ok",
        "Okay",
        "Thanks",
        "Thank",
        "Hey",
        "Hi",
        "Hello",
        "Good",
        "Please",
        "Can",
        "Could",
        "Would",
        "Should",
        "Will",
        "Is",
        "Are",
        "Was",
        "Were",
        "Do",
        "Did",
        "Does",
        "Have",
        "Has",
        "Had",
        "Not",
        "New",
        "Send",
        "Reply",
        "Search",
        "Message",
        "Settings",
        "Back",
        "Today",
        "Tomorrow",
        "Yesterday",
        "My",
        "Your",
        "Our",
    ]
)
_NAME = re.compile(r"\b[A-Z][a-z]+(?:[A-Z][a-z]+)*\b")


def names_on_screen(context: str, limit: int = 40) -> list[str]:
    found = dict.fromkeys(n for n in _NAME.findall(context) if len(n) > 2 and n not in _COMMON)
    return list(found)[:limit]


def _sound(word: str) -> str:
    """A rough sound key: enough to tie Kathryn to Catherine, not Mark to Mike."""
    w = word.lower()
    for a, b in (
        ("ph", "f"),
        ("ck", "k"),
        ("sch", "sh"),
        ("th", "t"),
        ("c", "k"),
        ("q", "k"),
        ("z", "s"),
        ("wh", "w"),
        ("gh", "g"),
        ("j", "g"),
        ("x", "ks"),
    ):
        w = w.replace(a, b)
    first = "a" if w[0] in "aeiouy" else w[0]
    rest = re.sub(r"[aeiouyhw]", "", w[1:])
    return re.sub(r"(.)\1+", r"\1", first + rest)


def match_names(text: str, names: list[str]) -> str:
    """Respells a heard name as the on-screen one when they sound the same.

    Only words already written as names inside a sentence are touched, because matching
    everyday words by sound changes meaning.
    """
    if not names:
        return text
    known = set(names)

    def swap(m: re.Match[str]) -> str:
        word = m[0]
        starts_sentence = re.search(r"(?:^|[.!?\n]\s*)$", text[: m.start()]) is not None
        if word in known or word in _COMMON or starts_sentence:
            return word
        close = [
            n
            for n in names
            if _sound(n) == _sound(word)
            and SequenceMatcher(None, n.lower(), word.lower()).ratio() >= 0.6
        ]
        return close[0] if len(close) == 1 else word

    return _NAME.sub(swap, text)
