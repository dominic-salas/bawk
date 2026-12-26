import json
import time
from pathlib import Path

from bawk.rules.restarts import drop_restarts
from bawk.rules.speech_habits import clean
from bawk.rules.style import Category, Style
from bawk.settings import Settings
from bawk.text import Place, tidy

CHAT = Place(Category.PERSONAL, Style.TEXTING)
EMAIL = Place(Category.EMAIL, Style.FORMAL)
PLAIN = Settings()


def test_a_phrase_that_was_begun_again_is_written_once() -> None:
    cases = json.loads(Path(__file__).with_name("restart-cases.json").read_text("utf-8"))
    for case in cases["changed"]:
        assert drop_restarts(case["said"]) == case["meant"] == clean(case["said"])
    for said in cases["kept"]:  # it may be meant
        assert drop_restarts(said) == said == clean(said)


def test_a_long_text_takes_no_time() -> None:
    start = time.perf_counter()
    assert drop_restarts("It's, " * 3000 + "it was fine.") == "It was fine."
    drop_restarts("it's not that, I think it was and " * 500)
    assert time.perf_counter() - start < 2


def test_the_cases_that_the_phone_version_shares() -> None:
    shared = json.loads(Path(__file__).with_name("cleanup-cases.json").read_text("utf-8"))
    known = Settings(
        words={t["word"]: tuple(t["soundsLike"]) for t in shared["dictionary"]},
    )
    # The phone also puts saved texts into the middle of a sentence.
    cues = [s["cue"] for s in shared["snippets"]]
    wrong = []
    for case in shared["cases"]:
        if any(cue in case["said"].lower() for cue in cues):
            continue
        place = Place(
            Category(case["category"]),
            Style(case["style"]),
            names=shared["screenText"] if case["extras"] else "",
        )
        got = tidy(case["said"], known if case["extras"] else PLAIN, place)
        if got != case["written"]:
            wrong.append((case["said"], case["written"], got))
    assert not wrong, f"{len(wrong)} differ: {wrong[:5]}"
