"""Drops a beginning that was given up in the middle: "people don't really they're not that good".

Unlike restarts.py this needs no pause between the two tries, because no sentence goes on that way.
Both tries have to deny something, or both have to end in the same words, so that dropping the first
one loses nothing. Anything less certain stays as it was said."""

import re

from bawk.rules.restarts import is_answer

_ARE = "are", "were", "do", "have"
_IS = "is", "was", "does", "has"
_ANY = "did", "had", "could", "would", "should"
_KINDS = (
    {"is", "are", "was", "were"},
    {"do", "does", "did"},
    {"have", "has", "had"},
    {"ca", "can", "could"},
    {"wo", "will", "would"},
)
_CAN = 3

_DENIES = rf"(?:(?:{'|'.join(_ARE + _IS + _ANY)})(?:n't| not)|(?:ca|wo)n't|cannot|will not)"
_NOT_YET = r"(?:really|even|just|actually|quite|exactly|necessarily|always|ever|fully)"
_OFTEN = r"(?:usually|still|just|also|often|generally|normally|typically|probably|honestly|actually|really)"
_WHO = r"(?:I|you|he|she|it|we|they)"
_SHORT = r"(?:I'm|(?:you|we|they)'re|(?:he|she|it|that|this)'s)"

_DENIED_TWICE = re.compile(
    rf"\b(?:(?P<short>{_SHORT}) (?P<still>not)|(?P<who>[\w']+)(?P<often> {_OFTEN})? (?P<one>{_DENIES}))"
    rf"(?P<yet> {_NOT_YET})?(?P<mark>,|\.{{3}}|) "
    rf"(?P<again>(?P<same>{_WHO})(?:(?P<be>'m|'re|'s) not| (?P<two>{_DENIES})))"
    r"(?= [\w'])(?! (?:and|or|but|be)\b)",
    re.IGNORECASE,
)
# "If they don't really, they're not ..." and "the ones that don't": the first part has a job.
_HAS_A_JOB = re.compile(
    r"\b(?:if|when|whenever|once|until|unless|whether|as|though|although|who|which|that|what|whatever"
    r"|why|how|where|said|says)\b[^,.!?\n]*$",
    re.IGNORECASE,
)
# "My brother cooks but I don't really, I'm not good at it" is a contrast, not a slip.
_CONTRAST = re.compile(r"\w[^.!?\n]*\bbut\b[^,.!?\n]*$", re.IGNORECASE)
# The same pronoun twice is a slip only where a sentence can begin: not in "have you tried it I
# haven't really I'm not a fan".
_BEGINS = re.compile(
    r"(?:^|[.!?\n] ?|\b(?:and|but|so|because|like|think|guess|honestly|basically|well|oh),? )$",
    re.IGNORECASE,
)
_ALONE = re.compile(
    r"(?:^|[.!?\n]) ?(?:(?:well|oh|honestly|actually|basically|like|and|but),? ){0,2}$",
    re.IGNORECASE,
)
_NO_NOUN = set(
    "i you he she it we they me him her us them this that there here who which what whose why how"
    " when where if and or but so because then than as like just also not to of in on at for with"
    " from by about now maybe well oh yes no else".split()
)
_PLURAL = set(
    "people men women children kids folks police most some many others both those these".split()
)
_PERSON = re.compile(
    r"(?:mom|mum|dad|mother|father|brother|sister|son|daughter|cousin|uncle|aunt|friend|wife|husband"
    r"|girlfriend|boyfriend|partner|boss|teacher|doctor|guy|girl|boy|man|woman|person|kid|dude|driver"
    r"|(?:some|any|every|no)(?:body|one))$",
    re.IGNORECASE,
)

_DENIAL = re.compile(r"\b(?:not|never|no|cannot|\w+n't)\b", re.IGNORECASE)

# What a letter can name: "section A". Then it isn't the word "a".
NAMED_A = re.compile(
    r"\b(?:an?|the|vitamin|plan|option|grade|part|section|group|team|class|letter|version|point|side"
    r"|variable|track|flight|box|gate|block|building|room|unit|seat|row|model|key|button|column|wing"
    r"|press|type|exit|level|answer|choice|item|step|appendix|apartment|floor|hepatitis|influenza|lane"
    r"|lot|bin|company|table|figure|exhibit|hall|zone|platform|stage|phase|route|line|port|channel)\s$",
    re.IGNORECASE,
)
_FROM_B_TO = re.compile(r"\bfrom [a-z] to\s$", re.IGNORECASE)
_LAST_A = re.compile(r"\b(a),? $", re.IGNORECASE)

# "Her" and "his" can also stand alone: "I met her I think her name is Sue".
_LEFT = r"(?:a|an|the|my|your|our|their)"
_A = r"(?:a|an|the|my|your|his|her|our|their)"
# "I left it at the I guess at the office" only thinks aloud.
_ASIDE = (
    r"(?!(?: \w+ly| just| kind of| still| also| always| never| even| do){0,2}"
    r"(?: (?:think|guess|mean|forget|forgot|believe|suppose|hope|swear|know|bet|assume|reckon)"
    r"| (?:don't|do not|can't|cannot|didn't|couldn't) (?:\w+ly |even )?(?:know|remember|recall|think|tell)"
    r"|(?:'d| would| wanna| want to) say| have no idea)\b)"
    r"(?!(?:'m| am) (?:\w+ly |just |still )?(?:guess|think|assum|hop|bett)ing\b)"
    # "I was looking at the I was amazed at the size" says something new.
    r"(?!(?:'m|'re|'s| am| are| is| was| were) (?!\w+ing\b|(?:in|on|at|from|to|with|for|by) ))"
)
_TO = r"(?:to|in|on|at|for|from|with|of|into|by|about)"
# "In the, in my room".
_SAME_LINK = re.compile(rf"\b(?P<link>{_TO}) {_LEFT},? (?P<again>(?P=link) {_A} \w)", re.IGNORECASE)
# "I went to the I drove to the store". Not "I love the I have a dream speech".
_SAME_END = re.compile(
    rf"(?P<from>^|[.!?\n] |\n|\b(?:and|but|so|because|then) )(?P<who>{_WHO})(?:'\w+)?(?: [\w']+){{1,4}}?"
    rf" (?P<end>(?:{_TO} )?{_LEFT}),? (?P<again>(?P=who){_ASIDE}(?! (?:in|of|on|at|for|to|and|or|as)\b)(?:'\w+| [\w']+)(?: [\w']+){{0,3}}? (?P=end) \w)",
    re.IGNORECASE,
)


def _bare(verb: str) -> str:
    return verb.lower().removesuffix(" not").removesuffix("n't").replace("cannot", "can")


def _kind(verb: str) -> int:
    verb = _bare(verb)
    return next((n for n, verbs in enumerate(_KINDS) if verb in verbs), len(_KINDS))


def _number(verb: str) -> str:
    verb = _bare(verb)
    return "many" if verb in _ARE else "one" if verb in _IS else ""


def _looks_plural(noun: str) -> bool:
    return noun in _PLURAL or bool(re.search(r"[^sui]s$", noun))


def _fits(noun: str, one: str, same: str, two: str) -> bool:
    """Whether "they" can be the people, or "it" the thing, that the sentence began with."""
    if noun.lower() in _NO_NOUN or noun.lower().endswith("ly") or "'" in noun:
        return False
    many = same == "they"
    if same not in ("they", "he", "she", "it"):
        return False
    if same == "it" and (noun[0].isupper() or _PERSON.match(noun)):
        return False
    wanted = "many" if many else "one"
    if _number(one):
        return _number(one) == wanted
    return not _number(two) or _looks_plural(noun.lower()) == many


def _denied_twice(match: re.Match[str]) -> str:
    before, said = match.string[max(0, match.start() - 300) : match.start()], match[0]
    first = (match["short"] or match["who"]).split("'")[0]
    one, two = match["one"] or "is not", match["two"] or "is not"
    same, yet = match["same"].lower(), (match["yet"] or "").strip().lower()
    if not yet and (match["mark"] or _kind(one) != _kind(two)):
        return said
    if match["mark"] == "," and yet not in ("really", "even", "just"):
        return said
    if _HAS_A_JOB.search(before) or is_answer(before):
        return said
    if _CONTRAST.search(before):
        return said
    # "I can't really, I don't have the money" gives a reason, with or without the pause.
    if _kind(one) >= _CAN and _kind(two) != _kind(one):
        return said
    if first.lower() == same or (first.lower() in ("that", "this") and same == "it"):
        # "I don't really, I'm not that into it" is how people answer.
        if match["mark"] and same in ("i", "you", "he", "she", "we", "they"):
            if _ALONE.search(before):
                return said
        # "I can't even" is a whole sentence.
        if not _BEGINS.search(before) or (_kind(one) == _CAN and yet == "even"):
            return said
        return match["again"] if same == "i" else _begun_as(match["again"], first)
    if match["short"]:
        return said
    be = {"'re": "are not", "'s": "is not"}.get((match["be"] or "").lower(), "")
    if be == "is not" and re.match(r" (?:been|got)\b", match.string[match.end() :]):
        be = "has not"
    if not _fits(match["who"], one, same, match["two"] or be):
        return said
    return f"{match['who']}{match['often'] or ''} {be or two}"


def _begun_as(text: str, first: str) -> str:
    return (text[0].upper() if first[0].isupper() else text[0].lower()) + text[1:]


def _ends_in_letter(text: str) -> bool:
    """Whether the "a" at the end is a letter: "We're in section A, we have a good view"."""
    last = _LAST_A.search(text)
    if not last or last[1] == "A":
        return bool(last)
    before = text[: last.start()]
    return bool(NAMED_A.search(before) or _FROM_B_TO.search(before))


def _same_link(match: re.Match[str]) -> str:
    if _ends_in_letter(match.string[: match.start("again")]):
        return match[0]
    return _begun_as(match["again"], match[0])


def _same_end(match: re.Match[str]) -> str:
    who, again = match["who"], match["again"]
    first = match[0][: match.start("again") - match.start()]
    if _ends_in_letter(first):
        return match[0]
    # "I clicked the I agree to the terms button" names something.
    if "," not in first and " " not in match["end"]:
        return match[0]
    if _DENIAL.search(first) and not _DENIAL.search(again):
        return match[0]
    if who[0].isupper():
        again = _begun_as(again, who)
    return match["from"] + again


def drop_unfinished(text: str) -> str:
    text = _DENIED_TWICE.sub(_denied_twice, text)
    text = _SAME_LINK.sub(_same_link, text)
    return _SAME_END.sub(_same_end, text)
