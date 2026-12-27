import json
import time
from pathlib import Path

import pytest

from bawk import text
from bawk.rules import measures, numbers, speech_habits, spoken_format, style, words
from bawk.rules.restarts import drop_restarts
from bawk.rules.speech_habits import clean
from bawk.rules.style import Category, Style
from bawk.settings import Settings
from bawk.style import letters, texting
from bawk.text import Place, tidy, write

CHAT = Place(Category.PERSONAL, Style.TEXTING)
EMAIL = Place(Category.EMAIL, Style.FORMAL)
PLAIN = Settings()


def test_a_phrase_that_was_begun_again_is_written_once() -> None:
    cases = json.loads(Path(__file__).with_name("restart-cases.json").read_text("utf-8"))
    for case in cases["changed"]:
        assert drop_restarts(case["said"]) == case["meant"] == clean(case["said"])
    for said in cases["kept"]:  # it may be meant
        assert drop_restarts(said) == said == clean(said)


def test_a_beginning_that_was_given_up_is_dropped() -> None:
    cases = json.loads(Path(__file__).with_name("unfinished-cases.json").read_text("utf-8"))
    for case in cases["changed"]:
        assert clean(case["said"]) == case["meant"]
    for said in cases["kept"]:  # it may be meant
        assert clean(said) == said


@pytest.mark.parametrize("tone", [Style.FORMAL, Style.CASUAL, Style.EXCITED])
def test_a_code_name_on_its_own_gets_no_full_stop(tone: Style) -> None:
    place = Place(style=tone)
    mine = Settings(words={"maxRetryCount": ("max retry count",)})
    for said, meant in (
        ("Camel case max retry count.", "maxRetryCount"),
        ("Max retry count.", "maxRetryCount"),
        ("snake case user id", "user_id"),
        ("Kebab case main page.", "main-page"),
        ("Pascal case user profile.", "UserProfile"),
    ):
        assert write(said, mine, place) == meant


def test_other_words_and_sentences_keep_their_full_stop() -> None:
    for said, meant in (
        ("Rename it to camel case max retry count.", "Rename it to maxRetryCount."),
        ("Is it snake case user id?", "Is it user_id?"),
        ("GitHub.", "GitHub."),
        ("Hello.", "Hello."),
        ("Re-entry.", "Re-entry."),
    ):
        assert write(said, PLAIN, Place()) == meant


def test_a_decimal_stays_one_and_is_never_made_of_two_numbers() -> None:
    assert write("It is 2.03.", PLAIN, Place()) == "It is 2.03."
    assert write("It is two point zero three.", PLAIN, Place()) == "It is 2.03."
    for said in ("Two, no, three.", "Two no three.", "Two oh three.", "2, no, 3.", "2 no 3."):
        assert "2.03" not in write(said, PLAIN, Place())


STEPS = [
    (speech_habits, "remove_fillers"),
    (speech_habits, "apply_scratch_that"),
    (speech_habits, "drop_restarts"),
    (speech_habits, "drop_unfinished"),
    (speech_habits, "remove_repeats"),
    (speech_habits, "fix_articles"),
    (speech_habits, "apply_same_kind_corrections"),
    (speech_habits, "_tidy"),
    (speech_habits, "capitalize_sentences"),
    (words, "swap"),
    (words, "apply_dictionary"),
    (words, "names_on_screen"),
    (words, "match_names"),
    (spoken_format, "code_names"),
    (spoken_format, "punctuation"),
    (spoken_format, "lists"),
    (numbers, "to_digits"),
    (measures, "corrected"),
    (measures, "clock"),
    (text, "_joined"),
    (text, "spell"),
    (text, "fit"),
    (style, "apply"),
    (letters, "written_out"),
    (letters, "laid_out"),
    (texting, "shorten"),
]


@pytest.mark.parametrize(("module", "name"), STEPS)
def test_the_words_stay_when_a_rule_fails(
    module: object, name: str, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    failed = []

    def fail(*_: object, **__: object) -> str:
        failed.append(name)
        raise IndexError("the train leaves")

    monkeypatch.setattr(module, name, fail)
    for place in (Place(), CHAT, EMAIL):
        assert "train leaves on fri" in write("The train leaves on Friday.", PLAIN, place).lower()
    assert failed
    assert "IndexError" in caplog.text
    assert "train" not in caplog.text  # what was said is never logged


def test_a_long_text_takes_no_time() -> None:
    start = time.perf_counter()
    assert drop_restarts("It's, " * 3000 + "it was fine.") == "It was fine."
    drop_restarts("it's not that, I think it was and " * 500)
    for said in ("people don't really they're ", "I went to the ", "in the ", "so I can't even "):
        clean(said * 1000)
    assert time.perf_counter() - start < 3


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
