"""Drops a phrase that was broken off and begun again: "it's not, it doesn't work".

The speech model writes a comma after a short pause and a full stop after a long one, just as it
does between whole sentences, so only the words can tell. What goes is a beginning that stops
right after its verb, when the same person or thing follows with another verb and goes on from
there. When the first try could be an answer or a sentence of its own, all the words stay."""

import re
from collections.abc import Callable

_WHO = r"(?:I|you|he|she|it|we|they|this|that|there)"
_NAMED = rf"(?P<who>{_WHO}|(?:the|my|your|our|their|this|that) \w+)"
_PEOPLE = {"i", "you", "he", "she", "we", "they"}
_FAMILIES = (
    {"am", "is", "are", "was", "were"},
    {"do", "does", "did"},
    {"have", "has", "had"},
    {"can", "could", "will", "would", "should", "might", "must", "may"},
)
_VERB = rf"(?:{'|'.join(sorted(set().union(*_FAMILIES), key=len, reverse=True))})"
_NOT = (
    r"(?:(?:'s|'re|'m| am| is| are| was| were) not"
    r"| (?:(?:is|are|was|were|do|does|did|have|has|had|could|would|should|ca|wo)n't|cannot))"
)
_TO = (
    r"(?:'m|'re|'s| am| is| are| was| were)"
    r" (?:going to|gonna|trying to|about to|supposed to)"
)
_SHORT = (
    r"(?:I'm|(?:you|we|they)'re|(?:he|she|it|that|there|what|who)'s|(?:I|you|we|they)'ve"
    r"|(?:I|you|he|she|it|we|they)'(?:ll|d))"
)
_THEN, _WHEN = r"(?:and then|and|but|so)", r"(?:if|when|once|until|unless|because|since|while)"
_SOMEONE = r"(?:I|you|he|she|it|we|they)"
# "It's, I'm afraid, too late" is one sentence.
_AFRESH = (
    r"(?!I'm (?:afraid|sure|sorry|guessing|told)\b)"
    rf"(?:{_SHORT}|{_WHO} {_VERB}(?:n't)?|let's|let me)"
)

# Where a sentence begins, or goes on after "I think". Behind other words, such as "if it was, it
# was my fault" and "he said it's not, it doesn't last", the first part belongs to what is said.
_FROM = r"(?:^|(?<=[.!?\n] )|(?<=\n)|(?<=\bI think )|(?<=\bI guess )|(?<=\bfeel like ))"
_LEAD = (
    r"(?P<lead>(?:(?:and then|and|but|so|because|like|oh|well|then|also|plus|now|right now|maybe"
    r"|basically|honestly|I think|I guess|I feel like|I mean|bro|dude|man|yo),? ){0,3})"
)
_A = r"(?:a|an|the|my|your|our|their)"
_BREAK = r"(?P<mark>,|\?|\.{1,3})"
_MAYBE_BREAK = r"(?P<mark>,|\?|\.{1,3}|)"
_OOPS = r"(?:(?:I mean|no,? wait|wait,? no|wait|sorry|or rather),? )?"
# The speech model can end a question with a full stop: "Do you ski."
_ANSWERS = re.compile(
    r"(?:\?|\b(?:yes|yeah|yep|yup|no|nah|nope|sure|of course|ok|okay)[,.!]?"
    rf"|(?:^|[.!?\n] ?){_VERB}(?:n't)? \w[^.!?\n]*\.) $",
    re.IGNORECASE,
)


_GOES_ON = r"(?= [\w'])(?! (?:and|or|but)\b)"


def _rule(
    first: str, again: str, lead: str = _LEAD, pause: str = _BREAK, then: str = _GOES_ON
) -> re.Pattern[str]:
    return re.compile(
        rf"{_FROM}{lead}{first}{pause} {_OOPS}(?P<again>(?:(?P=lead))?{again}){then}",
        re.IGNORECASE,
    )


def _family(verb: str) -> int:
    verb = verb.lower().strip()
    if verb.endswith(" not"):
        return 0
    verb = {"ca": "can", "wo": "will", "cannot": "can"}.get(verb.removesuffix("n't")) or (
        verb.removesuffix("n't")
    )
    return next(n for n, verbs in enumerate(_FAMILIES) if verb in verbs)


def _related(match: re.Match[str]) -> bool:
    return _family(match["one"]) == _family(match["two"])


_LATER = re.compile(
    r"(?:was|were) (?:am|is|are)|had (?:have|has)|could can|would will|should could", re.IGNORECASE
)


def is_answer(before: str) -> bool:
    """ "Is it any good? It's not. It doesn't last." and "yeah I was, I am still tired"."""
    return bool(_ANSWERS.search(before))


def _is_answer(match: re.Match[str]) -> bool:
    return is_answer(match.string[max(0, match.start() - 300) : match.start()])


def _denied(match: re.Match[str]) -> bool:
    # Run together, "it's not it doesn't" is one slip. "He can't he has no car" may be two thoughts.
    # So may "he isn't he doesn't live here", but things don't answer.
    if not match["mark"] and not _related(match):
        if _family(match["one"]) != 0 or match["who"].lower() in _PEOPLE:
            return False
    # "I'm not. I don't like it." is how people answer, and things don't.
    answer = (
        match["mark"] not in ("", ",") and match["who"].lower() in _PEOPLE and not _related(match)
    )
    return not answer and not _is_answer(match)


def _said(match: re.Match[str]) -> bool:
    # After a long pause it was an answer: "I am. I was just tired." And "I can, I will win" is
    # meant that way, unlike "I can, I could" and "we should, we could".
    if match["mark"] not in ("", ",") or _is_answer(match):
        return False
    if "one" not in match.re.groupindex:
        return True
    verbs = {match["one"].lower(), match["two"].lower()}
    # Without a pause "I do I did it yesterday" and "you should you would love it" may be answers.
    if not match["mark"] and not _LATER.fullmatch(f"{match['one']} {match['two']}"):
        return False
    return (
        len(verbs) == 2
        and _related(match)
        and (not verbs <= _FAMILIES[-1] or bool(verbs & {"could", "would"}))
    )


def _asked(match: re.Match[str]) -> bool:
    return match["one"].lower() != match["two"].lower() and (
        match["mark"] == "," or _related(match)
    )


def _always(match: re.Match[str]) -> bool:
    return True


_RULES: list[tuple[re.Pattern[str], Callable[[re.Match[str]], bool]]] = [
    # "It's not, it doesn't", "I can't, I couldn't", "the file isn't, the file wasn't".
    (
        _rule(
            rf"{_NAMED}(?P<one>{_NOT})", rf"(?P=who)(?P<two>{_NOT})(?! be\b)", pause=_MAYBE_BREAK
        ),
        _denied,
    ),
    (
        _rule(
            rf"(?P<who>that|this)(?P<one>{_NOT})",
            rf"it(?P<two>{_NOT})(?! be\b)",
            pause=_MAYBE_BREAK,
        ),
        _denied,
    ),
    # "I was, I am", "we should, we could".
    (
        _rule(
            rf"{_NAMED} (?P<one>{_VERB})", rf"(?P=who) (?P<two>{_VERB})(?! not)", pause=_MAYBE_BREAK
        ),
        _said,
    ),
    # "I'm going to, I'm trying to". Not "I have to, I want to": both may be meant.
    (_rule(rf"(?P<who>{_WHO}){_TO}", rf"(?P=who){_TO}", pause=_MAYBE_BREAK), _said),
    # "Can you, could you", "is it, was it".
    (
        _rule(
            rf"(?P<one>{_VERB}) (?P<who>{_WHO})", rf"(?P<two>{_VERB}) (?P=who)", pause=_MAYBE_BREAK
        ),
        _asked,
    ),
    # "It's, it was", "let me, let's", "there's a, there are": nothing ends like that.
    (_rule(rf"(?:{_SHORT}|let me)", _AFRESH, then="(?=,? )"), _always),
    (_rule(rf"(?:{_SHORT}|{_WHO} {_VERB}) {_A}", _AFRESH), _always),
    (_rule(rf"there(?:'s| {_VERB}) {_A}", rf"there(?:'s| {_VERB})", pause=""), _always),
    # "If you, when you get home", "and then we, and then they left".
    (_rule(rf"{_WHEN} {_SOMEONE}", rf"{_WHEN} {_SOMEONE}", lead="(?P<lead>)"), _always),
    (_rule(rf"{_THEN} {_SOMEONE}", rf"{_THEN} {_SOMEONE}", lead="(?P<lead>)"), _always),
]


def _as_begun(text: str, small: bool) -> str:
    if not small:
        return text[0].upper() + text[1:]
    return text if re.match(r"I\b", text) else text[0].lower() + text[1:]


def _second_try(match: re.Match[str]) -> str:
    lead, again = match["lead"], match["again"]
    if not again.lower().startswith(lead.lower()):
        again = lead + _as_begun(again, small=True)
    return _as_begun(again, small=match[0][0].islower())


def drop_restarts(text: str) -> str:
    before = ""
    while text != before:
        before = text
        for rule, broken_off in _RULES:
            at = 0
            while match := rule.search(text, at):
                at = match.start()
                if broken_off(match):
                    text = text[:at] + _second_try(match) + text[match.end() :]
                else:
                    at += 1
    return text
