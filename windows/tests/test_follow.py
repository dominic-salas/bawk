import threading
import time
from collections.abc import Callable

import numpy as np
import pytest

from bawk.follow import Cut, Follower, going_on, mended, over
from bawk.parakeet import Heard, Stop, Stopped, text_of
from bawk.sound import RATE, Samples

_BLOCK = RATE // 20


def sound(seconds: float, loud: bool = True) -> Samples:
    count = int(seconds * RATE)
    if not loud:
        return np.full(count, 0.0005, np.float32)
    return (np.sin(np.arange(count) / 5) * 0.3).astype(np.float32)


def heard(text: str, *times: float) -> Heard:
    """A piece for each word, and one for each mark behind a word."""
    pieces = [f"▁{word}" for word in text.split()]
    return list(zip(pieces, times, strict=True))


class Model:
    """Hears a word for each half second of loud sound, and takes `slow` seconds."""

    def __init__(self, slow: float = 0.0) -> None:
        self.slow, self.reads, self.stopped = slow, [], 0
        self.reading = threading.Event()

    reads: list[float]

    def __call__(self, samples: Samples, stop: Stop) -> Heard:
        self.reads.append(samples.size / RATE)
        self.reading.set()
        until = time.monotonic() + self.slow
        while time.monotonic() < until:
            if stop.options.terminate:
                self.stopped += 1
                raise Stopped
            time.sleep(0.001)
        found: Heard = []
        for n, start in enumerate(range(0, samples.size, RATE // 2)):
            if np.abs(samples[start : start + RATE // 2]).max() > 0.05:
                found.append((f"▁w{n}", start / RATE))
        return found


def follow(model: Model) -> tuple[Follower, list[str]]:
    shown: list[str] = []
    return Follower(model, shown.append), shown


def soon(true: Callable[[], object]) -> None:
    until = time.monotonic() + 5
    while not true():
        assert time.monotonic() < until
        time.sleep(0.002)


def test_what_was_read_in_the_silence_is_the_answer() -> None:
    model = Model()
    follower, shown = follow(model)
    follower.add(np.concatenate([sound(1), sound(0.5, loud=False)]))
    soon(lambda: shown)
    follower.add(sound(0.5, loud=False))
    assert follower.finish() == "w0 w1" == shown[-1]
    assert len(model.reads) == 1


def test_a_tap_that_is_heard_costs_no_read_but_a_word_does() -> None:
    model = Model()
    follower, shown = follow(model)
    follower.add(np.concatenate([sound(1), sound(1, loud=False)]))
    soon(lambda: shown)
    follower.add(sound(0.05))
    assert follower.finish() == "w0 w1" and len(model.reads) == 1

    follower, shown = follow(model)
    follower.add(np.concatenate([sound(1), sound(1, loud=False)]))
    soon(lambda: shown)
    follower.add(sound(0.4))
    assert follower.finish() == "w0 w1 w4" and len(model.reads) == 3


def test_an_old_read_is_stopped_at_the_end() -> None:
    model = Model(slow=0.3)
    follower, _ = follow(model)
    follower.add(sound(1))
    soon(model.reading.is_set)
    follower.add(sound(0.5))
    assert follower.finish() == "w0 w1 w2"
    assert model.stopped == 1 and model.reads == [1.0, 1.5]


def test_silence_and_very_little_sound_give_no_words() -> None:
    model = Model()
    for samples in (sound(2, loud=False), sound(0.1), np.zeros(0, np.float32)):
        follower, _ = follow(model)
        follower.add(samples)
        assert follower.finish() == ""
    assert not model.reads


def test_a_problem_of_the_model_is_told() -> None:
    def broken(samples: Samples, stop: Stop) -> Heard:
        raise MemoryError

    follower = Follower(broken, lambda _: None)
    follower.add(sound(1))
    try:
        follower.finish()
    except MemoryError:
        return
    raise AssertionError


def test_a_dropped_dictation_ends() -> None:
    model = Model(slow=2)
    follower, shown = follow(model)
    follower.add(sound(1))
    soon(model.reading.is_set)
    follower.drop()
    follower._thread.join(1)
    assert not follower._thread.is_alive() and not shown


def test_a_sentence_is_over_when_enough_is_said_after_it() -> None:
    words = heard("One two. Three four", 0.5, 1.0, 1.8, 2.2)
    assert over(words, 3.0) is None
    assert over(words, 3.4) == Cut(2, 1.0, 1.8)
    assert over(heard("It is 3. 5 now", 0.5, 1.0, 1.4, 1.5, 1.8), 5) is None


def test_very_long_sentences_are_cut_at_the_longest_pause() -> None:
    times = [n * 0.4 for n in range(5)] + [2.6 + n * 0.4 for n in range(25)]
    words = heard(" ".join(["so"] * 30), *times)
    assert over(words, 11) is None
    assert over(words, 13) == Cut(5, times[4], times[5])


def test_what_is_over_is_not_read_again() -> None:
    model = Model()
    follower, shown = follow(model)

    def ends(samples: Samples, stop: Stop) -> Heard:
        found = model(samples, stop)
        return [(f"{piece}." if piece == "▁w1" else piece, when) for piece, when in found]

    follower._read = ends
    follower.add(np.concatenate([sound(1), sound(1, loud=False), sound(2)]))
    soon(lambda: shown)
    follower.add(np.concatenate([sound(1), sound(0.5, loud=False)]))
    text = follower.finish()
    assert text.startswith("w0 w1. ") and max(model.reads[1:]) < 4.6


def test_a_sentence_cut_in_two_goes_on_in_small_letters() -> None:
    assert going_on("The shop.") == "the shop." and going_on("A shop") == "a shop"
    for kept in ("I left", "I'm late", "NASA too"):
        assert going_on(kept) == kept


def test_a_name_after_the_cut_keeps_its_capital() -> None:
    for second, shown in (("▁London", "London"), ("▁the", "the")):
        follower, _ = follow(Model())
        follower._heard = [("▁to", 0.0), (second, 1.0)]
        follower._sound = sound(4)
        follower._put_away(Cut(1, 0.1, 0.9))
        assert follower._part([("▁" + second[1:].capitalize(), 0.1)]) == shown
        follower.drop()


def test_the_end_of_a_word_is_read_when_the_last_read_cut_it() -> None:
    model = Model()
    follower, _ = follow(model)
    follower.add(sound(0.95))
    soon(lambda: model.reads)
    soon(lambda: not follower._reading)
    follower.add(sound(0.1))  # too short for a word of its own
    assert follower.finish() == "w0 w1 w2" and model.reads == [0.95, 1.05]


def test_a_long_read_is_not_stopped_by_every_pause() -> None:
    model = Model(slow=0.2)
    follower, shown = follow(model)
    follower.add(sound(13))
    soon(model.reading.is_set)
    for _ in range(3):
        follower.add(np.concatenate([sound(0.3), sound(0.3, loud=False)]))
        time.sleep(0.05)
    soon(lambda: shown)
    assert model.stopped == 1
    follower.finish()


@pytest.mark.parametrize(
    ("before", "last", "now", "text"),
    [
        ("it is longer now", "week", "Is longer now.", "it is longer now."),  # missed one
        ("and it is longer", "week", "Is longer now.", "and it is longer now."),  # and two
        ("surgeon that will be", "the", "The surgeon that was", "surgeon that was"),  # once more
        ("and then we", "walking", "Ing and then we left", "and then we left"),
        ("Then stop", "week", "Stop now please", "Then stop now please"),
        ("sales went up", "week", "Sales went down", "Sales went down"),
        ("sales went up", "week", "Costs went up", "Costs went up"),  # heard differently now
        ("no no it is", "week", "No it is fine", "no no it is fine"),
        ("went up", "week", "Up", "Up"),
        ("", "", "Hello there you", "Hello there you"),
    ],
)
def test_a_word_that_was_cut_is_put_back(before: str, last: str, now: str, text: str) -> None:
    pieces = [heard(each, *map(float, range(len(each.split())))) for each in (now, before)]
    assert text_of(mended(*pieces, last)) == text


def test_the_first_word_after_a_cut_is_not_lost() -> None:
    answers = [heard("Hi there. it is longer now", 0, 0.5, 1.2, 1.5, 1.8, 2.1)]

    def read(samples: Samples, stop: Stop) -> Heard:
        return answers.pop() if answers else heard("Is longer now", 0.2, 0.5, 0.8)

    follower = Follower(read, lambda text: None)
    follower.add(np.concatenate([sound(4), sound(0.2, loud=False)]))
    soon(lambda: follower._parts)
    follower.add(sound(0.3))
    assert follower.finish() == "Hi there. it is longer now"


def test_a_cut_keeps_clear_of_the_next_word() -> None:
    follower, _ = follow(Model())
    follower._heard = heard("one two", 0.5, 1.5)
    follower._sound = np.concatenate([sound(1), sound(0.3, loud=False), sound(3)])
    follower._put_away(Cut(1, 0.5, 1.5))
    assert 4.3 - follower._sound.size / RATE < 1.2
    follower.drop()
