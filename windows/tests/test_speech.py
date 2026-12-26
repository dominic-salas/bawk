"""With a small program in the place of the speech model."""

import sys
import time
from collections.abc import Iterator
from pathlib import Path

import numpy as np
import pytest

from bawk import speech
from bawk.speech import Speech, SpeechStuck

# Counts what it gets. Ends at the first "finish" when told to, or never answers.
READER = """
import json, os, sys
how, number, got = sys.argv[1], 0, 0
once = sys.argv[2] + ".died"
while head := sys.stdin.buffer.read(4):
    order = int.from_bytes(head, "little", signed=True)
    if order > 0:
        got += len(sys.stdin.buffer.read(order)) // 4
        print(json.dumps({"about": number, "so far": str(got)}), flush=True)
    elif order == -1:
        number, got = number + 1, 0
    elif order == -2 and how != "stuck":
        if how == "dies" and not os.path.exists(once):
            open(once, "w").close()
            sys.stdout.close()
            os.close(1)
            import time
            time.sleep(0.3)  # its answers end before it does
            sys.exit(1)
        print(json.dumps({"about": number, "all": f"{got} samples"}), flush=True)
"""


@pytest.fixture
def start(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[object]:
    made: list[Speech] = []
    script = tmp_path / "reader.py"
    script.write_text(READER, encoding="utf-8")
    popen = speech.subprocess.Popen

    def make(how: str) -> Speech:
        def run(arguments: list[str], **options: object) -> object:
            return popen([sys.executable, str(script), how, arguments[-1]], **options)

        monkeypatch.setattr(speech.subprocess, "Popen", run)
        made.append(Speech(tmp_path, tmp_path / "names.txt", patience=5 if how != "stuck" else 1))
        return made[-1]

    yield make
    for one in made:
        one.unload()


SOUND = np.ones(1000, np.float32)


def test_every_sample_arrives_once_also_right_after_another(start) -> None:  # type: ignore[no-untyped-def]
    model, shown = start("well"), []
    first = model.listen(shown.append)
    first.add(SOUND)
    first.drop()
    second = model.listen(shown.append)
    for _ in range(3):
        second.add(SOUND)
    assert second.words() == "3000 samples"


def test_a_program_that_dies_is_replaced_and_nothing_is_lost(start) -> None:  # type: ignore[no-untyped-def]
    hearing = start("dies").listen(lambda _: None)
    for _ in range(3):
        hearing.add(SOUND)
    assert hearing.words() == "3000 samples"


def test_a_preview_that_fails_costs_no_words(start) -> None:  # type: ignore[no-untyped-def]
    def broken(words: str) -> None:
        raise OSError

    hearing = start("well").listen(broken)
    hearing.add(SOUND)
    assert hearing.words() == "1000 samples"


def test_a_program_that_does_not_answer_is_ended(start) -> None:  # type: ignore[no-untyped-def]
    model = start("stuck")
    hearing = model.listen(lambda _: None)
    program = model._program
    with pytest.raises(SpeechStuck):
        hearing.words()
    program._process.wait(5)
    assert not program.alive


def test_nobody_waits_for_words_that_were_cancelled(start) -> None:  # type: ignore[no-untyped-def]
    hearing = start("stuck").listen(lambda _: None)
    began = time.monotonic()
    assert hearing.words(lambda: True) == "" and time.monotonic() - began < 0.5
