"""The writing styles, applied last. Texting was shortened before."""

import re
from enum import StrEnum


class Style(StrEnum):
    TEXTING = "texting"  # very casual, with short forms
    FORMAL = "formal"
    CASUAL = "casual"
    VERY_CASUAL = "very_casual"
    EXCITED = "excited"


class Category(StrEnum):
    PERSONAL = "personal"
    WORK = "work"
    EMAIL = "email"
    OTHER = "other"


_SMALL = {Style.VERY_CASUAL, Style.TEXTING}
_CHAT = {Category.PERSONAL, Category.WORK}
_LIST_LINE = re.compile(r"^(?:- |\d+\. )")
_SENTENCE = re.compile(r"[^.!?\n]+(?:[.!?]+(?=\s|$)|[.!?](?=\S)[^.!?\n]*)*[.!?]*")
_GLAD = re.compile(
    r"\b(?:thanks|thank you|great|awesome|amazing|love|congrats|congratulations|can't wait|excited"
    r"|perfect|wonderful|fantastic|happy|yes|yay|welcome|nice|cool|fun|brilliant)\b",
    re.I,
)
_HEAVY = re.compile(
    r"\b(?:sorry|unfortunately|sad|died|death|funeral|sick|hospital|condolences|bad news|regret"
    r"|apologi[sz]e|failed|worried|not|never)\b|n't\b(?<!can't)",
    re.I,
)


def _end_sentence(text: str) -> str:
    lines = text.rstrip().split("\n")
    last = lines[-1]
    if last and not _LIST_LINE.match(last) and re.search(r"[\w)\"'%⟧]$", last):
        lines[-1] = last + "."
    return "\n".join(lines)


def _drop_final_period(text: str) -> str:
    return re.sub(r"(?<!\.)(?<!\b[a-zA-Z]\.[a-zA-Z])(?<!\betc)\.$", "", text.rstrip())


def _fewer_commas(text: str) -> str:
    """Removes a lone comma from a sentence. Series and numbers keep theirs."""

    def lighten(m: re.Match[str]) -> str:
        sentence = m[0]
        commas = re.findall(r",(?=\s)", sentence)
        return re.sub(r",(?=\s)", "", sentence) if len(commas) == 1 else sentence

    return _SENTENCE.sub(lighten, text)


def _lower(text: str, keep: set[str]) -> str:
    def soften(m: re.Match[str]) -> str:
        word = m[0]
        if word in keep or re.search(r"[A-Z]", word[1:]) or "_" in word:
            return word
        return word.lower()

    return re.sub(r"(?<![\w@/⟦])[A-Za-z][\w']*", soften, text)


def _more_exclamation(text: str) -> str:
    sentences = list(_SENTENCE.finditer(text))

    def lift(m: re.Match[str]) -> str:
        sentence = m[0]
        if not re.search(r"(?<!\.)\.$", sentence) or _HEAVY.search(sentence):
            return sentence
        is_last = m.start() == sentences[-1].start()
        return sentence[:-1] + "!" if is_last or _GLAD.search(sentence) else sentence

    return _SENTENCE.sub(lift, text)


def apply(text: str, style: Style, category: Category, keep: set[str]) -> str:
    if not text.strip():
        return ""
    if style is Style.FORMAL:
        return _end_sentence(text)
    if style is Style.EXCITED:
        return _more_exclamation(_end_sentence(text))
    text = _fewer_commas(text)
    if category in _CHAT or style in _SMALL:
        text = _drop_final_period(text)
    return _lower(text, keep) if style in _SMALL else text
