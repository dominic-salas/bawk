"""Writes spoken numbers, times, money and percentages with digits."""

from __future__ import annotations

import re

_UNITS = {
    w: i
    for i, w in enumerate(
        [
            "zero",
            "one",
            "two",
            "three",
            "four",
            "five",
            "six",
            "seven",
            "eight",
            "nine",
            "ten",
            "eleven",
            "twelve",
            "thirteen",
            "fourteen",
            "fifteen",
            "sixteen",
            "seventeen",
            "eighteen",
            "nineteen",
        ]
    )
}
_TENS = {
    w: i * 10
    for i, w in enumerate(
        ["twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"], 2
    )
}
_SCALES = {"thousand": 1_000, "million": 1_000_000, "billion": 1_000_000_000}
_ORDINALS = {
    w: i
    for i, w in enumerate(
        [
            "first",
            "second",
            "third",
            "fourth",
            "fifth",
            "sixth",
            "seventh",
            "eighth",
            "ninth",
            "tenth",
            "eleventh",
            "twelfth",
            "thirteenth",
            "fourteenth",
            "fifteenth",
            "sixteenth",
            "seventeenth",
            "eighteenth",
            "nineteenth",
        ],
        1,
    )
} | {"twentieth": 20, "thirtieth": 30}

_WORD = "|".join(sorted([*_UNITS, *_TENS, *_SCALES, "hundred"], key=len, reverse=True))
_SPAN = re.compile(rf"(?<!\d-)\b(?:{_WORD})\b(?:(?:[ -]| and )(?:{_WORD})\b)*", re.IGNORECASE)
_N = r"\d[\d,]*(?:\.\d+)?"
_MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"


def _below_hundred(words: list[str]) -> int | None:
    if len(words) == 1:
        return _UNITS.get(words[0], _TENS.get(words[0]))
    if len(words) == 2 and words[0] in _TENS and 1 <= _UNITS.get(words[1], 0) <= 9:
        return _TENS[words[0]] + _UNITS[words[1]]
    return None


def _cardinal(words: list[str]) -> int | None:
    """Value of a normally spoken number, or None when the words don't form one."""
    total, rest, last_scale = 0, words, 10**12
    while rest:
        at = next((i for i, w in enumerate(rest) if w in _SCALES), None)
        group = rest if at is None else rest[:at]
        scale = 1 if at is None else _SCALES[rest[at]]
        if scale >= last_scale:
            return None
        value = _below_thousand(group)
        if value is None:
            return None
        total, last_scale = total + value * scale, scale
        rest = [] if at is None else rest[at + 1 :]
    return total


def _below_thousand(words: list[str]) -> int | None:
    if "hundred" not in words:
        return _below_hundred(words)
    at = words.index("hundred")
    head, tail = _below_hundred(words[:at]), words[at + 1 :]
    if head is None or head == 0:
        return None
    if not tail:
        return head * 100
    low = _below_hundred(tail)
    return None if low is None else head * 100 + low


def _year(words: list[str]) -> int | None:
    for split in (1, 2):
        head, tail = _below_hundred(words[:split]), _below_hundred(words[split:])
        if head in (18, 19, 20, 21) and tail is not None and tail >= 10:
            return head * 100 + tail
    return None


# In "twenty fifteen minute sessions" the pair is two numbers, not the year 2015.
_COUNTED_NOUN = (
    r"(?:seconds?|minutes?|hours?|days?|weeks?|months?|years?|dollars?|cents?|bucks|percent|per cent|people"
    r"|men|women|children|feet|foot|inch|inches|miles?|pounds?|grams?|kilos?|watts?|volts?|amps?"
    r"|mm|cm|km|kg|lbs?|k|%)"
)
_BEFORE_COUNTED = re.compile(rf"[ -]{_COUNTED_NOUN}\b", re.IGNORECASE)
_BEFORE_TIME = re.compile(r"\b(?:at|by|until|till|around|before|after|from|to)\s+$", re.IGNORECASE)
_HALF_DAY_NEXT = re.compile(r"\s*[ap]\.?\s?m\b", re.IGNORECASE)


def _write(match: re.Match[str]) -> str:
    original = match[0]
    before, after = match.string[: match.start()], match.string[match.end() :]
    joined = " and " in original.lower()
    words = [w for w in re.split(r"[ -]", original.lower()) if w != "and"]
    digits = [str(_UNITS[w]) for w in words if _UNITS.get(w, 10) < 10]
    if len(words) >= 3 and len(digits) == len(words) and not joined:
        if digits == [str(i) for i in range(1, len(digits) + 1)]:
            return original  # Counting aloud: "testing one two three".
        return _phone("".join(digits))
    if joined and not re.search(r"(?:hundred|thousand|million) and ", original.lower()):
        # "five and six" is two numbers, not one.
        return " and ".join(_SPAN.sub(_write, part) for part in re.split(r"(?i) and ", original))
    value = _cardinal(words)
    if value is not None:
        return original if value < 10 and len(words) == 1 else _group(value)
    if joined:
        return original
    year = _year(words)
    if year is not None and not _BEFORE_COUNTED.match(after):
        return str(year)
    # A pair such as "two thirty" is a time only where a time fits. "Fifty fifty" stays as it is.
    is_time = _BEFORE_TIME.search(before) or _HALF_DAY_NEXT.match(after)
    if len(words) <= 3 and not (is_time and (_below_hundred(words[1:]) or 0) >= 10):
        return original
    # A run of separate numbers: keep each one apart.
    out, i = [], 0
    while i < len(words):
        for size in range(len(words) - i, 0, -1):
            part = _cardinal(words[i : i + size])
            if part is not None:
                out.append(str(part))
                i += size
                break
        else:
            return original
    return " ".join(out)


def _phone(digits: str) -> str:
    return f"{digits[:3]}-{digits[3:6]}-{digits[6:]}" if len(digits) == 10 else digits


def _group(value: int) -> str:
    for name in ("billion", "million"):
        if value >= _SCALES[name] and value % (_SCALES[name] // 10) == 0:
            return f"{value / _SCALES[name]:g} {name}"
    return f"{value:,}" if value >= 10_000 else str(value)


_SMALL = "|".join(w for w, v in _UNITS.items() if v < 10)


def _small_digit(text: str) -> str:
    return str(_UNITS.get(text.lower(), text))


_DECIMAL = re.compile(
    rf"\b((?:{_WORD})(?:[ -](?:{_WORD}))*|{_N}) point ((?:(?:{_SMALL}|\d+)\b ?)+)", re.IGNORECASE
)
_LEADING_A = re.compile(
    rf"(?<!\bhalf )\ba (hundred|thousand)\b(?=(?: and)? (?:{_WORD})\b)", re.IGNORECASE
)


def _decimal(match: re.Match[str]) -> str:
    if match[1].lower() == "one" and re.search(
        r"\bat $", match.string[: match.start()], re.IGNORECASE
    ):
        return match[0]  # "At one point five people left."
    whole = _small_digit(_SPAN.sub(_write, match[1]))
    after = "".join(_small_digit(w) for w in match[2].split())
    return f"{whole}.{after}" + (" " if match[2].endswith(" ") else "")


def to_digits(text: str) -> str:
    text = _spoken_ordinals(text)
    text = _DECIMAL.sub(_decimal, text)
    text = _LEADING_A.sub(r"one \1", text)
    text = re.sub(r"(\d) (million|billion)\b", "\\1\u00a0\\2", text, flags=re.IGNORECASE)
    text = _SPAN.sub(_write, text).replace("\u00a0", " ")

    def small(pattern: str, template: str) -> None:
        nonlocal text
        text = re.sub(
            pattern,
            lambda m: template.format(*(_small_digit(g) if g else "" for g in m.groups())),
            text,
            flags=re.IGNORECASE,
        )

    n = rf"({_N}|{_SMALL})"
    small(rf"\b{n} per ?cent\b", "{}%")
    text = re.sub(
        rf"(?<![$\w.,-]){n} dollars? and (\d{{1,2}}|{_SMALL}) cents?\b",
        lambda m: f"${_small_digit(m[1])}.{_small_digit(m[2]).zfill(2)}",
        text,
        flags=re.IGNORECASE,
    )
    # "Two or three dollars" would read "two or $3", and "two dollar bills" are not worth $2.
    alone = r"(?<![$\w.,-])(?<! or )(?<! to )(?<! and )"
    small(rf"{alone}{n} (million|billion) dollars?\b", "${} {}")
    small(rf"{alone}{n} (?:dollars?|bucks)\b(?! (?:bills?|signs?|stores?|menus?)\b)", "${}")

    # Clock times.
    half_day = r"([ap])\.?\s?m\b\.?"

    def clock(m: re.Match[str]) -> str:
        hour, minute = _small_digit(m[1]), m[2]
        if not 1 <= int(hour) <= 12 or (minute and int(minute) > 59):
            return m[0]
        ends_sentence = m[0].endswith(".") and re.match(r"\s*$|\s+[A-Z]|[A-Za-z]", text[m.end() :])
        spoken = f"{hour}:{minute.zfill(2)}" if minute else hour
        return f"{spoken} {m[3].upper()}M" + ("." if ends_sentence else "")

    text = re.sub(
        rf"(?<![$.:\d])\b(\d{{1,2}}|{_SMALL})(?:(?::| | oh )(\d{{1,2}}))? ?{half_day}(?! I\b)",
        clock,
        text,
        flags=re.IGNORECASE,
    )
    small(rf"\b(\d{{1,2}}|{_SMALL}) o'?clock\b", "{} o'clock")
    text = re.sub(
        rf"\b(at|by|until|till|around|before|after|from|to) ([1-9]|1[0-2]|{_SMALL}) ([1-5]\d)\b"
        rf"(?![.,:]?\d| ?[%\d]|[ -]{_COUNTED_NOUN}\b)",
        lambda m: f"{m[1]} {_small_digit(m[2])}:{m[3]}",
        text,
        flags=re.IGNORECASE,
    )
    # A bare hour after "at": "coffee at three". Not "at one of", "at two different".
    text = re.sub(
        rf"(?<!\blook )(?<!\blooking )(?<!\blooked )\bat ({_SMALL})"
        r"(?=\s*(?:[.,!?;]|$|\s(?:today|tomorrow|tonight|on|in the|if|but|for|then)\b))",
        lambda m: f"at {_small_digit(m[1])}",
        text,
        flags=re.IGNORECASE,
    )
    return _dates(text)


def _ordinal(value: int) -> str:
    suffix = "th" if 10 <= value % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(value % 10, "th")
    return f"{value}{suffix}"


_FIRST_TO_NINTH = "|".join(w for w, v in _ORDINALS.items() if v < 10)
_TENS_ORDINAL = re.compile(
    rf"(?<!hundred )(?<!hundred and )(?<!thousand )\b({'|'.join(_TENS)})[ -]({_FIRST_TO_NINTH})\b"
    r"(?! \w{3,}s\b)",
    re.IGNORECASE,
)
_ENDS_DATE = re.compile(
    r"\s*(?:[.,!?;]|$)|\s+(?:of|at|and|or|to|through|until|if|for|is|was|works)\b", re.IGNORECASE
)
_STARTS_DATE = re.compile(rf"\b(?:the|{_MONTHS}) $", re.IGNORECASE)


def _spoken_ordinals(text: str) -> str:
    """ "The twenty third" becomes "the 23rd", while "a thirty second timer" is a length of time."""

    def write(m: re.Match[str]) -> str:
        is_date = _STARTS_DATE.search(text[: m.start()]) and _ENDS_DATE.match(text[m.end() :])
        if m[2].lower() == "second" and not is_date:
            return m[0]
        return _ordinal(_TENS[m[1].lower()] + _ORDINALS[m[2].lower()])

    return _TENS_ORDINAL.sub(write, text)


def _dates(text: str) -> str:
    names = "|".join(sorted(_ORDINALS, key=len, reverse=True))
    text = re.sub(
        rf"\b({_MONTHS}) ({names})\b", lambda m: f"{m[1]} {_ORDINALS[m[2].lower()]}", text
    )
    # "March two" is a date, "May one of us go" is not.
    text = re.sub(
        rf"\b({_MONTHS}) ({_SMALL})(?=\s*(?:[.,!?;]|$))",
        lambda m: f"{m[1]} {_small_digit(m[2])}",
        text,
    )
    text = re.sub(rf"\b({_MONTHS}) (\d{{1,2}})(?:st|nd|rd|th)\b", r"\1 \2", text)
    return re.sub(rf"\b({_MONTHS}) (\d{{1,2}}) ((?:19|20)\d\d)\b", r"\1 \2, \3", text)
