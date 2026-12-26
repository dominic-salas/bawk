import json
from pathlib import Path

from bawk.rules.style import Category, Style
from bawk.settings import Settings
from bawk.text import Place, tidy

CHAT = Place(Category.PERSONAL, Style.TEXTING)
EMAIL = Place(Category.EMAIL, Style.FORMAL)
PLAIN = Settings()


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
