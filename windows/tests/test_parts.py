from collections.abc import Callable

import pytest
from PIL import Image

from bawk import learn
from bawk.bar import APPEAR, CLOSE, FAIL, HEIGHT, WIDTH, Bar, View
from bawk.field import secret_label
from bawk.keyboard import BACK, ENTER, NEW_LINE, Event, Keyboard, events_for, pieces
from bawk.panel import Panel
from bawk.room import Room
from bawk.rules.style import Category
from bawk.settings import Settings
from bawk.style.shorts import undone
from bawk.window import Front

CHROME = "\\device\\harddiskvolume3\\program files\\google\\chrome\\application\\chrome.exe"


@pytest.mark.parametrize(
    ("path", "title", "category"),
    [
        ("c:\\x\\discord.exe", "#general | Home - Discord", Category.PERSONAL),
        ("c:\\x\\olk.exe", "Mail", Category.EMAIL),
        (CHROME, "Inbox (3) - someone@gmail.com - Gmail - Google Chrome", Category.EMAIL),
        (CHROME, "Discord | #general | Home - Google Chrome", Category.PERSONAL),
        (CHROME, "(2) WhatsApp - Google Chrome", Category.PERSONAL),
        (CHROME, "Instagram • Messages - Google Chrome", Category.PERSONAL),
        (CHROME, "How to use Gmail filters - Google Chrome", Category.OTHER),
        (CHROME, "Claude - Google Chrome", Category.OTHER),
        ("c:\\x\\code.exe", "discord.py", Category.OTHER),
    ],
)
def test_the_kind_of_program(path: str, title: str, category: Category) -> None:
    assert Front(1, path, title).category({}) == category


@pytest.mark.parametrize(
    ("path", "game"),
    [
        ("d:\\steamapps\\common\\marvelrivals\\x\\marvel-win64-shipping.exe", True),
        ("d:\\steamapps\\common\\some new game\\game.exe", True),
        ("d:\\steamapps\\common\\wallpaper_engine\\wallpaper64.exe", False),
        ("c:\\riot games\\valorant\\live\\valorant-win64-shipping.exe", True),
        ("c:\\x\\.minecraft\\runtime\\bin\\javaw.exe", True),
        ("c:\\x\\roblox\\versions\\v1\\robloxstudiobeta.exe", False),
        ("c:\\x\\roblox\\versions\\v1\\robloxplayerbeta.exe", True),
        ("d:\\cod\\cod24-cod.exe", True),
        ("c:\\x\\discord.exe", False),
        ("", True),
    ],
)
def test_games_are_known_by_their_file(path: str, game: bool) -> None:
    assert Front(1, path).game == game


class Keys:
    def __init__(self, fronts: list[int] | None = None) -> None:
        self.sent: list[list[Event]] = []
        self.fronts = fronts or []

    def send(self, events: list[Event]) -> bool:
        self.sent.append(events)
        return True

    def front(self) -> int:
        return self.fronts.pop(0) if self.fronts else 1

    def keyboard(self, allowed: bool = True) -> Keyboard:
        return Keyboard(self.send, self.front, lambda: False, lambda _: allowed, lambda _: None)


def test_a_new_line_is_never_a_bare_enter() -> None:
    keys = Keys()
    assert keys.keyboard().type("a\nb", 1) == 3
    assert NEW_LINE in keys.sent and ENTER not in keys.sent


def test_each_line_is_sent_when_that_was_asked_for() -> None:
    keys = Keys()
    assert keys.keyboard().type("a\nb", 1, messages=True) == 3
    assert keys.sent == [events_for("a"), ENTER, events_for("b"), ENTER]


def test_typing_stops_when_another_window_comes_in_front() -> None:
    keys = Keys(fronts=[1, 2])
    assert keys.keyboard().type("x" * 40, 1) == 16
    keys = Keys(fronts=[1, 2])
    assert keys.keyboard().type("hi", 1, messages=True) == 2
    assert ENTER not in keys.sent
    assert Keys().keyboard(allowed=False).type("x", 1) == 0


def test_typing_and_erasing_stop_at_a_password_box() -> None:
    def answers(*given: bool) -> Callable[[], bool]:
        left = list(given)
        return lambda: left.pop(0) if left else False

    keys = Keys()
    assert keys.keyboard().type("x" * 40, 1, safe=answers(True, True)) == 32
    assert keys.keyboard().type("hi", 1, True, answers(True)) == 2 and ENTER not in keys.sent
    assert keys.keyboard().type("hi", 1, safe=answers(False)) == 0
    assert keys.keyboard().erase(40, 1, answers(True)) == 16


def test_a_window_that_comes_up_while_the_box_is_asked_about_gets_nothing() -> None:
    keys = Keys()

    def slow() -> bool:
        keys.fronts = [2]
        return True

    assert keys.keyboard().type("x" * 40, 1, safe=slow) == 0
    assert keys.keyboard().erase(40, 1, slow) == 0 and not keys.sent


def test_labels_that_ask_for_secrets() -> None:
    asks = (
        "PIN|passCode|PINInput|PINCode|OTPCode|CVVField|pin1|otp1|cvv2|verification-code"
        "|card-number|pin_entry|loginPassword|One-time code|6-digit code|Code|2FA|smsCode"
    )
    for label in asks.split("|"):
        assert secret_label(label), label
    other = "Message|Spin the wheel|Opinion|Search|Shipping address|Write some code|Postal code"
    for label in [*other.split("|"), "Phone number", "iPhone 15", "Pinterest", "address1", ""]:
        assert not secret_label(label), label


def test_erases_as_many_characters_as_were_typed() -> None:
    keys = Keys()
    assert keys.keyboard().erase(20, 1)
    assert sum(len(events) for events in keys.sent) == 20 * len(BACK)


def test_pieces_keep_every_character() -> None:
    text = "a" * 20 + "\n\nb😀"
    assert "".join(pieces(text)) == text
    assert len(events_for("😀")) == 4


COMMON = set(
    "their there today good flew the was and bear can can't is i'll i'm trying try mark to shop"
    " quad asked a problem you come sands".split()
)


def found(typed: str, now: str, mine: Settings | None = None) -> learn.Fixes:
    mine = mine or Settings()
    known = learn.Known(
        {word.lower(): word for word in mine.words},
        COMMON,
        lambda short, said: mine.shorts.get(said.lower()) == short or bool(undone(short, said)),
        mine.knows,
    )
    fixes = learn.fixes(typed, now, known)
    assert fixes is not None
    return fixes


def test_learns_names() -> None:
    mine = Settings(words={"Zanzibar": ()})
    assert found("we went to sands bar", "we went to zanzibar", mine).names == (
        ("sands bar", "Zanzibar"),
    )
    assert found("we like lake view now", "we like Lakeview now").names == (
        ("lake view", "Lakeview"),
    )
    assert found("Catherine is here", "Kathryn is here").names == (("Catherine", "Kathryn"),)
    assert found("ask Catherine", "ask Kathryn").names == (("Catherine", "Kathryn"),)
    assert not found("Catherine is here", "hi there Catherine is here").names


def test_text_around_a_name_is_no_part_of_it() -> None:
    assert found("Erik how are you", "Hi Eric how are you").names == (("Erik", "Eric"),)
    assert found("I met Erik", "I met Eric lol").names == (("Erik", "Eric"),)
    assert found("see you tomorrow", "see you tmr bro").shorts == (("tomorrow", "tmr"),)
    assert found("for your information", "yo fyi").shorts == (("for your information", "fyi"),)


@pytest.mark.parametrize(
    ("typed", "now"),
    [
        ("Their is a problem", "There is a problem"),
        ("Can you come", "Can't you come"),
        ("I'm trying to help", "I'll try to help"),
        ("we asked him", "we ask him"),
        ("he is older now", "he is old now"),
        ("I went to the shops then", "I went to shop then"),
        ("please mark it now", "please Marc it now"),
    ],
)
def test_other_wording_teaches_nothing(typed: str, now: str) -> None:
    assert found(typed, now) == learn.Fixes()


@pytest.mark.parametrize(
    ("typed", "now", "fix"),
    [
        ("see you tomorrow then", "see you tmr then", ("tomorrow", "tmr")),
        ("for your information it broke", "fyi it broke", ("for your information", "fyi")),
        ("for your information", "fyi", ("for your information", "fyi")),
        ("as soon as possible", "asap", ("as soon as possible", "asap")),
        ("500 megabits per second", "500 mbps", ("megabits per second", "mbps")),
    ],
)
def test_learns_short_forms(typed: str, now: str, fix: tuple[str, str]) -> None:
    assert found(typed, now).shorts == (fix,)


def test_learns_which_short_forms_are_not_wanted() -> None:
    fixed = found("see you tmrw then", "see you tomorrow then")
    assert fixed.lengthened == (("tmrw", "tomorrow"),)
    assert found("fyi", "for your information").lengthened == (("fyi", "for your information"),)
    assert found("send it asap thanks", "send it as soon as possible thanks").lengthened
    assert not found("see you tmrw then", "see you friday then").lengthened
    for short, said in (("gonna", "going to"), ("kinda", "kind of"), ("DM", "direct message")):
        assert found(f"yes {short} ok", f"yes {said} ok").lengthened == ((short, said),)
    mine = Settings(shorts={"project manager": "PM"})
    assert found("ask my PM ok", "ask my project manager ok", mine).lengthened


def test_learns_ordinary_words_only_when_they_are_never_used() -> None:
    assert found("i flew the quod today", "i flew the quad today").words == (("quod", "quad"),)
    assert not found("their was a bear", "there was a bear").words
    assert not found("the quod was good", "the plane was good").words
    assert learn.fixes("the quod was", "the quad was", learn.Known()) == learn.Fixes()


@pytest.mark.parametrize("now", ["the blue one is nice", "the red one is nice and more"])
def test_other_changes_teach_nothing(now: str) -> None:
    assert found("the red one is nice", now) == learn.Fixes()


@pytest.mark.parametrize("now", ["something else entirely", "", "ok"])
def test_another_text_is_not_a_fix(now: str) -> None:
    assert learn.fixes("the red one is nice", now, learn.Known()) is None


def seen(*looks: str) -> tuple[learn.Fix, ...]:
    watch = learn.Watch(lambda now: learn.fixes("see you tomorrow", now, learn.Known()))
    for now in looks:
        if not watch.see(now):
            break
    return watch.found.shorts


def test_a_fix_counts_once_it_stays() -> None:
    tmr = (("tomorrow", "tmr"),)
    assert seen("see you tomorrow", "see you tm", "see you tmr", "see you tmr", "") == tmr
    assert seen("see you tmr", "see you tmr", "ok", "ok", "ok so what") == tmr
    assert seen("see you tm", "") == ()  # sent before the last letter was seen
    assert seen("see you tmr", "see you tmr", "see you tomorrow", "see you tomorrow") == ()


@pytest.mark.parametrize("scale", [1.0, 1.5])
def test_the_bar_draws_in_every_state(scale: float) -> None:
    for state in ("listening", "working", "done", "note", "failed"):
        bar = Bar()
        bar.show(View(state, 5, "words " * 400, "chat"), 0)
        for now in (0.05, 0.1, 5):
            image = bar.picture(now, scale)
            assert image and image.size == (round(WIDTH * scale), round(HEIGHT * scale))


def still_picture(view: View) -> Image.Image:
    bar = Bar(animated=False)
    bar.show(view, 0)
    image = bar.picture(0)
    assert image
    return image


def test_the_bar_is_whole_and_still_soon_after_a_change() -> None:
    bar = Bar()
    bar.show(View("listening", 5, "", "chat"), 0)
    assert bar.moving(APPEAR / 2) and not bar.moving(APPEAR)
    still = bar.picture(APPEAR)
    assert still and still.tobytes() == still_picture(bar.view).tobytes()
    bar.show(View("failed", 0, "It did not work"), 5)
    assert bar.moving(5 + FAIL / 2) and not bar.moving(5.01 + FAIL)
    bar.show(View(), 9)
    assert bar.picture(9 + CLOSE / 2) and bar.moving(9 + CLOSE / 2)
    assert bar.picture(9.01 + CLOSE) is None and not bar.moving(9.01 + CLOSE)


def test_an_old_timer_does_not_hide_a_newer_message() -> None:
    panel = Panel()
    panel.note("Undone")
    panel.note("It did not work", problem=True)
    panel._hide()  # as if from the first timer
    assert panel._bar.view.state == "failed"
    panel.done()
    assert panel._bar.view.state == "failed"
    panel._stop_hiding()


def test_the_bar_without_animations() -> None:
    bar = Bar(animated=False)
    bar.show(View("working", 0, "hello"), 0)
    assert not bar.moving(0) and bar.picture(0)
    bar.show(View(), 1)
    assert bar.picture(1) is None


def test_only_new_words_are_scrambled() -> None:
    bar = Bar()
    bar.show(View("listening", 0, "hello"), 0)
    bar.show(View("listening", 0, "hello there"), 5)
    assert bar.text(5).startswith("hello ") and bar.text(5) != "hello there"
    assert bar.text(6) == "hello there"


def test_the_model_makes_room_when_memory_is_nearly_gone_and_does_not_come_and_go() -> None:
    gb, free, game, total = 1024**3, [0.0], [False], [16]
    room = Room(lambda: game[0], lambda: (total[0] * gb, int(free[0] * gb)))

    def looks(*amounts: float) -> list[bool]:
        found = []
        for free[0] in amounts:
            found.append(room.enough())
        return found

    assert looks(8, 0.5, 2, 0.5, 2) == [True] * 5  # a short peak
    assert looks(0.5, 0.4) == [True, False]
    assert looks(1.3, 2.5, 4, 2, 4) == [False] * 5  # its own share is no reason to come back
    assert looks(4) == [True]
    game[0] = True
    assert looks(8) == [False]
    game[0], total[0] = False, 4
    assert looks(3) == [False]
