"""Removes fillers, stutters and doubled words, and applies clear spoken corrections."""

from __future__ import annotations

import re

from bawk.rules.restarts import drop_restarts
from bawk.rules.safely import safely
from bawk.rules.unfinished import NAMED_A, drop_unfinished

# "ER", "UM" and "HMM" in capitals are names, "err" is a verb, and "uh oh" and "uh huh" are answers.
_FILLERS = re.compile(
    r"(?<![\w'-])(?:u+h+m*|u+m+|e+rm*|h+m+|ah+m)(?![\w'-])(?!,?\s+(?:oh|huh)\b)", re.IGNORECASE
)
# "mm" is also millimetres, and "mm hmm" means yes, so it is a filler only when it opens a sentence.
_OPENING_MM = re.compile(r"(^|[.!?]\s+)mm+(?![\w'-])(?!,?\s+h?m+\b)", re.IGNORECASE)
_YES = re.compile(r"\bmm+,?\s+$", re.IGNORECASE)
# "you know" and "like" are fillers only when the pauses around them were heard.
_PAUSED_FILLERS = re.compile(r",\s*(?:you know|like),\s*", re.IGNORECASE)
# "W-w-what", or "wh- what" with a pause. A single "re-read" or "D-day" is a word of its own.
_STUTTER = re.compile(
    r"\b([A-Za-z]{1,3})-(?:(?:\s*,?\s*\1-)+\s*,?\s*|\s*,?\s+)(?=\1[A-Za-z])|\b(I)-\s+(?=I\b)",
    re.IGNORECASE,
)
_SHORT_STUTTER = re.compile(
    r"\b([A-Za-z]{1,2})-(?=\1)(?=(?:the|they|this|that|then|there|we|what|when|where|with|was|but|it|is|and"
    r"|you|he|she|my|for|to)\b)(?!\1\b)",
    re.IGNORECASE,
)

# Doubling these is never meant, unlike "very very" or "no no".
# None of these can end a clause, so a comma between the two changes nothing.
_NEVER_DOUBLED = (
    "i|i'm|i'll|i've|we|we're|he|she|they|the|a|an|and|but|or|if|my|your|our|their".split("|")
)
# These can end one clause and start the next: "if it works for you you can keep it".
_RARELY_DOUBLED = (
    "you|it|it's|of|to|in|on|at|for|with|from|is|are|was|were|be|this|what|when|where"
    "|can|could|should|would".split("|")
)


def _doubled(words: list[str], gap: str) -> re.Pattern[str]:
    longest_first = "|".join(sorted(words, key=len, reverse=True))
    return re.compile(rf"\b({longest_first})(?:{gap}\1\b)+(?!['-])", re.IGNORECASE)


_DOUBLED = _doubled(_NEVER_DOUBLED, r",?\s+")
_DOUBLED_UNSURE = _doubled(_RARELY_DOUBLED, r"\s+")
_DOUBLED_PHRASE = re.compile(r"\b(\w[\w']*(?:\s+\w[\w']*){1,3}),?\s+\1\b(?!['-])", re.IGNORECASE)
# After one of these a clause may end on a word that the next clause starts with.
_OPENS_CLAUSE = re.compile(
    r"\b(?:if|when|whenever|once|unless|as|because|since|while|before|after|until|though|although|what"
    r"|whatever|how|however|who|whoever|where|wherever|which|the more|the less)\b[^.!?\n]*$",
    re.IGNORECASE,
)
# "Log on on Monday", "bring it in in the morning", "get it looked at at the garage", "thank you you too".
_TAKES_WORD = re.compile(
    r"\b(?:it|them|that|this|you|me|him|her|us|is|are|be|lights?|log|logged|sign|signed|come|came|pop|popped"
    r"|turn|turned|go|going|check|checked|stay|move|moved|carry|hold|put|pull|pulling|drive|start|started"
    r"|look|looked|looking|thank)\s+$",
    re.IGNORECASE,
)
_PARTICLES = {"on", "in", "at", "you"}

_SCRATCH = re.compile(
    r"(?P<before>[\s,.;:!?-]*)\b(?P<cue>scratch|strike) that\b(?: last (?:part|bit|sentence))?"
    r"(?P<after>[,.!]+\s*|\s*$|\s+(?=(?:I|I'm|I'll|we|we'll|let's|actually|make it|say)\b))",
    re.IGNORECASE,
)
# "Don't scratch that." is about scratching, not an instruction.
_PART_OF_SENTENCE = re.compile(
    r"\b(?:to|not|\w+n't|will|\w+'ll|can|could|should|would|may|might|must|I|you|we|they|he|she|it|who|and"
    r"|please|never|always|just|cats?|dogs?)[\s,]*$",
    re.IGNORECASE,
)
_SENTENCE_START = re.compile(r"[.!?]\s+|\n+")

# "Actually" and "no wait" are clear. "Sorry", "no" and "wait" need the pauses that set them apart,
# since "press 1, wait 2 seconds" is no correction.
_CORRECTION = (
    r"(?:,?\s*(?:no,?\s+)?(?:actually|wait,?\s+no|no,?\s+wait|I mean|or rather|make (?:that|it))"
    r"|,\s*(?:sorry|no)|,\s*wait(?=,)),?\s+(?:make (?:that|it)\s+)?"
)
# "I have two, actually one is broken" and "Monday, actually Tuesday is better" start a new thought.
_NEW_THOUGHT = re.compile(
    r"\s+(?:of|is|are|was|were|has|have|had|will|would|can|could|might|works?|sounds|looks|seems)\b|'",
    re.I,
)
# "The first one, actually one of the best": here "one" is not a number.
_COUNTS = re.compile(
    r"\b(?:at|by|until|till|around|about|before|after|for|is|are|was|have|has|had|got|get|need|want|number"
    r"|press|page|step|only|to|from|buy|bring|order|take)\s+$",
    re.IGNORECASE,
)
_SMALL = [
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
    "twenty",
    "thirty",
    "forty",
    "fifty",
    "sixty",
    "seventy",
    "eighty",
    "ninety",
]
_NUMBER = r"(?:\d[\d:,.]*\d|\d|" + "|".join(_SMALL) + r")(?:[ -](?:" + "|".join(_SMALL) + r"))?"
_HALF_DAY = r"(?:\s*[ap]\.?\s?m\b\.?)?"
_DAY = r"(?:mon|tues|wednes|thurs|fri|satur|sun)day|today|tomorrow|tonight"
_MONTH = r"january|february|march|april|may|june|july|august|september|october|november|december"
_SAME_KIND = [
    re.compile(
        rf"\b(?P<old>(?:{kind}){extra}){_CORRECTION}(?P<link>(?:at|on|in|by|for)\s+)?(?P<new>(?:{kind}){extra})(?![\w])",
        re.IGNORECASE,
    )
    for kind, extra in ((_NUMBER, _HALF_DAY), (_DAY, ""), (_MONTH, ""))
]


# "A episode" and "a hour", but not "a user", "a one-off", "a European" or "plan a allows".
_A_BEFORE_VOWEL = re.compile(
    r"(?<![\w'.-])(?:a|(?<![^.!?\n] )A)"
    # The letter: "press a again", "a over b".
    r"(?! (?:again|also|although|across|about|above|after|against|along|around|into|instead|over|onto"
    r"|every(?:one|body|thing|where| \w+)?|each|either|always|only|already|until|under|unless|upon|up|equals|equal (?:to|\w))\b)"
    r"(?= (?:hour|honest|heir|(?!another)[ai][a-z]{3}|e(?!u|we)[a-z]{3}|o(?!ne|nce|ui)[a-z]{3}"
    r"|un(?!i|anim|ary)|up|ugly|ultra|umbrella|urgent|urban|utter)[a-z]*(?<!s)(?![\w']|\.\w))"
)


def _tidy(text: str) -> str:
    text = re.sub(r"[ \t]{2,}", " ", text)
    text = re.sub(r"[ \t]+([,.;:!?]+)(?=\s|$)", r"\1", text)
    text = re.sub(r",(?:\s*,)+", ",", text)
    text = re.sub(r",\s*([.!?;:])(?=\s|$)", r"\1", text)
    text = re.sub(r"([.!?])(?:,|\s+[,.])(?=\s|$)", r"\1", text)
    text = re.sub(r"(^|[.!?]\s|\n)[ \t]*[,.;:]+(?:[ \t]+|$)", r"\1", text)
    text = re.sub(r"^\.{2,}", "", text)
    return text.strip(" \t")


_ABBREVIATION = re.compile(
    r"\b(?:[a-z]\.[a-z]|etc|vs|approx|dr|mr|mrs|ms|st)\.\s+$|\.\.\.?\s+$", re.IGNORECASE
)


def capitalize_sentences(text: str) -> str:
    def lift(m: re.Match[str]) -> str:
        if _ABBREVIATION.search(m.string[: m.end(1)]):
            return m[0]
        return m[1] + m[2].upper()

    return re.sub(
        r"(^|[.!?]\s+|\n\s*(?:[-•]\s|\d+\.\s)?)([a-z])(?![a-z]*[A-Z_])",
        lift,
        text,
    )


def _keep_capital(original: str, replacement: str) -> str:
    if original[:1].isupper():
        return replacement[:1].upper() + replacement[1:]
    return replacement


def _drop_filler(match: re.Match[str]) -> str:
    is_name = len(match[0]) > 1 and match[0].isupper()
    return match[0] if is_name or _YES.search(match.string[: match.start()]) else ""


def remove_fillers(text: str) -> str:
    text = _PAUSED_FILLERS.sub(" ", text)
    text = _FILLERS.sub(_drop_filler, text)
    text = _OPENING_MM.sub(r"\1", text)
    text = _STUTTER.sub("", text)
    text = _SHORT_STUTTER.sub("", text)
    return _tidy(text)


def _undouble(match: re.Match[str]) -> str:
    return match[0] if match[0] == "A A" else match[1]


def _undouble_unsure(match: re.Match[str]) -> str:
    before = match.string[: match.start()]
    if _OPENS_CLAUSE.search(before) or (
        match[1].lower() in _PARTICLES and _TAKES_WORD.search(before)
    ):
        return match[0]
    return match[1]


_MEANT_TWICE = re.compile(
    r"(?:(?:and|or|by|after|to|for) \w+|\w+ (?:and|or)|to have|had to|have to)$", re.IGNORECASE
)


def _undouble_phrase(match: re.Match[str]) -> str:
    # Repeated numbers are often real ("five five five one"), and so is "if you do it, do it right".
    before = match.string[: match.start()]
    # So are "half and half and half", "going to have to have fun" and "New York, New York".
    is_real = _MEANT_TWICE.match(match[1]) or (match[1].istitle() and "," in match[0])
    if is_real or _has_number(match[1]) or _one_word(match[1]) or _OPENS_CLAUSE.search(before):
        return match[0]
    return match[1]


def remove_repeats(text: str) -> str:
    text = _DOUBLED.sub(_undouble, text)
    text = _DOUBLED_UNSURE.sub(_undouble_unsure, text)
    return _DOUBLED_PHRASE.sub(_undouble_phrase, text)


def _has_number(phrase: str) -> bool:
    return any(w.lower() in _SMALL or w.isdigit() for w in phrase.split())


def _one_word(phrase: str) -> bool:
    return len({w.lower() for w in phrase.split()}) == 1


def _is_scratch(match: re.Match[str]) -> bool:
    """True for the instruction, false for "the cat will scratch that" or with nothing to remove."""
    before = match.string[: match.start()]
    paused = bool(re.search(r"[,.;:!?\n-]", match["before"]))
    if not before.strip() or (not paused and _PART_OF_SENTENCE.search(before)):
        return False
    said_alone = paused or match["cue"].lower() == "scratch"
    return said_alone and not re.search(r"\bplease$", before, re.IGNORECASE)


def apply_scratch_that(text: str) -> str:
    """Drops the sentence before "scratch that"."""
    at = 0
    while match := _SCRATCH.search(text, at):
        if not _is_scratch(match):
            at = match.end("cue")
            continue
        before, after = text[: match.start()], text[match.end() :]
        starts = [m.end() for m in _SENTENCE_START.finditer(before)]
        before = before[: starts[-1]] if starts else ""
        text, at = before + after, len(before)
    return text


def _corrected(match: re.Match[str]) -> str:
    """Keeps "on" in "tomorrow, actually on Monday" unless the first version had its own link word."""
    before, after = match.string[: match.start()], match.string[match.end() :]
    if _NEW_THOUGHT.match(after):
        return match[0]
    if match["old"].lower() == "one" and not _COUNTS.search(before):
        return match[0]
    if match["new"].lower() in ("may", "march", "august") and not match["new"][0].isupper():
        return match[0]
    linked = re.search(r"\b(?:at|on|in|by|for)\s+$", before, re.IGNORECASE)
    link = "" if linked else (match["link"] or "")
    return _keep_capital(match[0], link + match["new"])


def apply_same_kind_corrections(text: str) -> str:
    """ "At 2, actually 3" becomes "at 3". Only a number, day or month can replace its own kind."""
    for pattern in _SAME_KIND:
        while (changed := pattern.sub(_corrected, text)) != text:
            text = changed
    return text


def fix_articles(text: str) -> str:
    return _A_BEFORE_VOWEL.sub(
        lambda m: m[0] if NAMED_A.search(m.string[: m.start()]) else m[0] + "n", text
    )


def clean(text: str) -> str:
    for rule in (
        remove_fillers,
        apply_scratch_that,
        drop_restarts,
        drop_unfinished,
        remove_repeats,
        fix_articles,
        apply_same_kind_corrections,
        _tidy,
        capitalize_sentences,
    ):
        text = safely(rule, text)
    return text
