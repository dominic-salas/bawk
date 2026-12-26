"""Undo in a text box that really changes: typing, the cursor, and what is highlighted."""

import time
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from test_session import LOUD, World

from bawk.field import Field
from bawk.text import rewrite


class Box(World):
    def __init__(self, folder: Path, learning: bool = False) -> None:
        super().__init__(folder, learning)
        self.content, self.start, self.end = "", 0, 0
        self.readable = True
        keyboard = self.session._keyboard
        keyboard.type = self.put  # type: ignore[method-assign]
        keyboard.erase = self.back  # type: ignore[method-assign]

    def put(self, text: str, window: int, *_: object) -> int:
        self.content = self.content[: self.start] + text + self.content[self.end :]
        self.start = self.end = self.start + len(text)
        self.tick += 1
        return len(text)

    def back(self, count: int, window: int, *_: object) -> int:
        if self.start != self.end:
            self.put("", window)
            count -= 1
        self.start -= count
        self.put("", window)
        return max(count, 1)

    def focused(self) -> Field:
        if not self.readable:
            return Field()
        return Field(
            before=self.content[: self.start],
            after=self.content[self.end :],
            selected=self.content[self.start : self.end],
            key="1",
        )

    def text(self, key: str = "") -> str | None:
        return self.content if self.readable else None

    def select(self, text: str) -> bool:
        at = self.content.rfind(text)
        if at >= 0:
            self.start, self.end = at, at + len(text)
        return at >= 0

    def click(self, text: str) -> None:
        """Puts the cursor behind this text."""
        self.start = self.end = self.content.index(text) + len(text)
        self.tick += 1

    def mark(self, text: str) -> None:
        assert self.select(text)
        self.tick += 1

    def speak(self, *said: str) -> str:
        for self.heard in said:
            self.say(LOUD, LOUD)
        return self.content


@pytest.fixture
def box(tmp_path: Path) -> Box:
    return Box(tmp_path)


@pytest.mark.parametrize("readable", [True, False])
def test_undo_again_and_again(box: Box, readable: bool) -> None:
    box.readable = readable
    assert box.speak("One thing.", "Another thing.", "A last thing.").count("thing") == 3
    assert box.speak("Undo.").count("thing") == 2
    assert box.speak("Undo.") == "one thing"
    assert box.speak("Undo that.") == ""
    box.speak("Undo.")
    assert box.problems == ["Nothing to undo"]


def test_one_tone_after_the_other_goes_back_in_the_same_steps(box: Box) -> None:
    first = box.speak("We lost the match.")
    formal = box.speak("Make it formal.")
    assert box.speak("Make it casual.") not in (first, formal)
    assert box.speak("Undo.") == formal
    assert box.speak("Undo.") == first
    assert box.speak("Undo.") == ""


def test_undo_of_an_earlier_text_that_is_highlighted(box: Box) -> None:
    box.speak("We lost the match.")
    formal = box.speak("Make it formal.")
    box.speak("See you at the field.")
    box.put(" by hand", 7)
    box.mark(formal)
    assert box.speak("Undo.") == "we lost the match see you at the field by hand"
    box.mark("we lost the match")
    assert box.speak("Undo.").strip() == "see you at the field by hand"


def test_highlighting_too_much_or_too_little_is_fine(box: Box) -> None:
    box.put("typed by hand ", 7)
    box.speak("We lost the match.")
    box.put(" and more", 7)
    box.start, box.end = 0, len(box.content)
    assert box.speak("Undo.") == "typed by hand and more"
    box.speak("We won the match.")
    box.mark("won the")
    assert "won" not in box.speak("Undo.")


def test_the_cursor_can_be_somewhere_else(box: Box) -> None:
    box.speak("We lost the match.")
    box.put(" lol ", 7)
    box.click("lost")
    assert box.speak("Undo.") == " lol "


def test_a_space_typed_behind_it_is_no_reason_to_refuse(box: Box) -> None:
    box.speak("Hello.")
    box.put(" ", 7)
    box.tick += 1
    assert box.speak("Undo.") == " "


def test_words_typed_by_hand_stay(box: Box) -> None:
    box.put("I read the book", 7)
    box.mark("the book")
    box.speak("Make it formal.")
    formal = box.content
    assert formal != "I read the book"
    assert box.speak("Undo.") == "I read the book"
    assert box.speak("Undo.") == "I read the book"
    box.mark("read the")
    assert box.speak("Undo.") == "I read the book"
    assert box.problems == ["Nothing to undo"] * 2


def test_the_same_words_typed_by_hand_stay(box: Box) -> None:
    box.speak("We lost the match.")
    box.put(", well, we lost the match by hand", 7)
    assert box.speak("Undo.") == "we lost the match, well, we lost the match by hand"
    box.content = "we lost the matches today"
    box.start = box.end = len(box.content)
    assert box.speak("Undo.") == "we lost the matches today"


def test_highlighted_words_that_bawk_typed_somewhere_else_stay(box: Box) -> None:
    box.speak("We lost the match.")
    box.put(" but they lost the ball", 7)
    box.mark("lost the")
    assert box.speak("Undo.") == "we lost the match but they lost the ball"


def test_undo_goes_through_sentences_typed_in_between(box: Box) -> None:
    box.speak("We lost the match.")
    box.put(" by hand ", 7)
    box.speak("See you at the field.")
    assert "field" not in box.speak("Undo.")
    assert box.speak("Undo.").split() == ["by", "hand"]
    assert box.speak("Undo.").split() == ["by", "hand"]


def test_a_changed_text_in_the_middle(box: Box) -> None:
    box.speak("Hello.")
    box.speak("Wonderful world.")
    box.speak("Today.")
    box.mark("wonderful world")
    assert box.speak("Make it formal.") == "hello Wonderful world. today"
    assert box.speak("Undo.") == "hello wonderful world today"
    assert box.speak("Undo.").split() == ["hello", "today"]
    assert box.speak("Undo.").split() == ["today"]


def test_a_text_with_other_words_put_in_is_not_erased_by_length(box: Box) -> None:
    long = "This is a long story about the race, the weather, the food and the people there. "
    typed = box.speak(long * 3)
    box.content = "My intro: " + typed[80:]
    box.start = box.end = len(box.content)
    box.tick += 1
    assert box.speak("Undo.").startswith("My intro: ")
    box.content, box.start, box.end = "", 0, 0
    box.put("Note", 7)
    box.speak("Hello big world.")
    box.content = "Note:hello big world"
    box.start = box.end = len(box.content)
    box.tick += 1
    assert box.speak("Undo.") in ("Note:", "Note:hello big world")


def test_the_same_short_words_in_another_window_stay(box: Box) -> None:
    box.speak("Sounds good.")
    box.front = replace(box.front, handle=99)
    box.content = "hand typed: sounds good friend"
    box.mark("sounds good")
    assert box.speak("Undo.") == "hand typed: sounds good friend"
    box.mark("typed: sounds good friend")
    assert box.speak("Undo.") == "hand typed: sounds good friend"


def test_words_highlighted_while_the_tone_is_changing_stay(
    box: Box, monkeypatch: pytest.MonkeyPatch
) -> None:
    box.speak("We lost the match.")
    box.put(" my note", 7)
    box.click("match")

    def slow(*asked: Any) -> str:
        box.mark(" my note")
        return rewrite(*asked)

    monkeypatch.setattr("bawk.session.rewrite", slow)
    assert box.speak("Make it formal.") == "we lost the match my note"


def test_the_rest_of_words_typed_by_hand_is_not_bawks(box: Box) -> None:
    box.put("I read the book", 7)
    box.mark("I read the book")
    box.speak("Make it formal.")
    whole = box.session._keyboard.type
    half = lambda text, window, *_: box.put(text[:7], window)  # noqa: E731
    box.session._keyboard.type = half  # type: ignore[method-assign]
    assert box.speak("Undo.") == "I read "
    box.session._keyboard.type = whole  # type: ignore[method-assign]
    assert box.speak("") == "I read the book"
    assert box.speak("Undo.") == "I read the book"


def test_a_short_text_is_not_taken_out_of_other_words(box: Box) -> None:
    box.speak("Okay.")
    box.content, box.start, box.end = "my book is okay but old", 23, 23
    box.tick += 1
    assert box.speak("Undo.") == "my book is okay but old"


def test_a_copied_text_that_is_still_highlighted_starts_from_the_spoken_words(box: Box) -> None:
    typed = box.speak("I don't know, maybe tomorrow.")
    box.mark(typed)
    assert box.speak("Make it formal.") == "I don't know, maybe tomorrow."


def test_undo_in_a_sentence_is_typed(box: Box) -> None:
    assert box.speak("Undo the last change please.") == "undo the last change please"


def test_what_was_sent_cannot_be_undone(box: Box) -> None:
    box.speak("See you at the field. Press enter.")
    box.content, box.start, box.end = "", 0, 0
    box.speak("Undo.")
    assert box.problems == ["Nothing to undo"]


def send_by_hand(box: Box) -> None:
    box.content, box.start, box.end = "", 0, 0
    box.tick += 1


@pytest.mark.parametrize("words", ["Okay.", "I am on my way home."])
def test_the_same_words_by_hand_in_the_next_message_stay(tmp_path: Path, words: str) -> None:
    box = Box(tmp_path, learning=True)
    typed = box.speak(words)
    send_by_hand(box)
    until = time.monotonic() + 5
    while not box.session._past._gone:
        assert time.monotonic() < until, "sending it was not noticed"
        time.sleep(0.01)
    box.put(f"told him {typed}", 7)
    box.tick += 1
    assert box.speak("Undo.") == f"told him {typed}"
    box.start, box.end = 0, len(box.content)
    assert box.speak("Undo.") == f"told him {typed}"


def test_a_box_that_is_empty_at_the_next_tap_was_sent(box: Box) -> None:
    typed = box.speak("Sounds good.")
    send_by_hand(box)
    box.speak("Hello big world.")
    box.put(f" {typed}", 7)
    box.mark(typed)
    assert box.speak("Undo.") == f"hello big world {typed}"
    box.mark("hello big world")
    assert box.speak("Undo.").strip() == typed


def test_the_hint_in_an_empty_box_is_no_text(box: Box, monkeypatch: pytest.MonkeyPatch) -> None:
    typed = box.speak("I am on my way home.")
    hint, seen = "Message #general", box.focused
    monkeypatch.setattr(box, "focused", lambda: replace(seen(), name=hint))
    box.content, box.start, box.end = hint, 0, 0
    box.tick += 1
    box.speak("Um.")
    box.content = ""
    box.put(f"told him {typed}", 7)
    box.tick += 1
    assert box.speak("Undo.") == f"told him {typed}"


def test_undo_in_a_chat_that_was_left_for_another(box: Box) -> None:
    draft = box.speak("We lost the match.")
    send_by_hand(box)
    box.speak("Hello big world.")
    box.content, box.start, box.end = draft, len(draft), len(draft)
    box.tick += 1
    box.speak("Hello again.")
    assert box.speak("Undo.") == draft
    assert box.speak("Undo.") == ""


def test_an_emoji_put_in_by_hand_stays(box: Box) -> None:
    box.speak("We lost the match today.")
    box.click("lost")
    box.put(" \U0001f602", 7)
    box.tick += 1
    whole = box.content
    assert box.speak("Undo.") == whole
    box.start, box.end = 0, len(whole)
    assert box.speak("Undo.") == whole


def test_highlighted_words_that_were_spoken_over_come_back(box: Box) -> None:
    box.put("bring the old keys please", 7)
    box.mark("old keys")
    assert "new ones" in box.speak("New ones.")
    assert box.speak("Undo.") == "bring the old keys please"
    assert box.speak("Undo.") == "bring the old keys please"


def test_two_the_same_that_took_the_place_of_other_words(box: Box) -> None:
    box.put("old text and", 7)
    box.mark("old text")
    box.speak("Sounds good.")
    box.start = box.end = len(box.content)
    whole = box.speak("Sounds good.")
    box.start, box.end = 0, len("sounds good")
    box.tick += 1
    assert box.speak("Undo.") == whole
