"""Formal text: full words, and in an email a greeting and a sign-off on lines of their own."""

import re

_FULL = [
    (re.compile(rf"(?<![\w'@/.]){said}(?![\w'@/]|\.\w)", re.IGNORECASE), full)
    for said, full in (
        (r"gonna", "going to"),
        (r"wanna", "want to"),
        (r"I gotta", "I have to"),
        (r"gotta", "got to"),
        (r"kinda", "kind of"),
        (r"lemme", "let me"),
        (r"gimme", "give me"),
        (r"tryna", "trying to"),
        (r"dunno", "don't know"),
        (r"(?:cuz|cus|'cause)", "because"),
    )
]
_NAME = r"[A-Z][\w'-]*"
_NOT_NAMES = (
    r"(?!(?:I|I'm|I've|I'd|I'll|The|This|That|My|We|It|Just|There|Thanks|Thank|Hope|Attached|Is"
    r"|Are|Can|Could|Would|Do|Did|What|When|Where|How|Your|You|Please|If|As)\b)"
)
_GREETING = re.compile(
    r"^((?i:hi|hello|hey|dear|good morning|good afternoon|good evening))"
    rf"((?:,? {_NOT_NAMES}{_NAME}){{0,3}})(?:[.,!]\s+|\s+(?=[A-Z]))(?=\S)"
)
_THANKS = (
    r"(?i:thanks again|thanks so much|many thanks|thanks|thank you so much|thank you|cheers"
    r"|best regards|kind regards|regards|best|take care|sincerely|have a good one"
    r"|have a great weekend|have a great day)"
)
_SIGN_OFF = re.compile(
    rf"(?<=[.!?])\s+({_THANKS})(?:[,.!]? ({_NOT_NAMES}{_NAME}(?: {_NAME})?)|[,.!]?)[.,!]?\s*$"
)


def written_out(text: str) -> str:
    for said, full in _FULL:
        text = said.sub(lambda m, f=full: _upper(f) if m[0][0].isupper() else f, text)  # type: ignore[misc]
    return text


def laid_out(text: str) -> str:
    """The greeting and the sign-off on lines of their own. No words are added."""
    greeting = _GREETING.match(text)
    if greeting:
        names = (greeting[2] or "").replace(",", "")
        text = f"{_upper(greeting[1])}{names},\n\n{_upper(text[greeting.end() :])}"

    def sign(m: re.Match[str]) -> str:
        # "That's great. Thanks." on its own is a reply, not a letter.
        if not greeting and not m[2]:
            return m[0]
        return f"\n\n{_upper(m[1])}," + (f"\n{m[2]}" if m[2] else "")

    return _SIGN_OFF.sub(sign, text)


def _upper(text: str) -> str:
    return text[:1].upper() + text[1:]
