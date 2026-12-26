"""Common short forms for chats. One is only used where the words around it keep their meaning."""

from collections.abc import Collection, Mapping
from functools import lru_cache

import regex as re

_ENDS = r"(?= *(?:[.,?!]|$|\n))"
# Some phrases are only a greeting or a reply when they open one: "good morning", but not "a really
# good morning".
_OPENS = r"(?<=^|[.!?,\n]|[.!?,] |\b(?:yo|hey|hi|hello|bro|man|dude|and|but|so|ok|okay|oh|ah|yeah|yea|yes|nah|no|well|just|then|also|lol|haha|wait|please|now|cus|because) )"
# "Try to be honest" is not "tbh".
_MUST = r"(?<!\b(?:has|have|had|got|gotta|needs?|wants?|wanted|try|tries|tried|trying|going|ought|supposed|used|tryna|gonna|wanna|how|nice|hard|easy|better|best|important|promised?|promises|pays?|learn|learned|chose|choose|decided|expect|expected|hope|hoping|afraid|scared|able|about|enough|him|her|them|me|you|u|people|like|likes|asked|told|agreed) )"
# "He let me know" and "Alex let me know" tell what happened. "Let me know" asks for it.
_ASKS = r"(?<!\b(?:I|he|she|they|we|it|who|didn't|did not|never|nobody|someone|everyone|finally|mom|dad|that|this|which|has|had|have) )(?<!\b(?:he|she|they|it|who|mom|dad) (?:just|then|also|now|even|finally|never) )(?<!(?-i:\b(?!(?:Please|Just|And|So|But|Okay|Ok|Also|Then|Yeah|Yes|No|Oh|Well|Hey|Yo|Now|Or|Can|Could|If|When)\b)[A-Z][a-z]{1,15}) )"
# "Good luck", but not "that was just good luck" or "no good luck".
_GREETS = _OPENS + r"(?<!\b(?:no|just|so|also|then|and) )"


class _Form:
    """`said` is what the window shows. `pattern` is only needed where the words around it matter."""

    def __init__(
        self,
        said: str,
        write: str,
        pattern: str | None = None,
        extra: bool = False,
        start: str = r"(?<![\w'])",
    ) -> None:
        self.said, self.write, self.extra = said, write, extra
        self.matcher = re.compile(
            rf"{start}(?:{pattern or re.escape(said)})(?![\w'])", re.IGNORECASE
        )


# Longer phrases come before phrases inside them. The extra ones have a switch of their own.
_FORMS = [
    _Form("what do you mean", "wdym", None),
    _Form("what do you think", "wdyt", rf"what do you think{_ENDS}"),
    _Form("what the fuck", "wtf", None),
    _Form("what the hell", "wth", None),
    _Form(
        "what are you doing",
        "wyd",
        r"what(?:'re| are) you doing(?= *(?:[.,?!]|$|\n|rn\b|right now|later|tonight|tn\b))",
    ),
    _Form(
        "where are you", "wya", r"where(?:'re| are) you(?: at)?(?= *(?:[.,?!]|$|\n|rn\b|right now))"
    ),
    _Form("what about you", "wbu", rf"what about you(?={_ENDS}| guys\b)"),
    _Form("how about you", "hbu", rf"how about you(?={_ENDS}| guys\b)"),
    _Form("as far as I know", "afaik", None),
    _Form("if I remember correctly", "iirc", r"if I (?:remember|recall) correctly"),
    _Form("I don't even know", "idek", rf"I don'?t even know{_ENDS}"),
    _Form(
        "I don't know",
        "idk",
        r"I don'?t know(?! *(?:him|her|them|you|me|anyone|anybody|this|that|these|those|my|your|his|their|any|much|many|enough)\b)",
    ),
    _Form("I don't care", "idc", r"I don'?t care(?! for\b)"),
    _Form("I know right", "ikr", rf"{_OPENS}I know,? right{_ENDS}"),
    _Form(
        "not gonna lie",
        "ngl",
        r"(?<!\b(?:he's|she's|they're|we're|you're|is|are|was|were) )not (?:gonna|going to) lie(?! (?:to|about|down|on|in|there|here)\b)",
    ),
    _Form("to be honest", "tbh", rf"{_MUST}to be honest(?! (?:with|about)\b)"),
    _Form("to be fair", "tbf", rf"{_MUST}to be fair(?! (?:to|with)\b)"),
    _Form("in my humble opinion", "imho", None),
    _Form(
        "in my opinion", "imo", r"(?<!\b(?:believes?|trusts?|interested|confident) )in my opinion"
    ),
    _Form(
        "for your information",
        "fyi",
        r"(?<!\b(?:is|are|was|were|it's|that's|just|only|this's) )for your information",
    ),
    _Form("as soon as possible", "asap", None),
    _Form(
        "at the moment",
        "atm",
        r"at the moment(?! (?:of|when|that|I|he|she|we|they|it|you|the|my|your|someone|everything)\b)",
    ),
    _Form(
        "by the way",
        "btw",
        rf"(?:{_OPENS}by the way|(?<!\b(?:tell|judging|judge|know|see|surprised|confused|annoyed|impressed) )by the way{_ENDS})",
    ),
    _Form(
        "on my way",
        "omw",
        rf"(?:{_OPENS}|(?<=\b(?:I'm|am|was|be|still|already|almost|finally|literally|currently|now|rn) ))on my way",
    ),
    _Form(
        "on the way",
        "otw",
        r"(?<=\b(?:I'm|he's|she's|they're|we're|you're|it's|am|is|are|was|were|be|still|already|just|almost|currently|finally|food|order) )on the way(?! (?:to|out|in|back|up|down|home)\b)",
    ),
    _Form("in real life", "irl", None),
    _Form("away from keyboard", "afk", r"away from (?:the )?keyboard"),
    _Form(
        "be right back",
        "brb",
        rf"(?:I'll |I will )?(?<!\b(?:it'll|he|she|they|it|should|would|could|to|that'll) )be right back(?={_ENDS}| (?:in \d|in an?\b|guys\b|bro\b|I\b|I'm\b|gonna\b|gotta\b|lol\b|okay\b))",
    ),
    _Form(
        "talk to you later",
        "ttyl",
        r"(?:I'll |I will )?(?<!\b(?:to|wanna|gotta|must|should|can't) )talk to you later(?! (?:today|this|about|on|in)\b)",
    ),
    _Form(
        "got to go",
        "gtg",
        rf"(?<!\b(?:he|she|they|who|only|finally|never|always) )(?:got to|gotta) go{_ENDS}",
    ),
    _Form(
        "hit me up",
        "hmu",
        rf"(?:{_OPENS}|(?<=\b(?:to|or|can|you|u|always|if|gotta|should) ))hit me up(?! (?:the|front|there|my)\b)",
    ),
    _Form("let me know", "lmk", rf"{_ASKS}let me know(?! (?:him|them)\b)"),
    _Form("never mind", "nvm", r"(?<!\b(?:I|you|we|they|he|she|would|I'd) )never ?mind"),
    _Form("no problem", "np", rf"{_GREETS}no problem(?=(?: at all)? *(?:[.,!]|$|\n))"),
    _Form("right now", "rn", r"(?<!\b(?:a|the|hard|your|my) )right now"),
    _Form(
        "thank you so much",
        "tysm",
        r"(?<!\b(?:to|wanna|I|we|they|would|can't|should|must|a|the) )thank you so much",
    ),
    _Form(
        "thank you",
        "ty",
        r"(?<!\b(?:to|wanna|I|we|they|would|can't|should|must|a|the|big|my) )thank you(?= for\b| *(?:[.,!]|$|\n))",
    ),
    _Form("good luck have fun", "glhf", r"good luck,? have fun"),
    _Form("good luck", "gl", rf"{_GREETS}good luck(?! charm)"),
    _Form("good game", "gg", rf"{_GREETS}good game(?= *(?:[.,!]|$|\n))"),
    _Form("good night", "gn", rf"{_GREETS}good ?night(?! (?:of|for|sleep|out)\b)"),
    _Form("just kidding", "jk", r"just kidding(?! (?:\w+sel(?:f|ves)|around)\b)"),
    _Form("shaking my head", "smh", None),
    _Form("oh my god", "omg", None),
    _Form(
        "of course",
        "ofc",
        r"(?<!\b(?:matter|change|course|kind|type|sort|start|list) )of course(?! (?:work|feedback|credits?|material|content|load|registration|selection|outlines?|codes?|fees?)\b)",
    ),
    _Form(
        "for real",
        "fr",
        rf"for real(?={_ENDS}| (?:though|tho|bro|man|dude|this|that|I|I'm|it|it's|he|she|they|we|you|lol)\b)",
    ),
    _Form("trying to", "tryna", None),
    _Form("let me", "lemme", rf"{_OPENS}{_ASKS}(?<!\band )let me"),
    _Form(
        "going to do something",
        "gonna",
        r"going to(?= (?:be|have|do|get|go|make|take|see|play|need|try|say|tell|ask|buy|eat|sleep|die|kill|start|stop|finish|work(?= (?:on|out)\b)|use|give|call|look|watch|let|put|come|leave|keep|find|want|happen|send|bring|win|lose|cost|pay|check|run|build|show|talk|wait|drive|order|pick|help|change|add|fix|end|fail|cry|love|hate|like|fuck|not|just|actually|probably)\b)",
    ),
    _Form(
        "want to",
        "wanna",
        r"(?<!\b(?:who|one|someone|somebody|people|guy|guys|person|girl|team|what) (?:do |does |did )?(?:I|you|u|we|they) )want to(?= \w)",
    ),
    _Form(
        "good morning",
        "gm",
        rf"{_GREETS}good morning(?! (?:routine|person|show|america|vibes?|texts?)\b)",
    ),
    _Form(
        "too long didn't read", "tldr", rf"{_OPENS}too long,? didn'?t read(?! (?:it|that|the)\b)"
    ),
    _Form("also known as", "aka", None),
    _Form("point of view", "pov", None),
    _Form(
        "do it yourself",
        "diy",
        r"do[ -]it[ -]yourself(?= \w+s?\b)(?! (?:if|and|or|then|because|cus|with|when)\b)",
    ),
    _Form("estimated time of arrival", "eta", None),
    _Form(
        "to be determined",
        "tbd",
        rf"(?:{_OPENS}|(?<=\b(?:is|are|was|it's|that's|still) ))to be determined(?! (?:by|to)\b)",
    ),
    _Form(
        "to be announced",
        "tba",
        rf"(?:{_OPENS}|(?<=\b(?:is|are|was|it's|that's|still) ))to be announced(?! (?:by|first)\b)",
    ),
    _Form("words per minute", "wpm", None),
    _Form("miles per hour", "mph", r"miles (?:per|an) hour"),
    _Form("frames per second", "fps", None),
    _Form("beats per minute", "bpm", None),
    _Form("revolutions per minute", "rpm", None),
    _Form("megabits per second", "mbps", None),
    _Form("direct messages", "DMs", None),
    _Form("direct message", "DM", None),
    _Form("girlfriend", "gf", None),
    _Form("boyfriend", "bf", None),
    _Form("birthday", "bday", None),
    _Form("information", "info", None),
    _Form("tomorrow", "tmrw", None),
    _Form("tonight", "tn", None),
    _Form("definitely", "def", None),
    _Form("obviously", "obv", None),
    _Form("something", "smth", None),
    _Form(
        "because",
        "bc",
        r"because|cuz|'cause|(?<!\b(?:a|the|root|good|main|real|no|this|that|one|common|which|can|could|will|would|might|may|to|don't|doesn't|only|any|same|also|probable|likely|usually|always) )cause(?= (?:I|I'm|it|it's|he|she|we|they|you|there|that's)\b)",
    ),
    _Form("though", "tho", r"(?<!\bas )though"),
    _Form(
        "kind of",
        "kinda",
        r"(?<!\b(?:what|which|some|any|a|this|that|the|each|every|right|wrong|same|certain|different|new|other|only|best|worst|one|specific|special|my|your|ur|his|her|our|their) )kind of",
    ),
    _Form("okay", "ok", None),
    _Form("are you", "r u", None, extra=True),
    _Form("you're, your", "ur", r"you're|your", extra=True),
    _Form("you", "u", None, extra=True),
    _Form("people", "ppl", None, extra=True),
    _Form("probably", "prob", None, extra=True),
    _Form(
        "please",
        "plz",
        r"(?<!\b(?:to|can't|cannot|couldn't|won't|never|always|not|as you|whatever you|however you) )please",
        extra=True,
    ),
    _Form("before", "b4", None, extra=True),
]
_MEASURES = [
    _Form(
        "kilometres per hour",
        " km/h",
        r"(\d) ?(?:(?:kilomet(?:er|re)s?|km) (?:per|an) hour|km/h|kph|kmph)",
        start="",
    ),
    _Form("kilometres", " km", r"(\d) ?(?:kilomet(?:er|re)s?|km)(?!/)", start=""),
    _Form("centimetres", " cm", r"(\d) ?(?:centimet(?:er|re)s?|cm)", start=""),
    _Form("millimetres", " mm", r"(\d) ?(?:millimet(?:er|re)s?|mm)", start=""),
    _Form("kilograms", " kg", r"(\d) ?(?:kilograms?|kilos?|kg)", start=""),
    _Form("grams", " g", r"(\d) ?(?:grams?|g)", start=""),
    _Form("millilitres", " ml", r"(\d) ?(?:millilit(?:er|re)s?|ml)", start=""),
    _Form(
        "gigabytes",
        " GB",
        r"(\d) ?(?:gigabytes?|gigs?(?! (?:this|next|last|booked|lined)\b)|gb)",
        start="",
    ),
    _Form("terabytes", " TB", r"(\d) ?(?:terabytes?|tb)", start=""),
    _Form(
        "pounds",
        " lbs",
        r"(?<!\b(?:costs?|paid|pay|spent|spend|worth|for) \d{0,6})(\d) ?(?:pounds|lbs)",
        start="",
    ),
    _Form("feet", " ft", r"(\d) ?feet", start=""),
    _Form("minutes", " mins", r"(\d) ?minutes", start=""),
    _Form(
        "seconds",
        " sec",
        r"(\d) ?(?:seconds|second(?! (?:place|year|half|hand|floor)\b))",
        start="",
    ),
    _Form("minute, as in 5 minute break", " min", r"(\d)[ -]minute", start=""),
]

# Speeds said without a number in front.
_BARE_SPEED = re.compile(
    r"(?<![\w'])(?:kilomet(?:er|re)s? (?:per|an) hour|km/h)(?![\w'])", re.IGNORECASE
)
_HUNDRED = re.compile(
    r"(?<![\w'])a hundred(?= (?:wpm|mph|fps|bpm|rpm|mbps|percent|bucks|(?:kilo|centi|milli)?met(?:er|re)s|kilomet|kilograms|kilos|grams|pounds|feet|minutes)(?![\w']))",
    re.IGNORECASE,
)
_SPEED = "kilometres per hour"

BUILT_IN = [(form.said, form.write.strip()) for form in [*_FORMS, *_MEASURES]]

# What a short form stands for, where the list says it in other words or has more than one.
_MEANING = {"gonna": "going to", "ur": "your", "tho": "though"}
_YOU_ARE = re.compile(
    r"(?<![\w'])ur(?= (?:(?!thing|king|ring|string|morning|evening|building|meeting)\w+ing|not|a|the"
    r"|so|there|right|sure|welcome|free)\b)",
    re.IGNORECASE,
)
_LONG = [
    (
        re.compile(rf"(?<![\w']){re.escape(write)}(?![\w'])", re.IGNORECASE),
        _MEANING.get(write, said),
    )
    for write, said in {form.write: form.said for form in reversed(_FORMS)}.items()
    if write != "ok"
]


def in_full(text: str) -> str:
    """Short forms written out, for making something already typed formal."""
    text = _YOU_ARE.sub("you're", text)
    for short, full in _LONG:
        text = short.sub(lambda _, f=full: f, text)
    return text


def shorten(
    text: str, own: Mapping[str, str], without: Collection[str] = (), very_short: bool = False
) -> str:
    """The person's own short forms first, then the usual ones."""
    for said in sorted(own, key=len, reverse=True):
        text = _own(said).sub(lambda _, short=own[said]: short, text)
    for form in _FORMS:
        if (very_short or not form.extra) and form.said not in without:
            text = form.matcher.sub(lambda _, short=form.write: short, text)
    return text


def units(text: str, without: Collection[str] = ()) -> str:
    text = _HUNDRED.sub("100", text)
    for unit in _MEASURES:
        if unit.said not in without:
            text = unit.matcher.sub(lambda m, short=unit.write: m[1] + short, text)
    return text if _SPEED in without else _BARE_SPEED.sub("km/h", text)


def undone(short: str, said: str) -> list[str]:
    """The built-in short forms, by what is said, that stand for `said`: "tmrw" written out as
    "tomorrow"."""
    return [
        name
        for name, write in BUILT_IN
        if write.lower() == short.lower()
        and said.lower() in (*name.lower().split(", "), _MEANING.get(write))
    ]


@lru_cache(maxsize=512)
def _own(said: str) -> re.Pattern[str]:
    phrase = r"[\s-]+".join(map(re.escape, said.split()))
    return re.compile(rf"(?<![\w']){phrase}(?![\w'])", re.IGNORECASE)


_REQUEST = re.compile(r"^(?:abbreviate|shorten) (.{3,60}) (?:as|to) ([\w. -]{1,20}?)[.!]?$", re.I)


def requested(raw: str) -> tuple[str, str] | None:
    """What "abbreviate for your information as F Y I" asks for."""
    asked = _REQUEST.match(raw.strip())
    if not asked:
        return None
    parts = [p for p in re.split(r"[ .-]", asked[2]) if p]
    # Several letters are being spelled out. Several words are an ordinary sentence.
    if len(parts) > 1 and any(len(p) > 1 for p in parts):
        return None
    said, short = asked[1].strip(' ,"').lower(), "".join(parts).lower()
    return (said, short) if 1 <= len(short) <= 8 and len(short) < len(said) else None
