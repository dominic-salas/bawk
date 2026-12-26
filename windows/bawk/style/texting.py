"""The Texting style: short forms, digits and small letters."""

import re

from bawk.settings import Settings
from bawk.style import shorts

# The speech model writes these in capitals.
_SHOUTED = re.compile(
    r"\b(?:LOL|LMAO|OMG|WTF|BTW|IDK|TBH|NGL|IMO|IMHO|FR|RN|BRB|GG|SMH|OK|ASAP|IRL|FYI|JK|NVM|LMK"
    r"|IDC|OMW|AFK|TLDR|TTYL|TTYS|WDYM|NP)\b"
)
_CLOCK = re.compile(r"\b(\d{1,2}(?::\d\d)?) ([ap])\.?m\b", re.IGNORECASE)
# "One" stays a word, and so does "one or two".
_DIGITS = {w: str(n) for n, w in enumerate("two three four five six seven eight nine".split(), 2)}
_SMALL_NUMBER = re.compile(
    rf"(?<![\w-])(?<!\bone or )(?<!\bthe )(?:{'|'.join(_DIGITS)})(?![\w-])", re.IGNORECASE
)


def shorten(text: str, settings: Settings) -> str:
    text = shorts.shorten(text, settings.shorts, settings.without_shorts, settings.very_short)
    text = _SMALL_NUMBER.sub(lambda m: _DIGITS[m[0].lower()], text)
    text = _CLOCK.sub(lambda m: f"{m[1]}{m[2].lower()}m", text)
    text = shorts.units(text, settings.without_shorts)
    own = set(settings.shorts.values())
    return _SHOUTED.sub(lambda m: m[0] if m[0] in own else m[0].lower(), text)
