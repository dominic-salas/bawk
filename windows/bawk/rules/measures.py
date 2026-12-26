"""Clock times the speech model writes as "2.30" or "645", and corrected amounts such as
"90 mph, 90 km per hour". Works on numbers already written as digits."""

import re
from collections.abc import Callable

# What it measures, the system it belongs to, and its size there: "5 feet 5 inches" is one length,
# but nobody means "5 minutes 5 hours".
_UNITS = [
    (re.compile(pattern, re.IGNORECASE), kind, system, size)
    for pattern, kind, system, size in (
        (r"mph|miles? (?:per|an) hour", "speed", "imperial speed", 1),
        (r"(?:km|kilomet(?:er|re)s?) (?:per|an) hour|km/h|kmh|kph", "speed", "metric speed", 1),
        (r"miles?", "distance", "imperial", 4),
        (r"yards?", "distance", "imperial", 3),
        (r"feet|foot|ft", "distance", "imperial", 2),
        (r"inch(?:es)?", "distance", "imperial", 1),
        (r"km|kilomet(?:er|re)s?", "distance", "metric", 4),
        (r"met(?:er|re)s?", "distance", "metric", 3),
        (r"cm|centimet(?:er|re)s?", "distance", "metric", 2),
        (r"mm|millimet(?:er|re)s?", "distance", "metric", 1),
        (r"pounds?|lbs?", "weight", "imperial", 2),
        (r"ounces?|oz", "weight", "imperial", 1),
        (r"kg|kilos?|kilograms?", "weight", "metric", 2),
        (r"g|grams?", "weight", "metric", 1),
        (r"years?", "time", "time", 7),
        (r"months?", "time", "time", 6),
        (r"weeks?", "time", "time", 5),
        (r"days?", "time", "time", 4),
        (r"hours?", "time", "time", 3),
        (r"minutes?|mins?", "time", "time", 2),
        (r"seconds?|secs?", "time", "time", 1),
        (r"dollars?|bucks", "money", "money", 2),
        (r"cents?", "money", "money", 1),
        (r"gigabytes?|gigs?|gb", "data", "data", 2),
        (r"megabytes?|megs?|mb", "data", "data", 1),
        (r"volts?", "volts", "power", 1),
        (r"amps?", "amps", "power", 1),
        (r"percent|%", "percent", "percent", 1),
    )
]
_UNIT = "|".join(unit.pattern for unit, *_ in _UNITS)
_DAY = (
    r"(?:today|tonight|tomorrow|tmr|(?:this|in the|tomorrow) (?:morning|afternoon|evening)"
    r"|(?:on )?(?:mon|tues|wednes|thurs|fri|satur|sun)day|[ap]\.?m\b)"
)
_AT = r"(?:at|by|around|about|before|after|until|till|til|from|past|for|between)"
_HOUR_POINT = re.compile(r"(?<![\d.,:$£€])\b(1[0-2]|[1-9])\.([0-5]\d)\b(?![.:%]?\d|%)")
_HOUR_RUN = re.compile(r"(?<![\d.,:$£€#-])\b(1[0-2]|[1-9])([0-5]\d)\b(?![.:,%-]?\d|%)")
_DAY_NEXT = re.compile(rf"\s*,? ?{_DAY}", re.IGNORECASE)
_EVENT_NEXT = re.compile(
    r" (?:meeting|class|lecture|exam|call|appointment|train|bus|flight|movie|showing|practice)\b",
    re.IGNORECASE,
)
_DAY_BEFORE = re.compile(rf"\b{_DAY},? {_AT} $", re.IGNORECASE)
_AT_BEFORE = re.compile(rf"\b{_AT} $", re.IGNORECASE)
# "Between 2:30 and 4.15"
_TIME_BEFORE = re.compile(r"\d:\d\d(?: ?[ap]m)? (?:and|or|to|until|till|-) $", re.IGNORECASE)
_PLAN = re.compile(
    r"\b(?:meet|meeting|leave|leaving|left|arrive|arriving|come|coming|see (?:you|u)|be (?:there|here|home)"
    r"|starts?|starting|ends?|opens?|closes?|closing|lands?|wake up|woke up|pick (?:me|you|him|her|them) up"
    r"|dinner|lunch|breakfast|class|exam|appointment|flight|bus|train|movie|practice|shift|call|moved|pushed|rescheduled)\b"
    rf"[^.!?\n]{{0,40}}\b(?:{_AT}|(?<!up )to) $",
    re.IGNORECASE,
)
_HALF_DAY_NEXT = re.compile(r"\s*[ap]\.?m\b", re.IGNORECASE)
_OFFER = re.compile(rf"\b(?:do|say|try|make it|how about|what about|{_AT}) $", re.IGNORECASE)
# "Between 1.25 and 1.35 mm"
_UNIT_NEXT = re.compile(rf"(?: (?:and|or|to) \d[\d.]*)? ?(?:{_UNIT})(?![\w/])", re.IGNORECASE)
_CLAUSE_ENDS = re.compile(
    r"\s*(?:[.,!?;]|$|\n)|\s+(?:and|or|so|but|if|then|because|cause|instead|sharp|to|until|till)\b",
    re.IGNORECASE,
)
_NOT_A_TIME = re.compile(
    r"\b(?:priced|valued|trading|trades|sits|sitting|stays|capped|voltage|volts|gpa|average|averages"
    r"|costs?|paid|pay|fare|price|tickets?|fee|rent|gas|sells?|sold|version|weigh|weighs|weight|bench|squat|deadlift|score|ratio|rate|scale)\b[^.!?\n]{0,30}$",
    re.IGNORECASE,
)


def clock(text: str) -> str:
    def pointed(m: re.Match[str]) -> bool:
        before, after = m.string[: m.start()], m.string[m.end() :]
        sure = (
            _DAY_NEXT.match(after)
            or _EVENT_NEXT.match(after)
            or _DAY_BEFORE.search(before)
            or _TIME_BEFORE.search(before)
            or _PLAN.search(before)
        )
        round_time = int(m[2]) % 5 == 0 and _AT_BEFORE.search(before)
        return bool(sure or (round_time and _CLAUSE_ENDS.match(after)))

    def run(m: re.Match[str]) -> bool:
        before, after = m.string[: m.start()], m.string[m.end() :]
        if m[2] == "00":
            return False
        if _DAY_BEFORE.search(before) or _TIME_BEFORE.search(before):
            return _ends_or_day(after)
        planned = _PLAN.search(before) and _ends_or_day(after)
        offered = _OFFER.search(before) and _DAY_NEXT.match(after)
        return int(m[2]) % 5 == 0 and bool(planned or offered)

    def fits(m: re.Match[str], is_time: Callable[[re.Match[str]], bool]) -> bool:
        before, after = m.string[: m.start()], m.string[m.end() :]
        if _HALF_DAY_NEXT.match(after):
            return True
        return is_time(m) and not _UNIT_NEXT.match(after) and not _NOT_A_TIME.search(before)

    # One at a time, since a time makes the number after it more likely to be one.
    for pattern, is_time in ((_HOUR_POINT, pointed), (_HOUR_RUN, run)):
        at = 0
        while m := pattern.search(text, at):
            new = f"{m[1]}:{m[2]}" if fits(m, is_time) else m[0]
            text = text[: m.start()] + new + text[m.end() :]
            at = m.start() + len(new)
    return text


def _ends_or_day(after: str) -> bool:
    return bool(_CLAUSE_ENDS.match(after) or _DAY_NEXT.match(after))


_AMOUNT = r"\d[\d,]*(?:\.\d+)?|a|an|one|two|three|four|five|six|seven|eight|nine"
_CUE = (
    r"(?:(?:no|oh|wait(?=,| no)|sorry|actually|I mean|I meant|or rather|make (?:that|it)|well)\b,?\s*)"
    r"{1,3}"
)
_SURE_CUE = re.compile(
    r"actually|wait|sorry|I mean|rather|make (?:that|it)|,\s*no\b", re.IGNORECASE
)
_AMOUNTS = re.compile(
    rf"\b(?P<low>(?:{_AMOUNT})(?: to |-))?(?P<old>{_AMOUNT}) ?(?P<unit>{_UNIT})(?![\w/])"
    rf"(?P<between>[,.]?\s+(?:{_CUE})?)"
    rf"(?P<new>(?:{_AMOUNT}) ?)?(?P<unit2>{_UNIT})(?![\w/])",
    re.IGNORECASE,
)
_PRICES = re.compile(rf"\$\d[\d,.]*(?<![,.]),?\s+(?P<cue>{_CUE})(?P<new>\$\d)", re.IGNORECASE)
# "3 hours, actually 20 minutes was traffic" says something new.
_NEW_THOUGHT = re.compile(
    r"\s+(?:is|are|was|were|has|have|had|will|would|can|could|of)\b", re.IGNORECASE
)


def corrected(text: str) -> str:
    """The amount said last, when the first one was a slip."""

    def price(m: re.Match[str]) -> str:
        after = re.sub(r"^[\d,.]*\d", "", m.string[m.end() :])
        said = m[0][: m.start("new") - m.start()]
        return m[0] if _NEW_THOUGHT.match(after) or not _SURE_CUE.search(said) else m["new"]

    def write(m: re.Match[str]) -> str:
        old, new = _measure(m["unit"]), _measure(m["unit2"])
        said_more = old[0] == "distance" and new[0] == "speed"  # "90 miles, 90 km per hour"
        if old[0] != new[0] and not said_more:
            return m[0]
        if _SURE_CUE.search(m["between"]):
            if "." in m["between"] or _NEW_THOUGHT.match(m.string[m.end() :]):
                return m[0]
            if m["new"]:
                return f"{m['new']}{m['unit2']}"
            # "90 mph, actually kilometres per hour"
            return f"{m['low'] or ''}{m['old']} {m['unit2']}" if old != new else m[0]
        one_amount = old[1] == new[1] and old[2] > new[2]  # "5 feet 5 inches"
        same = m["new"] and m["old"].lower() == m["new"].strip().lower()
        if not same or old == new or one_amount:
            return m[0]
        return f"{m['low'] or ''}{m['new']}{m['unit2']}"

    text = _PRICES.sub(price, text)
    while (changed := _AMOUNTS.sub(write, text)) != text:
        text = changed
    return text


def _measure(unit: str) -> tuple[str, str, int]:
    return next((kind, system, size) for form, kind, system, size in _UNITS if form.fullmatch(unit))
