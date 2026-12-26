"""The speech model writes American English."""

import re

AMERICAN, CANADIAN, BRITISH = "american", "canadian", "british"


def _words(*pairs: tuple[str, str]) -> list[tuple[re.Pattern[str], str]]:
    return [
        (re.compile(rf"(?<![\w'@/.⟦]){said}(?![\w'@/]|\.\w)", re.IGNORECASE), meant)
        for said, meant in pairs
    ]


_SHARED = _words(
    (
        r"(colo|favo|flavo|neighbo|behavio|hono|labo|humo|rumo|harbo)r"
        r"(s|ed|ing|ite|ites|hood|hoods|al|ful|able)?",
        r"\1ur\2",
    ),
    (r"(cent|theat|lit|fib)er(s)?", r"\1re\2"),
    (r"centered", "centred"),
    (r"(travel|cancel|label|model|signal|fuel)(ed|ing|er|ers)", r"\1l\2"),
    (r"gray(s|er)?", r"grey\1"),
    (r"(defen|offen)se(s)?", r"\1ce\2"),
    (r"catalog(s)?", r"catalogue\1"),
)
# Only verbs that every British style guide accepts with an s.
_BRITISH = _words(
    (
        r"(organ|real|recogn|apolog|final|priorit|summar|personal|custom|optim|critic|emphas|minim"
        r"|maxim)iz(e|es|ed|ing|er|ers|ation|ations)",
        r"\1is\2",
    ),
    (r"(analy|paraly)z(e|es|ed|ing)", r"\1s\2"),
    (r"tire(s)?(?= (?:pressure|tread|change|shop))", r"tyre\1"),
)


def spell(text: str, spelling: str) -> str:
    rules = {CANADIAN: _SHARED, BRITISH: _SHARED + _BRITISH}.get(spelling, [])
    for said, meant in rules:
        text = said.sub(lambda m, to=meant: _like(m[0], m.expand(to)), text)  # type: ignore[misc]
    return text


def _like(old: str, new: str) -> str:
    return new[0].upper() + new[1:] if old[0].isupper() else new
