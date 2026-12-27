"""Spoken punctuation, line breaks, lists and code-style names."""

from __future__ import annotations

import re
from collections.abc import Callable

# A spoken mark or break is just a word after one of these: "a comma", "our new line".
_JUST_A_WORD = re.compile(
    r"\b(?:an?|the|this|that|any|each|every|one|no|my|your|his|her|its|our|their|some|another|new|old"
    r"|first|second|third|last|next|same|missing|extra|add|put|use|type|insert|remove|need|want|with"
    r"|without|per|have|has)[ \t]+$",
    re.IGNORECASE,
)
_ALSO_BEFORE = {
    "period": "whole|entire|certain|trial|grace|time|notice|waiting|exam|billing|pay|cooling|off|probation"
    "|test|testing|rest|recovery|lunch|holiday|class|short|long|brief|limited|extended|busy|quiet|slow"
    "|rental|retention|transition|review|return|refund|warranty|study|free",
    "comma": "and|or|of|oxford|serial",
    "colon": "and|or|of",
    "question mark": "big|huge|giant|real|major|and|or|of",
    "full stop": "sudden|complete|and|or|of",
}
_WORD_BEFORE = {
    name: re.compile(rf"\b(?:{words})[ \t]+$", re.IGNORECASE)
    for name, words in _ALSO_BEFORE.items()
}
# "A two week period", but not "see you next week period".
_LENGTH = re.compile(
    r"\b(?:an?|one|two|three|four|five|six|seven|eight|nine|ten|\d+)[ -]"
    r"(?:second|minute|hour|day|week|month|year)"
    r"[ \t]+$",
    re.IGNORECASE,
)
_EDGE = r"[ \t]*[,.]?[ \t]*"

_BREAKS = [
    (re.compile(rf"{_EDGE}\b(?P<name>new paragraph)\b[,.]?[ \t]*", re.I), "\n\n"),
    (
        re.compile(
            rf"{_EDGE}\b(?P<name>new ?line|next line)\b"
            r"(?! (?:of|managers?|items?|cook|up|character)\b)[,.]?[ \t]*",
            re.I,
        ),
        "\n",
    ),
]
_MARKS = [
    (re.compile(rf"[,.?!]?[ \t]+\b(?P<name>{name})\b[,.?!]*", re.I), mark)
    for name, mark in (
        ("question mark", "?"),
        ("exclamation (?:mark|point)", "!"),
        ("semi-?colon", ";"),
        (r"colon(?! (?:cancer|health|cleanse|surgery|exam|polyps?|infection)\b)", ":"),
        ("comma", ","),
        ("full stop", "."),
    )
]
# "Period" is also an everyday word, so it only counts where a sentence can end.
_PERIOD = re.compile(r"[ \t]*,?[ \t]+\b(?P<name>period)\b(?:[.,]|(?=\s+[A-Z])|\s*$)", re.I | re.M)
_PAIRS = [
    (
        re.compile(
            r"\bopen (?:paren(?:thesis)?|bracket)\b,?\s*(.+?)[,.]?\s*\bclose (?:paren(?:thesis)?|bracket)\b",
            re.I,
        ),
        r"(\1)",
    ),
    (
        re.compile(
            r"\b(?:open )?quote\b,?\s*(.+?)[,.]?\s*\b(?:close quote|unquote|end quote)\b", re.I
        ),
        r'"\1"',
    ),
]

_STOP = set(
    [
        "a",
        "an",
        "the",
        "in",
        "on",
        "at",
        "to",
        "for",
        "of",
        "with",
        "and",
        "or",
        "but",
        "is",
        "are",
        "was",
        "were",
        "be",
        "as",
        "from",
        "by",
        "that",
        "which",
        "over",
        "than",
        "instead",
        "because",
        "so",
        "then",
        "if",
        "when",
        "it",
        "we",
        "i",
        "you",
        "they",
        "should",
        "would",
        "could",
        "can",
        "will",
        "not",
        "no",
        "vs",
        "versus",
        "like",
        "looks",
        "works",
        "has",
        "everywhere",
        "here",
        "there",
        "please",
        "style",
        "naming",
        "convention",
        "conventions",
        "names",
        "variables",
        "functions",
        "throughout",
        "too",
        "only",
        "now",
        "rather",
    ]
)
_CASES: dict[str, Callable[[list[str]], str]] = {
    "camel": lambda w: w[0].lower() + "".join(x.capitalize() for x in w[1:]),
    "pascal": lambda w: "".join(x.capitalize() for x in w),
    "snake": lambda w: "_".join(x.lower() for x in w),
    "kebab": lambda w: "-".join(x.lower() for x in w),
}
_CASE = re.compile(r"\b(camel|pascal|snake|kebab)[ -]?case,?((?: [A-Za-z0-9]+)+)", re.I)
_ALL_CAPS = re.compile(r"(?<!\bin )(?<!\buse )\ball caps ([A-Za-z]+)\b", re.I)

_NUMBERED = re.compile(
    r"\b(?:number|item) (one|two|three|four|five|six|seven|eight|nine|\d+)\b[,.:]?\s*", re.I
)
_COUNTED = re.compile(
    r"(?:^|(?<=[.!?:,]\s))(one|two|three|four|five|six|seven|eight|nine)[,.:]\s+", re.I
)
_BULLET = re.compile(r"\b(?:next bullet(?: point)?|bullet point)\b[,.:]?\s*", re.I)
# "The first bullet point is wrong" and "the number one reason" talk about a list, or about no list.
_NOT_A_MARK = re.compile(
    r"\b(?:an?|the|this|that|my|your|our|his|her|their|first|second|third|last|each|every|another|one"
    r"|player|is|was|are|be|am|we're|I'm|you're|he's|she's|they're|it's)\s+$",
    re.IGNORECASE,
)
_ITEM_EDGE = re.compile(r"(?:^|[,.;:!?\n]|\band)\s*$", re.IGNORECASE)
_ORDER = ["one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]


def code_names(text: str) -> str:
    def join(m: re.Match[str]) -> str:
        words = m[2].split()
        end = next((i for i, w in enumerate(words) if w.lower() in _STOP), len(words))
        if end < 2:
            return m[0]  # "Use snake case everywhere" names a style, not a variable.
        rest = " ".join(words[end:])
        return _CASES[m[1].lower()](words[:end]) + (f" {rest}" if rest else "")

    text = _CASE.sub(join, text)
    return _ALL_CAPS.sub(lambda m: m[0] if m[1].lower() in _STOP else m[1].upper(), text)


# "Max retry count" can also come out of the word list as "maxRetryCount".
_CODE = re.compile(r"[a-z][a-z0-9]*[A-Z]\w*|\w*[^\W_]_\w+")
_ONE_NAME = re.compile(r"(\w+(?:-\w+)*)\.?")


def only_code(said: str, text: str) -> str:
    """The code name when nothing else was said, or "". An editor needs it without a full stop."""
    name = _ONE_NAME.fullmatch(text.strip())
    return name[1] if name and (_CASE.match(said) or _CODE.fullmatch(name[1])) else ""


def _place(word: str) -> int:
    return int(word) if word.isdigit() else _ORDER.index(word.lower()) + 1


def _split_items(text: str, pattern: re.Pattern[str], numbered: bool) -> str | None:
    marks = list(pattern.finditer(text))
    if len(marks) < 2 or any(_NOT_A_MARK.search(text[: m.start()]) for m in marks):
        return None
    if numbered and len(marks) == 2 and not _ITEM_EDGE.search(text[: marks[1].start()]):
        return None
    if numbered and [_place(m[1]) for m in marks] != list(range(1, len(marks) + 1)):
        return None
    intro = text[: marks[0].start()].strip().rstrip(",.;:")
    ends = [m.start() for m in marks[1:]] + [len(text)]
    items = [text[m.end() : end].strip() for m, end in zip(marks, ends, strict=True)]
    if not all(items):
        return None
    lines = []
    for i, item in enumerate(items, 1):
        item = re.sub(r"[,;]?\s*\band$", "", item).rstrip(" ,;")
        if item.count(".") == 1 and item.endswith("."):
            item = item[:-1]
        lines.append((f"{i}. " if numbered else "- ") + item[:1].upper() + item[1:])
    head = f"{intro}:\n" if intro else ""
    return head + "\n".join(lines)


def lists(text: str) -> str:
    for pattern, numbered in ((_NUMBERED, True), (_COUNTED, True), (_BULLET, False)):
        made = _split_items(text, pattern, numbered)
        if made is not None:
            return made
    return text


def _is_word(match: re.Match[str]) -> bool:
    before = match.string[: match.start("name")]
    name = match["name"].lower()
    if _JUST_A_WORD.search(before) or (name == "period" and _LENGTH.search(before)):
        return True
    return name in _WORD_BEFORE and _WORD_BEFORE[name].search(before) is not None


def punctuation(text: str) -> str:
    for pattern, replacement in _PAIRS:
        text = pattern.sub(replacement, text)
    for pattern, mark in [*_MARKS, (_PERIOD, ".")]:
        text = pattern.sub(lambda m, mark=mark: m[0] if _is_word(m) else mark, text)  # type: ignore[misc]
    for pattern, replacement in _BREAKS:
        text = pattern.sub(
            lambda m, r=replacement: m[0] if _is_word(m) else _end_line(m) + r,  # type: ignore[misc]
            text,
        )
    return text


def _end_line(match: re.Match[str]) -> str:
    """Keeps the full stop heard before a line break, and drops a comma."""
    return "." if match[0].lstrip().startswith(".") else ""
