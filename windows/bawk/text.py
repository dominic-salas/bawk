"""Turns what the speech model heard into the text to type, with fixed rules only. When it is not
clear what was meant, the words stay as they are."""

import re
from dataclasses import dataclass

from bawk.rules import measures, numbers, speech_habits, spoken_format, style, words
from bawk.rules.safely import safely
from bawk.rules.style import Category, Style
from bawk.rules.words import Snippet
from bawk.settings import Settings
from bawk.style import letters, shorts, texting
from bawk.style.spelling import spell

# Mishearings that only the words around them can settle.
_SPLIT = [
    (re.compile(heard, re.IGNORECASE), meant)
    for heard, meant in (
        (r"\b(to)[ -]morrow\b", r"\1morrow"),
        (
            r"(?<!\bday )(?<!\bmorning )(?<!\bdawn )(?<!\bnight )\b(to) night(?=\s*(?:[.,!?]|$))",
            r"\1night",
        ),
    )
]


@dataclass(frozen=True)
class Place:
    """Where the words go, as far as it matters for writing them."""

    category: Category = Category.OTHER
    style: Style = Style.FORMAL
    before: str | None = None  # the text left of the cursor, None when unknown
    after: str = ""
    one_line: bool = False  # a new line would do something else here, such as submit
    title: bool = False  # a subject line or a search box: no full stop
    names: str = ""  # text on the screen that may hold names, such as the window's title


def write(raw: str, mine: Settings, place: Place) -> str:
    raw = raw.strip()
    if not raw:
        return ""
    if (saved := saved_text(raw, mine.saved_texts)) is not None:
        return fit(saved, place, restyle=False)
    text = tidy(safely(_joined, raw), mine, place)
    if place.title:
        text = re.sub(r"(?<!\.)\.$", "", text)
    if place.one_line:
        text = re.sub(r"\s*\n\s*", " ", text)
    return safely(lambda text: fit(text, place), text)


def _joined(raw: str) -> str:
    for heard, meant in _SPLIT:
        raw = heard.sub(meant, raw)
    return raw


def tidy(raw: str, mine: Settings, place: Place) -> str:
    """One step after the other. A step that fails is left out, so the words are never lost."""

    def known(text: str) -> str:
        return words.apply_dictionary(text, mine.terms)

    text = said = speech_habits.clean(raw.replace("’", "'"))
    for step in (
        lambda text: words.swap(text, mine.misheard),
        spoken_format.code_names,
        known,
    ):
        text = safely(step, text)
    if code := spoken_format.only_code(said, text):
        return code
    for step in (
        spoken_format.punctuation,
        spoken_format.lists,
        numbers.to_digits,
        measures.corrected,
        measures.clock,
        lambda text: words.match_names(text, words.names_on_screen(place.names)),
        speech_habits.capitalize_sentences,
        known,
        lambda text: spell(text, mine.spelling),
        known,  # it has the last word, so that a name such as "Color Labs" is not respelled
        lambda text: _styled(text, mine, place),
        lambda text: _ended(text, mine, place),
        lambda text: _laid_out(text, place),
    ):
        text = safely(step, text)
    return text


def _styled(text: str, mine: Settings, place: Place) -> str:
    if place.style is Style.TEXTING:
        return texting.shorten(text, mine)
    return letters.written_out(text) if place.style is Style.FORMAL else text


def _ended(text: str, mine: Settings, place: Place) -> str:
    keep = {part for word in mine.words for part in word.split()} | set(mine.shorts.values())
    return style.apply(text, place.style, place.category, keep)


def _laid_out(text: str, place: Place) -> str:
    begins = not (place.before or "").strip()
    letter = place.style is Style.FORMAL and place.category is Category.EMAIL
    return letters.laid_out(text) if letter and begins and not place.title else text


def rewrite(tone: Style, said: str, typed: str, mine: Settings, place: Place) -> str:
    """For "make it formal". `said` is what was heard, or "" when only the text is known."""
    here = Place(place.category, tone, one_line=place.one_line, title=place.title)
    return around(typed, write(said or shorts.in_full(typed), mine, here))


def around(old: str, new: str) -> str:
    """With the spaces that were around the old text."""
    bare = old.strip()
    if not bare:
        return new
    start = old.index(bare)
    return old[:start] + new.strip() + old[start + len(bare) :]


_ASK = re.compile(r"^(?:type|insert|paste|write|put|drop)(?: in)? ", re.IGNORECASE)


def saved_text(raw: str, snippets: tuple[Snippet, ...]) -> str | None:
    """The saved text, when all that was said is its cue: "my address", "type my address". Commas
    separate more than one cue."""
    said = raw.strip().replace("’", "'").rstrip(".!?,").lower()
    asked = {said, _ASK.sub("", said)}
    return next(
        (s.text for s in snippets if asked & {c.strip().lower() for c in s.cue.split(",")}), None
    )


# Only everyday openers are lowered in the middle of a sentence. Another capital could be a name.
OPENERS = set(
    "the a an and but or so if in on at to for of with from by as is are was were be do does did"
    " can could should would will it it's its this that these those there then than when where what"
    " who why how we you he she they my your his her our their me not no yes also just maybe please"
    " because while let let's".split()
)


def fit(text: str, place: Place, restyle: bool = True) -> str:
    """Joined to what is already there: a space where one is missing, and no capital in the
    middle of a sentence."""
    if not text:
        return text
    gap = " " if place.after[:1].isalnum() and not text[-1].isspace() else ""
    before = place.before
    if not before:
        return text + gap
    last, left = before[-1], before.rstrip(" ")
    if restyle and left and last != "\n" and (left[-1].isalnum() or left[-1] in ",;("):
        first = re.match(r"[A-Za-z']*", text)
        acronym = first and len(first[0]) > 1 and first[0].isupper()
        if first and not acronym and first[0].lower() in OPENERS:
            text = text[0].lower() + text[1:]
    joined = last.isspace() or last in "([{\"'/@#-_" or text[0] in ".,;:!?)\n"
    return ("" if joined else " ") + text + gap
