"""What the person chose, what Bawk learned, and the record of what was typed."""

import json
import threading
from pathlib import Path

import pytest

from bawk import hotkey
from bawk.record import Record
from bawk.rules.style import Category, Style
from bawk.settings import Settings, Store, locked
from bawk.style.shorts import undone
from bawk.text import Place, write

CHAT = Place(Category.PERSONAL, Style.TEXTING)


def test_starts_without_any_file(tmp_path: Path) -> None:
    assert Store(tmp_path).load() == Settings()


def test_values_of_the_wrong_kind_are_left_out() -> None:
    read = Settings.read({"bar": "yes", "words": {"Zanzibar": "x"}, "learned": [1], "other": 1})
    assert read == Settings(words={"Zanzibar": ()}, learned=("1",))
    assert Settings.read({"styles": {"work": "sideways"}}).style_of(Category.WORK) is Style.FORMAL


def test_an_unreadable_file_is_set_aside(tmp_path: Path) -> None:
    (tmp_path / "settings.json").write_text('{"shorts": {"tomorrow"')
    store = Store(tmp_path)
    assert store.change(lambda now: now.with_word("Zanzibar")).words == {"Zanzibar": ()}
    assert (tmp_path / "settings.unreadable.json").read_text() == '{"shorts": {"tomorrow"'


def test_changes_at_the_same_time_are_all_kept(tmp_path: Path) -> None:
    def add(n: int) -> None:
        for m in range(10):
            Store(tmp_path).change(lambda now, m=m: now.with_word(f"Word{n}x{m}"))

    threads = [threading.Thread(target=add, args=(n,)) for n in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert len(Store(tmp_path).load().words) == 40


def test_a_file_in_use_is_never_taken_for_an_empty_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("bawk.settings._PATIENCE", 0.05)
    store, record = Store(tmp_path), Record(tmp_path)
    mine = store.change(lambda now: now.with_word("Zanzibar"))
    record.add("text", "notepad.exe")

    def held(*_: object, **__: object) -> str:
        raise PermissionError

    with monkeypatch.context() as context:
        context.setattr(Path, "read_text", held)
        assert store.load() == mine and record.all() == []
        with pytest.raises(OSError):
            store.change(lambda now: now.with_word("Oslo"))
        with pytest.raises(OSError):
            record.add("more", "notepad.exe")
    assert Store(tmp_path).load() == mine and len(record.all()) == 1


def test_waiting_for_the_other_process_ends(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("bawk.settings._PATIENCE", 0.05)
    with locked(tmp_path), pytest.raises(OSError):
        Store(tmp_path).change(lambda now: now)
    Store(tmp_path).change(lambda now: now)


def test_a_name_is_learned_the_second_time() -> None:
    once = Settings(words={"Zanzibar": ("sand bar",)}).fixed("sands bar", "Zanzibar", False)
    assert once.words == {"Zanzibar": ("sand bar",)}
    twice = once.fixed("sands bar", "Zanzibar", False)
    assert twice.words == {"Zanzibar": ("sand bar", "sands bar")} and not twice.fixed_once
    assert write("We flew to sands bar.", twice, Place()) == "We flew to Zanzibar."


def test_fixing_it_back_forgets_what_was_learned() -> None:
    mine = Settings()
    for _ in range(2):
        mine = mine.fixed("Catherine", "Kathryn", ordinary=False)
        mine = mine.fixed("quod", "quad", ordinary=True)
    assert mine.words == {"Kathryn": ("Catherine",)} and mine.misheard == {"quod": "quad"}
    assert write("Quod is fun.", mine, CHAT) == "quad is fun"
    assert write("Quod is fun.", mine, Place()) == "Quad is fun."
    assert mine.knows("catherine", "Kathryn") and mine.knows("quod", "quad")
    mine = mine.unlearned("catherine", "Kathryn").unlearned("quod", "quad")
    assert (mine.words, mine.misheard, mine.learned) == ({}, {}, ())


def test_a_word_the_person_entered_is_never_removed_by_learning() -> None:
    mine = Settings(words={"Kathryn": ("Catherine",)}).unlearned("Catherine", "Kathryn")
    assert mine.words == {"Kathryn": ()}


def test_a_short_form_written_out_is_given_up() -> None:
    said, built_in = "See you tomorrow.", undone("tmrw", "tomorrow")
    mine = Settings()
    assert write(said, mine, CHAT) == "see you tmrw"
    mine = mine.wrote_out("tmrw", "tomorrow", built_in)
    assert write(said, mine, CHAT) == "see you tmrw"
    mine = mine.wrote_out("tmrw", "tomorrow", built_in)
    assert write(said, mine, CHAT) == "see you tomorrow"
    mine = mine.with_short("tomorrow", "2moro", learned=True)
    assert write(said, mine, CHAT) == "see you 2moro"
    mine = mine.wrote_out("2moro", "tomorrow", [])
    assert not mine.shorts and mine.learned == ("off:tomorrow",)


def test_forgetting_all_keeps_what_the_person_entered() -> None:
    mine = Settings().with_word("Oslo", "as low").with_short("project manager", "PM")
    learned = mine.with_word("Kathryn", "Catherine", learned=True).with_short("yes", "ye", True)
    assert learned.learned == ("words:Kathryn", "shorts:yes")
    assert learned.forget_all() == mine


def test_forgetting_all_also_undoes_what_was_learned_about_the_persons_own() -> None:
    mine = Settings().with_word("Oslo", "as low")
    learned = mine.fixed("oz low", "Oslo", False).fixed("oz low", "Oslo", False)
    learned = learned.wrote_out("tmrw", "tomorrow", ["tomorrow"])
    learned = learned.wrote_out("tmrw", "tomorrow", ["tomorrow"])
    assert learned.words == {"Oslo": ("as low", "oz low")}
    assert learned.without_shorts == ("tomorrow",)
    assert learned.forget_all() == mine
    assert learned.unlearned("oz low", "Oslo").learned == ("off:tomorrow",)
    own = learned.with_word("Oslo", "oz low")  # now the person said so too
    assert own.forget_all().words == {"Oslo": ("as low", "oz low")}


def test_erasing_leaves_no_copies(tmp_path: Path) -> None:
    (tmp_path / "settings.json").write_text("{broken")
    store = Store(tmp_path)
    store.change(lambda now: now.with_word("Zanzibar", learned=True))
    (tmp_path / "names.txt").write_text("Zanzibar")
    store.change(Settings.forget_all)
    store.forget_unreadable()
    assert {p.name for p in tmp_path.iterdir()} == {"settings.json", "lock"}
    assert "Zanzibar" not in (tmp_path / "settings.json").read_text()


def test_the_record_is_short_and_can_be_erased(tmp_path: Path) -> None:
    record = Record(tmp_path)
    for n in range(3):
        record.add(f"text {n}", "notepad.exe")
    newest, middle, _ = record.all()
    assert newest["text"] == "text 2"
    record.remove(middle["id"])
    assert [entry["text"] for entry in record.all()] == ["text 2", "text 0"]
    record.clear()
    assert record.all() == [] and "text" not in json.dumps([p.name for p in tmp_path.iterdir()])


@pytest.mark.parametrize(
    ("keys", "means"),
    [
        ("ctrl+alt+b", (3, 0x42)),
        ("Win + F9", (8, 0x78)),
        ("f9", (0, 0x78)),
        ("ctrl+space", (2, 0x20)),
        ("b", None),
        ("shift+b", None),
        ("ctrl+oops", None),
        ("", None),
    ],
)
def test_shortcuts(keys: str, means: tuple[int, int] | None) -> None:
    assert hotkey.parse(keys) == means
