"""What the person chose and what Bawk learned from them, in one file on this PC.

The program and its window are separate processes that both change the file, so every change is
made on what is in it at that moment, under a lock."""

import json
import logging
import os
import time
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager, suppress
from dataclasses import asdict, dataclass, field, fields, replace
from pathlib import Path
from typing import Any

from bawk.rules.style import Category, Style
from bawk.rules.words import Snippet, Term

log = logging.getLogger("bawk")

STYLES: dict[Category, tuple[Style, ...]] = {  # the first is the usual one
    Category.PERSONAL: (Style.CASUAL, Style.TEXTING, Style.VERY_CASUAL, Style.FORMAL),
    Category.WORK: (Style.FORMAL, Style.CASUAL, Style.EXCITED),
    Category.EMAIL: (Style.FORMAL, Style.CASUAL, Style.EXCITED),
    Category.OTHER: (Style.FORMAL, Style.CASUAL, Style.EXCITED),
}
NAMES = "names.txt"  # the words again, for the speech model; speech.py writes it
_PATIENCE = 1.0  # seconds to wait for a file that something else holds, such as a virus scanner


@dataclass(frozen=True)
class Settings:
    set_up: bool = False  # the first-use steps were finished
    hotkey: str = "ctrl+alt+b"
    microphone: str = ""  # a name; empty for the one Windows uses
    bar: bool = True
    preview: bool = True  # the words in the bar while they are spoken
    stay_ready: bool = False  # keeps the speech model in memory while there is room
    animations: bool = True
    learn: bool = True
    keep_history: bool = True
    off_in_games: bool = True
    spelling: str = "american"
    theme: str = "dark"  # or light, or system
    styles: Mapping[str, str] = field(default_factory=dict)  # by category
    programs: Mapping[str, str] = field(default_factory=dict)  # a category or "off", by file name
    words: Mapping[str, tuple[str, ...]] = field(default_factory=dict)  # and what they sound like
    snippets: Mapping[str, str] = field(default_factory=dict)  # by what is said
    shorts: Mapping[str, str] = field(default_factory=dict)
    without_shorts: tuple[str, ...] = ()  # built-in ones that are off, by what is said
    very_short: bool = False  # "u" and "ppl" too
    misheard: Mapping[str, str] = field(default_factory=dict)  # ordinary words, in small letters
    # Which of the above Bawk added by itself: "words:Kathryn", "shorts:tomorrow",
    # "misheard:quod", "off:tomorrow" for a built-in short form, and "sound:Kathryn=catherine"
    # for what a word of the person's own sounds like.
    learned: tuple[str, ...] = ()
    fixed_once: Mapping[str, str] = field(default_factory=dict)
    written_out: tuple[str, ...] = ()  # short forms that were written out once

    @classmethod
    def read(cls, data: Mapping[str, Any]) -> "Settings":
        """Values of another kind than expected are left out, and so are unknown ones."""
        usual = cls()
        known: dict[str, Any] = {}
        for f in fields(cls):
            value, default = data.get(f.name), getattr(usual, f.name)
            if isinstance(default, tuple) and isinstance(value, list):
                known[f.name] = tuple(str(v) for v in value)
            elif f.name == "words" and isinstance(value, dict):
                known[f.name] = {
                    str(w): tuple(map(str, heard)) if isinstance(heard, list) else ()
                    for w, heard in value.items()
                }
            elif isinstance(default, dict) and isinstance(value, dict):
                known[f.name] = {str(k): str(v) for k, v in value.items()}
            elif type(value) is type(default):
                known[f.name] = value
        return cls(**known)

    def style_of(self, category: Category) -> Style:
        allowed = STYLES[category]
        return next((s for s in allowed if s == self.styles.get(category)), allowed[0])

    @property
    def terms(self) -> tuple[Term, ...]:
        return tuple(Term(word, tuple(heard)) for word, heard in self.words.items())

    @property
    def saved_texts(self) -> tuple[Snippet, ...]:
        return tuple(Snippet(cue, text) for cue, text in self.snippets.items())

    # ---- what is learned ----

    def with_word(self, word: str, heard: str = "", learned: bool = False) -> "Settings":
        there = self.words.get(word, ())
        sounds = [s for s in there if s.lower() != heard.lower()]
        new = len(sounds) == len(there)
        if heard and heard.lower() != word.lower():
            sounds.append(heard)
        now = replace(self, words={**self.words, word: tuple(sounds)})
        if not learned:  # the person's own from now on
            return now._own(f"words:{word}")._own(_sound(word, heard))
        if word not in self.words:
            return now._marked(f"words:{word}")
        return now._marked(_sound(word, heard)) if new else now

    def with_short(self, said: str, short: str, learned: bool = False) -> "Settings":
        said = said.lower()
        now = replace(self, shorts={**self.shorts, said: short})
        if not learned:
            return now._own(f"shorts:{said}")
        return now if said in self.shorts else now._marked(f"shorts:{said}")

    def fixed(self, heard: str, meant: str, ordinary: bool) -> "Settings":
        """Learned the second time it is fixed the same way."""
        if self.fixed_once.get(heard.lower()) != meant:
            once = [*self.fixed_once.items()][-50:]
            return replace(self, fixed_once={**dict(once), heard.lower(): meant})
        rest = {h: m for h, m in self.fixed_once.items() if h != heard.lower()}
        now = replace(self, fixed_once=rest)
        if not ordinary:
            return now.with_word(meant, heard, learned=True)
        small = heard.lower()
        changed = replace(now, misheard={**now.misheard, small: meant.lower()})
        return changed._marked(f"misheard:{small}")

    def unlearned(self, heard: str, meant: str) -> "Settings":
        """The person put back what was heard."""
        words = dict(self.words)
        for word in [word for word in words if word.lower() == meant.lower()]:
            words[word] = tuple(s for s in words[word] if s.lower() != heard.lower())
            if not words[word] and f"words:{word}" in self.learned:
                del words[word]
        misheard = {
            h: m for h, m in self.misheard.items() if (h, m) != (heard.lower(), meant.lower())
        }
        return replace(self, words=words, misheard=misheard).tidy()

    def wrote_out(self, short: str, said: str, built_in: list[str]) -> "Settings":
        """A short form was typed over in full. One that was learned is forgotten at once, and a
        built-in one is switched off the second time."""
        if self.shorts.get(said.lower(), "").lower() == short.lower():
            shorts = {s: w for s, w in self.shorts.items() if s != said.lower()}
            return replace(self, shorts=shorts).tidy()
        if short.lower() not in self.written_out:
            return replace(self, written_out=(*self.written_out, short.lower())[-50:])
        now = replace(
            self,
            written_out=tuple(s for s in self.written_out if s != short.lower()),
            without_shorts=tuple(dict.fromkeys((*self.without_shorts, *built_in))),
        )
        for off in built_in:
            now = now if off in self.without_shorts else now._marked(f"off:{off}")
        return now

    def knows(self, heard: str, meant: str) -> bool:
        """`heard` is written as `meant` because of something in here."""
        return self.misheard.get(heard.lower()) == meant.lower() or any(
            word.lower() == meant.lower() and heard.lower() in map(str.lower, sounds)
            for word, sounds in self.words.items()
        )

    def forget_all(self) -> "Settings":
        """Everything Bawk picked up by itself. What the person entered stays."""

        def own(kind: str, values: Mapping[str, Any]) -> dict[str, Any]:
            return {k: v for k, v in values.items() if f"{kind}:{k}" not in self.learned}

        words = {
            word: tuple(s for s in sounds if _sound(word, s) not in self.learned)
            for word, sounds in own("words", self.words).items()
        }
        return replace(
            self,
            words=words,
            shorts=own("shorts", self.shorts),
            without_shorts=tuple(s for s in self.without_shorts if f"off:{s}" not in self.learned),
            misheard={},
            learned=(),
            fixed_once={},
            written_out=(),
        )

    def _marked(self, name: str) -> "Settings":
        return replace(self._own(name), learned=(*self._own(name).learned, name))

    def _own(self, name: str) -> "Settings":
        return replace(self, learned=tuple(n for n in self.learned if n != name))

    def tidy(self) -> "Settings":
        kinds = {"words": self.words, "shorts": self.shorts, "misheard": self.misheard}
        there = {f"{kind}:{key}" for kind, values in kinds.items() for key in values}
        there |= {_sound(word, s) for word, sounds in self.words.items() for s in sounds}
        there |= {f"off:{s}" for s in self.without_shorts}
        return replace(self, learned=tuple(n for n in self.learned if n in there))


def _sound(word: str, heard: str) -> str:
    return f"sound:{word}={heard.lower()}"


class Store:
    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self._file = folder / "settings.json"
        self._unreadable = folder / "settings.unreadable.json"
        self._last = Settings()

    def load(self) -> Settings:
        """While something else holds the file, what was in it before."""
        try:
            self._last = self._read()
        except OSError as error:
            log.warning("settings not read: %s", type(error).__name__)
        return self._last

    def _read(self) -> Settings:
        data = read_json(self._file)
        return Settings.read(data if isinstance(data, dict) else {})

    def change(self, change: Callable[[Settings], Settings]) -> Settings:
        """When the file holds something else, it is set aside first and never written over.
        Raises OSError, and changes nothing, when it can't be read or written now."""
        with locked(self.folder):
            if self._file.exists() and not isinstance(read_json(self._file), dict):
                os.replace(self._file, self._unreadable)
            before = self._read()
            self._last = change(before)
            write_json(self._file, asdict(self._last))
            if self._last.words != before.words:  # written again when the model needs it
                with suppress(OSError):
                    (self.folder / NAMES).unlink(missing_ok=True)
            return self._last

    def forget_unreadable(self) -> None:
        """What was set aside, too."""
        self._unreadable.unlink(missing_ok=True)


def read_json(file: Path) -> Any:
    """None when there is no such file, or it holds something else. Raises OSError when it is
    there and can't be read, so that nobody takes it for an empty one."""
    until = time.monotonic() + _PATIENCE
    while True:
        try:
            return json.loads(file.read_text(encoding="utf-8-sig"))
        except FileNotFoundError:
            return None
        except ValueError as error:
            log.warning("%s not readable: %s", file.name, type(error).__name__)
            return None
        except PermissionError:  # the other process is just putting a new one in its place
            if time.monotonic() > until:
                raise
            time.sleep(0.02)


def write_json(file: Path, data: Any) -> None:
    """All of it or nothing, so that a crash never leaves half a file."""
    file.parent.mkdir(parents=True, exist_ok=True)
    draft = file.with_suffix(f".{os.getpid()}.new")
    draft.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    until = time.monotonic() + _PATIENCE
    while True:
        try:
            os.replace(draft, file)
            return
        except PermissionError:  # it is being read
            if time.monotonic() > until:
                draft.unlink(missing_ok=True)
                raise
            time.sleep(0.02)


@contextmanager
def locked(folder: Path) -> Iterator[None]:
    """Windows itself lets go of it when a program ends halfway. Raises OSError when it stays
    taken, or when the folder can't be written to."""
    import msvcrt

    folder.mkdir(parents=True, exist_ok=True)
    until = time.monotonic() + 3 * _PATIENCE
    lock = os.open(folder / "lock", os.O_CREAT | os.O_RDWR)
    try:
        while True:
            try:
                msvcrt.locking(lock, msvcrt.LK_NBLCK, 1)
                break
            except OSError:
                if time.monotonic() > until:
                    raise
                time.sleep(0.01)
        try:
            yield
        finally:
            os.lseek(lock, 0, os.SEEK_SET)
            msvcrt.locking(lock, msvcrt.LK_UNLCK, 1)
    finally:
        os.close(lock)
