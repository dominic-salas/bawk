import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from bawk.field import UNKNOWN, Field
from bawk.rules.style import Category, Style
from bawk.session import LISTENING, OFF, WORKING, Session
from bawk.settings import Store
from bawk.sound import RATE, Samples
from bawk.speech import SpeechStuck
from bawk.window import OFF_HERE, Front

DISCORD = Front(7, "c:\\discord.exe", "Discord")
NOTES = Front(8, "c:\\notepad.exe", "notes")
GAME = Front(9, "d:\\steamapps\\common\\x\\x.exe", "x")
EMPTY = Field(before="", key="1")

LOUD = (np.sin(np.arange(RATE // 10) / 5) * 0.3).astype(np.float32)
QUIET = np.full(RATE // 10, 0.002, np.float32)


class World:
    """Everything around the session, driven by what the microphone gives next."""

    def __init__(self, folder: Path, learning: bool = False) -> None:
        self.folder = folder
        self.front, self.field = DISCORD, EMPTY
        self.now, self.tick = 0.0, 1
        self.sounds: list[Samples | Callable[[], None]] = []
        self.heard = "Hello there."
        self.reads: list[int] = []
        self.screen: list[str] = []
        self.wrote: list[tuple[str, int, bool]] = []
        self.accepts = 10_000
        self.erased, self.erases = 0, 1000
        self.told: list[tuple[str, ...]] = []
        self.record: list[tuple[str, str]] = []
        self.muted = self.escape = False
        self.stuck = False
        self.shows = ""  # the words so far, with each piece of sound
        self.unloaded = 0
        self.on_letters: Callable[[], None] | None = None  # before each few that are typed
        self.looks: list[str] = []  # what the field holds each time it is read
        self.store = Store(folder)
        texting = {Category.PERSONAL: Style.TEXTING}
        self.store.change(lambda now: replace(now, learn=learning, styles=texting))
        self.session = Session(
            self.store,
            self,
            self,
            Typing(self),
            self,
            lambda: self.front,
            lambda: self.muted,
            lambda: self.tick,
            lambda: self.escape,
            self.microphone,
            lambda: self.now,
        )

    def microphone(self, name: str) -> "Mic":
        self.asked_for = name
        return Mic(self)

    # the speech model
    installed = True

    def know(self, names: set[str]) -> None: ...
    def load(self) -> None: ...
    def unload(self) -> None:
        self.unloaded += 1

    def close(self) -> None: ...

    def listen(self, show: Callable[[str], None]) -> "Hearing":
        return Hearing(self, show)

    def read(self, samples: Samples) -> str:
        if self.stuck:
            raise SpeechStuck
        self.reads.append(samples.size)
        return self.heard

    # the program in front
    def focused(self) -> Field:
        return self.field

    def takes_text(self) -> bool | None:
        if self.on_letters:
            self.on_letters()
        if self.field.password or not self.field.box:
            return False
        return True if self.field.known else None

    def text(self, key: str = "") -> str | None:
        if key != self.field.key:
            return None
        return self.looks.pop(0) if self.looks else None

    def select(self, text: str) -> bool:
        return False

    # who is told
    def state(self, state: str, level: int) -> None:
        if not self.told or self.told[-1] != (state,):
            self.told.append((state,))

    def words(self, text: str) -> None:
        self.screen.append(text)

    def typed(self, text: str, front: Front) -> None:
        self.record.append((text, front.program))

    def done(self, note: str) -> None:
        self.told.append(("done", note))

    def failed(self, title: str, why: str) -> None:
        assert len(title) <= 24 and len(why) <= 40 and (title + why).isascii()
        self.told.append(("failed", title))

    def say(self, *sounds: Samples | Callable[[], None], stop: bool = True) -> None:
        """Tap, these sounds, tap, and wait until it is over."""
        self.sounds = [*sounds] + ([self.session.stop] if stop else [])
        self.session.start()
        self.wait()

    def wait(self) -> None:
        until = time.monotonic() + 5
        while self.session.state != OFF:
            assert time.monotonic() < until, "still busy"
            time.sleep(0.005)

    @property
    def problems(self) -> list[str]:
        return [note[1] for note in self.told if note[0] == "failed"]


class Typing:
    def __init__(self, world: World) -> None:
        self.world = world

    def type(self, text: str, window: int, messages: bool, safe: Callable[[], bool]) -> int:
        if not safe():
            return 0
        self.world.wrote.append((text[: self.world.accepts], window, messages))
        self.world.tick += 1
        return min(len(text), self.world.accepts)

    def erase(self, count: int, window: int, safe: Callable[[], bool]) -> int:
        if not safe():
            return 0
        self.world.erased = min(count, self.world.erases)
        self.world.tick += 1
        return self.world.erased


class Hearing:
    def __init__(self, world: World, show: Callable[[str], None]) -> None:
        self.world, self.show = world, show
        self.sound: list[Samples] = []

    def add(self, samples: Samples) -> None:
        self.sound.append(samples)
        if self.world.shows and samples.size:
            self.show(self.world.shows)

    def words(self, over: Callable[[], bool]) -> str:
        reading = ThreadPoolExecutor(1)
        words = reading.submit(self.world.read, np.concatenate(self.sound))
        reading.shutdown(wait=False)
        while not wait([words], 0.01).done:
            if over():
                return ""
        return words.result()

    def drop(self) -> None: ...


class Mic:
    def __init__(self, world: World) -> None:
        self.world = world

    def start(self) -> None: ...
    def wake(self) -> None: ...
    def stop(self) -> None: ...

    def read(self, wait: float) -> Samples:
        self.world.now += 0.1
        while self.world.sounds:
            sound = self.world.sounds.pop(0)
            if isinstance(sound, np.ndarray):
                return sound
            sound()
        return np.zeros(0, np.float32)


@pytest.fixture
def world(tmp_path: Path) -> World:
    return World(tmp_path)


def test_types_what_was_said_in_the_window_in_front_at_the_second_tap(world: World) -> None:
    def move() -> None:
        world.front = NOTES

    world.say(LOUD, LOUD, move, LOUD)
    assert world.wrote == [("Hello there.", 8, False)]
    assert world.told[-2:] == [("done", ""), ("off",)]


def test_all_of_the_sound_is_given_to_the_model(world: World) -> None:
    world.say(*[LOUD] * 8, *[QUIET] * 8, LOUD)
    assert world.reads == [17 * LOUD.size]


def test_the_words_so_far_are_shown_until_the_end(world: World) -> None:
    world.shows = "Hello"
    world.say(LOUD, LOUD, world.session.stop, LOUD)
    assert world.screen and set(world.screen) == {"Hello"}
    shown = len(world.screen)
    world.session._show("Too late")
    assert len(world.screen) == shown


def test_the_model_stays_while_there_is_room_and_goes_when_unused(world: World) -> None:
    world.now = 1000
    world.say(LOUD, LOUD)
    world.session.rest(True)
    world.session.rest(False)
    assert not world.unloaded
    world.now += 601
    world.session.rest(True)
    assert not world.unloaded
    world.session.rest(False)
    assert world.unloaded == 1


def test_words_that_nobody_came_back_for_are_forgotten(world: World) -> None:
    world.accepts = 0
    world.say(LOUD, LOUD)
    world.session.rest(True)
    assert world.session._raw
    world.now += 601
    world.session.rest(True)
    assert not world.session._raw


@pytest.mark.parametrize(
    ("change", "problem"),
    [
        ({"front": GAME}, "Not in a game"),
        ({"muted": True}, "Your mic is muted"),
        ({"installed": False}, "Bawk can't start"),
    ],
)
def test_does_not_start(world: World, change: dict[str, object], problem: str) -> None:
    vars(world).update(change)
    world.say(LOUD)
    assert world.problems == [problem] and not world.reads


def test_never_listens_or_types_in_a_password_box(world: World) -> None:
    world.field = Field(password=True)
    world.say(*[LOUD] * 5, stop=False)
    assert world.problems == ["Not in a password box"] and not world.wrote

    world.field, world.told = EMPTY, []

    def move() -> None:
        world.field = Field(password=True)

    world.say(LOUD, LOUD, LOUD, move)
    assert world.problems == ["Not in a password box"] and not world.wrote
    world.say()  # still there
    assert not world.wrote
    world.field = EMPTY
    world.say()  # the words were kept for the right place
    assert world.wrote == [("hello there", 7, False)]


def test_a_password_box_that_gets_the_cursor_while_typing(world: World) -> None:
    def move() -> None:
        world.field = Field(password=True)

    world.on_letters = move
    world.say(LOUD, LOUD)
    assert not world.wrote and world.problems == ["Your words are kept"]


def test_types_only_into_a_text_box(world: World) -> None:
    world.field = Field(box=False)  # such as a video, where letters are shortcuts
    world.say(LOUD, LOUD)
    assert not world.wrote and world.problems == ["No text box"]
    world.field = EMPTY
    world.say()  # the words waited for a click into one
    assert world.wrote == [("hello there", 7, False)]


def test_a_player_that_gets_the_keyboard_while_typing(world: World) -> None:
    def move() -> None:
        world.field = Field(box=False)

    world.on_letters = move
    world.say(LOUD, LOUD)
    assert not world.wrote and world.problems == ["Your words are kept"]


def test_words_without_a_text_box_make_way_for_new_ones(world: World) -> None:
    world.field = Field(box=False)
    world.say(LOUD, LOUD)
    world.say()
    assert world.problems == ["No text box"] * 2 and len(world.reads) == 1
    world.field, world.heard = EMPTY, "Type that again."
    world.say(LOUD, LOUD)
    assert world.wrote == [("hello there", 7, False)] and len(world.reads) == 2


def test_a_text_box_that_is_only_named_the_second_time(world: World) -> None:
    looks = [Field(box=False), EMPTY]
    world.focused = lambda: looks.pop(0) if len(looks) > 1 else looks[0]  # type: ignore[method-assign]
    world.sounds = []
    world.session._raw, world.session._kept_at = "Hello there.", 0.0
    world.say()
    assert world.wrote == [("hello there", 7, False)] and not world.problems


def test_a_program_that_does_not_say_what_box_it_is_is_typed_into_the_second_time(
    world: World,
) -> None:
    world.field = UNKNOWN
    world.say(LOUD, LOUD)
    assert not world.wrote and world.problems == ["Your words are kept"]
    world.front = NOTES
    world.say()
    assert not world.wrote  # another window: that was not agreed to
    world.say()
    assert world.wrote == [("Hello there.", 8, False)]


def test_a_silent_program_is_still_asked_while_typing(world: World) -> None:
    world.field = UNKNOWN
    world.say(LOUD, LOUD)

    def answers() -> None:
        world.field = Field(password=True)

    world.on_letters = answers
    world.say()  # the second go, and now it says what box it is
    assert not world.wrote


def test_another_window_in_between_does_not_count_as_silence(world: World) -> None:
    focused, looks = world.focused, 0

    def switching() -> Field:
        nonlocal looks
        looks += 1
        world.front = NOTES if looks == 2 else DISCORD  # away while the words are to go in
        return focused()

    world.focused = switching  # type: ignore[method-assign]
    world.say(LOUD, LOUD)
    assert not world.wrote and world.problems == ["Your words are kept"]
    world.focused, world.front = focused, DISCORD  # type: ignore[method-assign]
    world.field = UNKNOWN
    world.say()
    assert not world.wrote  # its first silence, so it is warned about first
    world.say()
    assert len(world.wrote) == 1


def test_words_for_a_box_that_turns_out_to_be_for_a_password_are_dropped(world: World) -> None:
    asked = threading.Event()

    def late() -> Field:
        asked.wait(5)
        return Field(password=True)

    world.focused = late  # type: ignore[method-assign]
    world.sounds = [LOUD, LOUD, world.session.stop]
    world.session.start()
    while world.session.state != WORKING:
        time.sleep(0.005)
    asked.set()
    world.wait()
    assert world.problems == ["Not in a password box"] and not world.session._raw


def test_off_for_the_program_that_came_in_front(world: World) -> None:
    world.store.change(lambda now: replace(now, programs={"notepad.exe": OFF_HERE}))

    def move() -> None:
        world.front = NOTES

    world.say(LOUD, LOUD, move)
    assert not world.wrote and world.problems == ["Bawk is off here"]


def test_the_microphone_stays_off_in_a_password_box(world: World) -> None:
    world.field = Field(password=True)
    world.say(LOUD, stop=False)
    assert world.sounds and not hasattr(world, "asked_for")


@pytest.mark.parametrize("how", ["escape", "cancel"])
def test_can_be_cancelled(world: World, how: str) -> None:
    def cancel() -> None:
        if how == "escape":
            world.escape = True
        else:
            world.session.cancel()

    world.say(LOUD, LOUD, cancel, stop=False)
    assert not world.wrote and not world.problems


def test_stops_by_itself_when_nothing_is_said(world: World) -> None:
    world.say(LOUD, LOUD, stop=False)
    assert world.now > 45 and world.wrote


def test_says_when_the_microphone_gives_nothing(world: World) -> None:
    world.say(stop=False)
    assert 20 < world.now < 22 and world.problems == ["The mic is silent"]


def test_keeps_the_words_when_they_cannot_be_typed(world: World) -> None:
    world.accepts = 0
    world.say(LOUD, LOUD)
    assert world.problems == ["Your words are kept"]
    world.accepts, world.front = 10_000, NOTES
    world.session.toggle()
    world.wait()
    assert world.wrote[-1] == ("Hello there.", 8, False)
    world.say(LOUD, LOUD)
    assert len(world.reads) == 2  # listening again


def test_types_the_rest_at_the_next_tap(world: World) -> None:
    world.accepts = 5
    world.say(LOUD, LOUD)
    assert world.problems == ["Not all typed"]
    world.accepts = 10_000
    world.session.toggle()
    world.wait()
    assert [text for text, *_ in world.wrote] == ["hello", " there"]


def test_the_rest_is_kept_when_it_cannot_be_typed_either(world: World) -> None:
    world.accepts = 5
    world.say(LOUD, LOUD)
    for accepts in (0, 10_000):
        world.accepts = accepts
        world.session.toggle()
        world.wait()
    assert world.wrote[-1][0] == " there"


def test_can_be_cancelled_while_the_words_are_worked_out(world: World) -> None:
    read = world.read

    def cancelled(samples: Samples) -> str:
        world.session.cancel()
        return read(samples)

    world.read = cancelled  # type: ignore[method-assign]
    world.say(LOUD, LOUD)
    assert not world.wrote and not world.screen
    world.read = read  # type: ignore[method-assign]
    world.say(LOUD, LOUD)
    assert len(world.reads) == 2  # it listened again and typed nothing old


def test_a_password_box_that_got_the_cursor_meanwhile(world: World) -> None:
    read = world.read

    def moved(samples: Samples) -> str:
        world.field = Field(password=True)
        return read(samples)

    world.read = moved  # type: ignore[method-assign]
    world.say(LOUD, LOUD)
    assert not world.wrote and world.problems == ["Not in a password box"]


def test_a_game_that_came_up_keeps_the_words(world: World) -> None:
    def play() -> None:
        world.front = GAME

    world.say(LOUD, LOUD, play)
    assert world.problems == ["Your words are kept"] and not world.wrote


def test_says_when_the_model_is_held_up(world: World) -> None:
    world.stuck = True
    world.say(LOUD, LOUD)
    assert world.problems == ["Speech is held up"]


def test_takes_back_the_last_words(world: World) -> None:
    world.say(LOUD, LOUD)
    world.heard, world.field = "Scratch that.", Field(before="so hello there")
    world.say(LOUD, LOUD)
    assert world.erased == len("hello there") and len(world.wrote) == 1


@pytest.mark.parametrize("field", [Field(before="hello there!"), Field()])
def test_takes_nothing_back_when_the_text_changed(world: World, field: Field) -> None:
    world.say(LOUD, LOUD)
    world.heard, world.field = "Undo that.", field
    world.tick += 1
    world.say(LOUD, LOUD)
    assert world.erased == 0 and world.problems == ["Nothing to undo"]


def test_a_second_dictation_joins_the_first(world: World) -> None:
    world.field = Field()  # it does not say what is in the box
    world.say(LOUD, LOUD)
    world.say(LOUD, LOUD)
    world.tick += 1  # a key was pressed
    world.say(LOUD, LOUD)
    assert [text for text, *_ in world.wrote] == ["hello there", " hello there", "hello there"]


def test_sends_only_when_told_to_and_only_in_chats(world: World) -> None:
    world.heard = "That's crazy. I know. Press enter."
    world.say(LOUD, LOUD)
    world.front = NOTES
    world.say(LOUD, LOUD)
    assert world.wrote[0] == ("that's crazy. i know", 7, True)
    assert world.wrote[1][2] is False


def test_selected_text_gets_another_tone(world: World) -> None:
    world.heard, world.field = "Make it formal", Field(before="hey ", selected="idk maybe tmrw")
    world.say(LOUD, LOUD)
    assert world.wrote == [("I don't know maybe tomorrow.", 7, False)] and not world.erased
    world.heard, world.field = "Undo that", Field(before="hey I don't know maybe tomorrow.")
    world.say(LOUD, LOUD)
    assert world.wrote[1][0] == "idk maybe tmrw"


def test_a_tone_without_text_to_change(world: World) -> None:
    world.heard = "Make it formal."
    world.say(LOUD, LOUD)
    assert world.wrote[0][0] == "make it formal"  # an empty box: something to type
    world.field = Field(before="typed by hand")
    world.say(LOUD, LOUD)
    assert len(world.wrote) == 1 and world.problems == ["Nothing to change"]


def test_words_that_only_sound_like_a_tone_are_typed(world: World) -> None:
    world.say(LOUD, LOUD)
    world.heard, world.field = "Make it quick.", Field(before="hello there")
    world.say(LOUD, LOUD)
    assert world.wrote[1][0] == " make it quick"


@pytest.mark.parametrize("before", ["hello there ", "hello there\n", "I said xhello there"])
def test_only_erases_exactly_the_last_words(world: World, before: str) -> None:
    world.say(LOUD, LOUD)
    world.tick += 1
    world.heard, world.field = "Undo that.", Field(before=before)
    world.say(LOUD, LOUD)
    assert not world.erased and world.problems == ["Nothing to undo"]


def test_a_selection_that_could_not_be_replaced_is_not_typed_beside_it(world: World) -> None:
    world.heard, world.field = "Make it formal.", Field(before="", selected="idk maybe")
    world.accepts = 0
    world.say(LOUD, LOUD)
    world.heard, world.accepts, world.field = "Hello there.", 1000, Field(before="idk maybe")
    world.say(LOUD, LOUD)
    assert world.wrote[1][0] == " hello there"


def test_a_selection_too_long_to_read_is_left_alone(world: World) -> None:
    world.heard, world.field = "Make it formal.", Field(before="", selected="idk " * 600)
    world.say(LOUD, LOUD)
    assert not world.wrote and world.problems == ["Text not changed"]


def test_types_it_again(world: World) -> None:
    world.say(LOUD, LOUD)
    world.heard = "Type that again."
    world.say(LOUD, LOUD)
    assert [text for text, *_ in world.wrote] == ["hello there"] * 2


def test_a_short_form_asked_for_is_used_from_then_on(world: World) -> None:
    world.heard = "Abbreviate hello there as H T."
    world.say(LOUD, LOUD)
    assert not world.wrote
    assert world.store.load().shorts == {"hello there": "ht"}
    world.heard = "Hello there."
    world.say(LOUD, LOUD)
    assert world.wrote == [("ht", 7, False)]


def test_subject_lines_and_search_boxes_in_mail(world: World) -> None:
    world.front, world.heard = Front(5, "c:\\olk.exe", "Mail"), "Question about it."
    for name, typed in (("Subject", "Question about it"), ("Search", "Question about it")):
        world.field = Field(one_line=True, name=name, before="")
        world.say(LOUD, LOUD)
        assert world.wrote[-1][0] == typed


def test_closing_types_nothing_more(world: World) -> None:
    world.sounds = [LOUD] * 1000
    world.session.start()
    assert world.session.state == LISTENING
    world.session.close()
    assert not world.wrote and world.session.state == OFF


FORMAL, CASUAL = "Make it formal.", "Make it casual."


def test_the_last_words_get_another_tone_and_undo_brings_them_back(world: World) -> None:
    world.heard = "I'm going to be late."
    world.say(LOUD, LOUD)
    first = world.wrote[0][0]
    world.heard, world.field = FORMAL, Field(before=first)
    world.say(LOUD, LOUD)
    formal = world.wrote[1][0]
    assert world.erased == len(first) and formal == "I'm going to be late."
    world.heard, world.field = "Undo that.", Field(before=formal)
    world.say(LOUD, LOUD)
    assert world.erased == len(formal) and world.wrote[2][0] == first


def test_text_that_moved_meanwhile_is_left_alone(world: World) -> None:
    world.heard = "I'm late."
    world.say(LOUD, LOUD)
    first = world.wrote[0][0]
    world.heard = FORMAL
    before = [Field(before=first), Field(before=first), Field(before=f"{first}, and more")]
    world.focused = lambda: before.pop(0) if len(before) > 1 else before[0]  # type: ignore[method-assign]
    world.say(LOUD, LOUD)
    assert not world.erased and len(world.wrote) == 1
    assert world.problems == ["Text not changed"]


def test_what_was_half_erased_comes_back_with_the_next_tap(world: World) -> None:
    world.heard = "I'm late."
    world.say(LOUD, LOUD)
    first = world.wrote[0][0]
    world.heard, world.field, world.erases = FORMAL, Field(before=first), 3
    world.say(LOUD, LOUD)
    assert world.problems == ["Text not changed"]
    world.field, world.erases = Field(before=first[:-3]), 1000
    world.say(LOUD, LOUD)
    assert world.wrote[1][0] == first[-3:]
    world.heard, world.field = "Undo that.", Field(before=first)
    world.say(LOUD, LOUD)
    assert world.erased == len(first)


def test_a_half_typed_tone_is_finished_and_can_be_undone(world: World) -> None:
    world.heard = "I'm late."
    world.say(LOUD, LOUD)
    first = world.wrote[0][0]
    world.heard, world.field, world.accepts = FORMAL, Field(before=first), 4
    world.say(LOUD, LOUD)
    world.accepts, world.field = 1000, Field(before="I'm ")
    world.say(LOUD, LOUD)
    assert world.wrote[2][0] == "late."
    world.heard, world.field = "Undo that.", Field(before="I'm late.")
    world.say(LOUD, LOUD)
    assert world.erased == len("I'm late.") and world.wrote[3][0] == first


def test_a_program_can_be_switched_off(world: World) -> None:
    world.store.change(lambda now: replace(now, programs={"discord.exe": OFF_HERE}))
    world.say(LOUD)
    assert world.problems == ["Bawk is off here"] and not world.reads


def test_uses_the_chosen_microphone_and_style(world: World) -> None:
    chosen = {Category.PERSONAL: Style.FORMAL}
    world.store.change(lambda now: replace(now, microphone="USB mic", styles=chosen))
    world.say(LOUD, LOUD)
    assert world.asked_for == "USB mic" and world.wrote[0][0] == "Hello there."


def test_the_record_gets_what_was_typed(world: World) -> None:
    world.say(LOUD, LOUD)
    assert world.record == [("hello there", "discord.exe")]


def test_a_fix_by_hand_is_learned(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("bawk.session._LOOK_EVERY", 0.05)
    world = World(tmp_path, learning=True)
    world.looks = ["I flew the quad tomorrow"] * 2 + [""]
    world.heard = "I flew the quod tomorrow."
    world.say(LOUD)
    until = time.monotonic() + 5
    while not (now := world.store.load()).fixed_once:
        assert time.monotonic() < until
        time.sleep(0.01)
    assert now.fixed_once == {"quod": "quad"} and now.written_out == ("tmrw",)


def test_nothing_is_learned_from_another_box(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("bawk.session._LOOK_EVERY", 0.02)
    world = World(tmp_path, learning=True)
    world.looks = ["hello their"] * 9
    say_done = world.done

    def next_box(note: str) -> None:
        world.field = replace(EMPTY, key="2")  # without a name, as the first one
        say_done(note)

    world.done = next_box  # type: ignore[method-assign]
    world.say(LOUD)
    time.sleep(0.3)
    assert len(world.looks) == 9


def test_nothing_is_learned_when_that_is_off(world: World) -> None:
    world.looks = ["hello their"] * 9
    world.say(LOUD)
    assert len(world.looks) == 9


def test_ends_at_once_while_the_model_still_reads(world: World) -> None:
    held = threading.Event()

    def slow(samples: Samples) -> str:
        held.wait(20)
        return "Too late."

    world.read = slow  # type: ignore[method-assign]
    world.sounds = [LOUD, LOUD, world.session.stop]
    world.session.start()
    while world.session.state != WORKING:
        time.sleep(0.005)
    began = time.monotonic()
    world.session.cancel()
    world.wait()
    assert time.monotonic() - began < 1 and not world.wrote
    held.set()


def interrupted(world: World, heard: str) -> None:
    """Said in a chat, but another window came in front before any of it was typed."""
    world.heard, world.accepts = heard, 0
    world.say(LOUD, LOUD)
    world.accepts = 10_000


def test_kept_words_never_press_enter_outside_a_chat(world: World) -> None:
    interrupted(world, "Remove the old folder, press enter.")
    world.front = Front(11, "c:\\windowsterminal.exe", "Terminal")
    world.session.toggle()
    world.wait()
    text, window, messages = world.wrote[-1]
    assert text.lower().startswith("remove the old folder") and window == 11
    assert "enter" not in text and "\n" not in text and not messages


def test_kept_words_are_sent_in_a_chat(world: World) -> None:
    interrupted(world, "See you there, press enter.")
    world.session.toggle()
    world.wait()
    assert world.wrote[-1] == ("see you there", 7, True)


@pytest.mark.parametrize(
    ("front", "field"),
    [
        (Front(11, "c:\\windowsterminal.exe", "Terminal"), EMPTY),
        (NOTES, replace(EMPTY, one_line=True)),
    ],
)
def test_the_rest_has_no_new_lines_where_they_would_send_it(
    world: World, front: Front, field: Field
) -> None:
    world.heard, world.accepts = "First, new line second new line third.", 2
    world.say(LOUD, LOUD)
    assert "\n" in world.session._rest
    world.accepts, world.front, world.field = 10_000, front, field
    world.session.toggle()
    world.wait()
    assert "third" in world.wrote[-1][0] and "\n" not in world.wrote[-1][0]


def test_an_error_while_typing_never_types_it_twice(world: World) -> None:
    def broken() -> None:
        raise MemoryError

    world.on_letters = broken
    world.say(LOUD, LOUD)
    assert world.problems == ["Bawk failed"] and world.session.state == OFF
    world.on_letters = None
    world.heard = "Another day."
    world.say(LOUD, LOUD)
    assert [text for text, *_ in world.wrote] == ["another day"]


def test_no_memory_for_a_thread_never_leaves_it_listening(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    def full(_: threading.Thread) -> None:
        raise RuntimeError("can't start new thread")

    with monkeypatch.context() as patch:
        patch.setattr(threading.Thread, "start", full)
        world.session.start()
        assert world.session.state == OFF and world.problems == ["Bawk failed"]
    world.say(LOUD, LOUD)
    assert world.session.state == OFF and len(world.wrote) == 1
