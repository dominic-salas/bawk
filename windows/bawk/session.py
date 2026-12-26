"""A tap starts listening, the next one types what was said into the window in front.
Sound is never saved, and no words are logged."""

import logging
import re
import threading
import time
from collections.abc import Callable, Iterator
from concurrent.futures import Future, ThreadPoolExecutor, wait
from dataclasses import replace
from itertools import islice
from typing import Protocol

import numpy as np

from bawk import learn, sound
from bawk.field import LONGEST_SELECTED, UNKNOWN, Field
from bawk.history import History, Typed
from bawk.rules.style import Category, Style
from bawk.settings import Settings, Store
from bawk.sound import CHUNK, RATE, Microphone, Samples
from bawk.speech import SpeechStuck
from bawk.style.shorts import requested, undone
from bawk.text import Place, around, rewrite, write
from bawk.window import OFF_HERE, Front

log = logging.getLogger("bawk")

_AWAY = replace(UNKNOWN)  # another window came in front while its program was asked
OFF, LISTENING, WORKING = "off", "listening", "working"
_LONGEST = 300.0  # seconds of listening
_NOTHING_SAID = 45.0  # seconds of quiet after which it stops by itself
_DEAD_MIC = 20.0  # seconds of no sound at all; a good microphone is this quiet before a word
_SPEAKING = 2  # level that counts as someone talking
_PAUSE = 0.35  # seconds; the words so far are read here, so they are ready at the second tap
_LONG_ENOUGH = 12 * RATE  # a piece this long ends at a pause and is not read again
_UNLOAD_AFTER = 600.0  # seconds
_LOOKED_FOR, _SETTLES = 8, 0.05  # texts; seconds a program takes to show a selection
_KEEP = 600.0  # seconds; later, a tap means new words and not these
_LEVEL_EVERY = 0.1
_DESCRIBED = 0.25  # seconds a program has to say what box it is before the microphone goes on
_WATCH, _LOOK_EVERY = 45.0, 0.3  # seconds after typing in which a fix by hand is noticed
_LOOKING = 20  # times as long between looks as one takes, so it stays a twentieth of the time

_UNDO = re.compile(r"undo(?: that| it)?(?: please)?|scratch that")
_AGAIN = re.compile(r"(?:type|paste|write) (?:that|it) again")
_RESTYLE = re.compile(r"(?:make|write) (?:it|this|that) (?:more )?(formal|professional|casual)")
_SENT = re.compile(r"[\s.,;!?]*\b(?:and )?(?:press|hit) (?:enter|send)[\s.!]*$", re.IGNORECASE)
_CHATS = (Category.PERSONAL, Category.WORK)
_SEARCH = re.compile(r"search|find|address|url|filter|^to\b|recipient", re.IGNORECASE)


class Recorder(Protocol):
    def start(self) -> None: ...
    def read(self, wait: float) -> Samples: ...
    def stop(self) -> None: ...


class Reader(Protocol):
    @property
    def installed(self) -> bool: ...
    def know(self, names: set[str]) -> None: ...
    def load(self) -> None: ...
    def unload(self) -> None: ...
    def close(self) -> None: ...
    def read(self, samples: Samples) -> str: ...


class Typist(Protocol):
    def type(self, text: str, window: int, messages: bool, safe: Callable[[], bool]) -> int: ...
    def erase(self, count: int, window: int, safe: Callable[[], bool]) -> int: ...


class Screen(Protocol):
    def focused(self) -> Field: ...
    def secret(self) -> bool | None: ...
    def text(self, key: str = "") -> str | None: ...
    def select(self, text: str) -> bool: ...


class Listener(Protocol):
    """Who is told what happens. Called from several threads."""

    def state(self, state: str, level: int) -> None: ...  # listening again once sound comes in
    def words(self, text: str) -> None: ...  # for the person's screen only
    def typed(self, text: str, front: Front) -> None: ...
    def done(self, note: str) -> None: ...
    def failed(self, title: str, why: str) -> None: ...


class Session:
    """toggle() and the rest are called from one thread at a time and return at once."""

    def __init__(
        self,
        store: Store,
        speech: Reader,
        fields: Screen,
        keyboard: Typist,
        listener: Listener,
        front: Callable[[], Front],
        muted: Callable[[], bool],
        last_input: Callable[[], int],
        escape: Callable[[], bool] = lambda: False,
        recorder: Callable[[str], Recorder] = Microphone,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._store, self._speech, self._fields = store, speech, fields
        self._keyboard, self._listener, self._front = keyboard, listener, front
        self._muted, self._last_input, self._escape = muted, last_input, escape
        self._recorder, self._clock = recorder, clock
        self._mine = Settings()
        self._state = OFF
        self._changing = threading.RLock()  # so that a tap never lands halfway through a change
        self._raw = ""  # what the model heard, until some of it is typed
        self._rest = ""  # what is left to type when only a part went in
        self._for_chat = False  # they were said in a chat
        self._kept_at = 0.0
        self._past = History()
        self._half: Typed | None = None  # what is on the screen of words that go on in _rest
        self._again = ""
        self._warned = 0  # the window that did not say what box it is, when that was told
        self._unseen = False  # and the person started again to type there all the same
        self._finish = threading.Event()
        self._cancelled = self._closing = False
        self._thread: threading.Thread | None = None
        self._unloading: threading.Timer | None = None

    @property
    def state(self) -> str:
        return self._state

    def toggle(self) -> None:
        with self._changing:
            if self._state == LISTENING:
                self.stop()
            else:
                self.start()

    def start(self) -> None:
        with self._changing:
            self._start()

    def _start(self) -> None:
        if self._state != OFF or self._closing:
            return
        front = self._front()
        self._mine = self._store.load()
        if front.game:
            self._listener.failed("Not in a game", "Bawk works in any other window")
        elif self._mine.programs.get(front.program) == OFF_HERE:
            self._listener.failed("Bawk is off here", "You turned it off for this program")
        elif (self._raw or self._rest) and self._clock() - self._kept_at < _KEEP:
            self._begin(self._type_kept, WORKING)
        elif not self._speech.installed:
            self._listener.failed("Bawk can't start", "Open Bawk to download speech")
        elif self._muted():
            self._listener.failed("Your mic is muted", "Unmute it, then try again")
        else:
            self._raw = self._rest = ""
            self._warned = 0
            self._begin(self._listen, LISTENING)

    def stop(self) -> None:
        """Enough was said: type it."""
        if self._state == LISTENING:
            self._finish.set()

    def cancel(self) -> None:
        """Forgets what was said. Words already being typed stay."""
        with self._changing:
            self._raw = self._rest = ""
            if self._state != OFF:
                self._cancelled = True
                self._finish.set()

    def close(self) -> None:
        self._closing = self._cancelled = True
        self._finish.set()
        self._speech.close()
        if self._thread:
            self._thread.join(3)
        if self._unloading:
            self._unloading.cancel()

    def _begin(self, work: Callable[[], None], state: str) -> None:
        if self._unloading:
            self._unloading.cancel()
        self._finish.clear()
        self._cancelled = self._closing
        self._say(state)

        def run() -> None:
            try:
                work()
            except SpeechStuck:
                log.warning("the speech program gave no answer")
                self._listener.failed("Speech is held up", "Another job has paused it")
            except Exception as error:  # type only: a message could carry words
                log.error("failed: %s", type(error).__name__)
                if not self._closing:
                    self._listener.failed("Bawk failed", "Start again")
            finally:
                try:
                    unloading = threading.Timer(_UNLOAD_AFTER, self._idle)
                    unloading.daemon = True
                    unloading.start()
                    self._unloading = unloading
                except (RuntimeError, MemoryError):
                    log.warning("no timer: out of memory")
                finally:
                    self._say(OFF)  # last: from here on the next tap can begin

        self._thread = threading.Thread(target=run, name="session", daemon=True)
        try:
            self._thread.start()
        except (RuntimeError, MemoryError):
            self._thread = None
            self._say(OFF)
            self._listener.failed("Bawk failed", "The PC is out of memory")

    def _idle(self) -> None:
        with self._changing:
            if self._state == OFF:
                self._raw = self._rest = ""  # nobody came back for them
                self._speech.unload()

    def _say(self, state: str, level: int = 0) -> None:
        with self._changing:
            self._state = state
            self._listener.state(state, level)

    # ---- listening ----

    def _listen(self) -> None:
        reading, asking = ThreadPoolExecutor(1, "speech"), ThreadPoolExecutor(1, "ask")
        try:
            self._hear(reading, asking.submit(self._fields.focused))
        finally:  # without waiting for what nobody needs any more
            reading.shutdown(wait=False, cancel_futures=True)
            asking.shutdown(wait=False, cancel_futures=True)

    def _hear(self, reading: ThreadPoolExecutor, where: Future[Field]) -> None:
        if wait([where], _DESCRIBED).done and where.result().password:
            self._listener.failed("Not in a password box", "Nor in one for a PIN or a code")
            return
        recorder = self._recorder(self._mine.microphone)
        try:
            recorder.start()
        except Exception as error:
            log.warning("microphone not opened: %s", type(error).__name__)
            self._listener.failed("No microphone", "Plug one in, or pick another one")
            return
        reading.submit(self._prepare)  # while the first words are spoken
        taken = _Taken(reading, self._speech, self._show)
        try:
            self._record(recorder, taken, where)
        finally:
            recorder.stop()
        if self._cancelled:
            return
        front = self._front()  # the words belong here, whatever comes up meanwhile
        self._say(WORKING)
        taken.add(recorder.read(0.01))
        if not taken.heard:
            self._listener.failed("The mic is silent", "Check which one is used in Settings")
            return
        words = taken.words(lambda: self._cancelled)
        if self._cancelled:
            return
        if not words:
            self._listener.failed("Heard no words", "Nothing was typed")
            return
        # Asked only now: the cursor may have gone to a password box meanwhile.
        began, field = where.result(), self._field(front)
        if began.password or (field.password and not began.known):  # they may be a password
            self._listener.failed("Not in a password box", "Nothing was kept")
            return
        self._raw, self._kept_at = words, self._clock()
        self._for_chat = front.category(self._mine.programs) in _CHATS
        self._type(front, field)

    def _show(self, words: str) -> None:
        if not self._cancelled:
            self._listener.words(words)

    def _prepare(self) -> None:
        self._speech.know(set(self._mine.words))
        self._speech.load()

    def _field(self, front: Front) -> Field:
        if front.game:
            return UNKNOWN
        field = self._fields.focused()
        if not field.known:  # some programs only answer the second time
            field = self._fields.focused()
        return field if self._front().handle == front.handle else _AWAY

    def _safe(self) -> bool:
        """Whether the next letters may go where the cursor is now."""
        secret = self._fields.secret()
        if secret is None:
            secret = self._fields.secret()
        # A program that stays silent is typed into when the person started again for it.
        return secret is False or (secret is None and self._unseen)

    def _write(self, text: str, front: Front, messages: bool = False) -> int:
        return self._keyboard.type(text, front.handle, messages, self._safe)

    def _back(self, count: int, front: Front) -> int:
        return self._keyboard.erase(count, front.handle, self._safe)

    def _record(self, recorder: Recorder, taken: "_Taken", where: Future[Field]) -> None:
        began = spoke = self._clock()
        while not self._finish.is_set():
            new = recorder.read(_LEVEL_EVERY)
            level = taken.add(new)
            now = self._clock()
            if level >= _SPEAKING:
                spoke = now
            if self._escape():
                self._cancelled = True
            if where.done() and where.result().password:
                self._cancelled = True
                self._listener.failed("Not in a password box", "Nothing was kept")
            if self._cancelled or now - began > _LONGEST or now - spoke > _NOTHING_SAID:
                return
            if not taken.heard and now - began > _DEAD_MIC:
                return
            if now - spoke >= _PAUSE:
                taken.read_ahead()
            if new.size and not self._finish.is_set():
                self._say(LISTENING, level)

    # ---- typing ----

    def _type_kept(self) -> None:
        front = self._front()
        self._type(front, self._field(front))

    def _type(self, front: Front, field: Field) -> None:
        if self._cancelled:
            return
        if front.game:
            self._listener.failed("Your words are kept", "Start again outside the game")
            return
        if self._mine.programs.get(front.program) == OFF_HERE:
            self._listener.failed("Bawk is off here", "Your words are kept")
            return
        if field.password:
            self._listener.failed("Not in a password box", "Your words are kept")
            return
        if field is _AWAY or (not field.known and self._warned != front.handle):
            # It may be a password box, so typing there takes a second go of the person's own.
            self._warned = 0 if field is _AWAY else front.handle
            self._listener.failed("Your words are kept", "Click where they go, start again")
            return
        self._warned, self._unseen = 0, not field.known
        if field.before is None:
            empty = False
        else:
            empty = _is_empty(field.before + field.selected + field.after, field)
        if empty and not self._untouched(front):
            self._past.left(front.handle)
        said = self._raw.strip().rstrip(".!?,").lower()
        if _UNDO.fullmatch(said):
            self._raw = ""
            self._undo(front, field)
            return
        if short := requested(self._raw):
            self._raw = ""
            self._store.change(lambda now: now.with_short(*short))
            self._listener.done(f"{short[1]} learned")
            return
        if not self._rest and (tone := _asked(said)) and self._restyle(tone, front, field):
            return
        place = self._place(front, field)
        messages, raw = False, self._raw
        half = self._half if self._rest else None
        if half and not self._is_here(half, front) and self._at_cursor(front, field) is not half:
            half = None  # the rest goes somewhere else
        follows = self._untouched(front)
        goes_on = bool(self._rest)
        if goes_on or _AGAIN.fullmatch(said):
            text, raw = self._rest or self._again, ""
            if place.one_line:  # a new line could run a command or send a form
                text = " ".join(text.split("\n"))
        else:
            chat = place.category in _CHATS
            # Words kept from a chat can end up elsewhere, and then nothing is sent.
            if (chat or self._for_chat) and _SENT.search(raw):
                raw, messages = _SENT.sub("", raw), chat
            text = write(raw, self._mine, place)
        if not text and not messages:  # only "um", or all of it was taken back while speaking
            self._raw = ""
            self._listener.done("")
            return
        try:
            typed = self._write(text, front, messages)
        except Exception:
            # Nobody knows how much went in, so the next tap must not type it a second time.
            self._raw, self._rest, self._again = "", "", text
            raise
        if typed or goes_on:
            self._rest = text[typed:]
        if typed or not text:
            self._raw, self._again = "", text
            self._listener.typed(text[:typed], front)
            tick = self._last_input()
            if messages:
                self._past.sent(front.handle)  # so no longer there to change
            else:
                over = field.selected
                was = None
                if over.strip() and len(over) <= LONGEST_SELECTED and not front.terminal:
                    was = Typed(over, front.handle, own=False)  # comes back with undo
                new = Typed(text[:typed], front.handle, tick, raw, was, follows)
                if half:
                    new = replace(half, text=half.text + new.text, window=new.window, tick=tick)
                self._half = new
                self._past.swap(half, new)
        if typed < len(text):
            self._listener.failed(
                *(
                    ("Not all typed", "Start again for the rest")
                    if typed
                    else ("Your words are kept", "Click where they go, start again")
                )
            )
            return
        self._listener.done("")
        if not messages:
            self._keep_looking(text, front, field, place)

    def _place(self, front: Front, field: Field) -> Place:
        category = front.category(self._mine.programs)
        style, title = self._mine.style_of(category), False
        if field.one_line and (_SEARCH.search(field.name) or category is Category.EMAIL):
            title = True
            if "subject" not in field.name.lower():
                category, style = Category.OTHER, Style.CASUAL
        before = field.before
        if before is None and self._untouched(front):
            assert self._past.last
            before = self._past.last.text  # the program does not say, but nothing came after it
        return Place(
            category,
            style,
            before,
            field.after,
            one_line=field.one_line or front.terminal,
            title=title,
            names=f"{front.title} {field.before or ''}",
        )

    def _untouched(self, front: Front) -> bool:
        """No key or mouse was used since the last words were typed in this window."""
        return self._past.last is not None and self._is_here(self._past.last, front)

    def _is_here(self, typed: Typed, front: Front) -> bool:
        return typed.window == front.handle and typed.tick == self._last_input()

    # ---- changing what was typed ----

    def _at_cursor(self, front: Front, field: Field) -> Typed | None:
        """The text of Bawk's that is right before the cursor."""
        untouched = self._untouched(front)
        if field.before is None:
            return self._past.last if untouched else None
        return self._past.before_cursor(front.handle, field.before, untouched)

    def _highlight(self, texts: Iterator[Typed], front: Front) -> tuple[Typed, Field] | None:
        """Selects the first of these that is in the box, and makes sure of it."""
        for typed in islice(texts, _LOOKED_FOR):
            if self._front().handle != front.handle or not self._safe():
                return None
            if not (self._fields.select(typed.text) or self._fields.select(typed.text.strip())):
                continue
            for _ in range(5):
                field = self._field(front)
                if field.selected.split() == typed.text.split():
                    return typed, field
                time.sleep(_SETTLES)
            return None
        return None

    def _undo(self, front: Front, field: Field) -> None:
        """Takes back one step: of what is highlighted, or else of what is before the cursor, or
        else of the last text that is still in the box."""
        chosen = bool(field.selected.strip())
        typed = (
            self._past.highlighted(front.handle, field.selected)
            if chosen
            else self._at_cursor(front, field)
        )
        if not typed:
            whole, before = self._fields.text() or "", field.before or ""
            texts = (
                self._past.touching(front.handle, before, field.selected, field.after, whole)
                if chosen
                else self._past.elsewhere(front.handle, before, whole)
            )
            if not (found := self._highlight(texts, front)):
                why = "Bawk did not type this" if chosen else "Highlight it, then say undo"
                self._listener.failed("Nothing to undo", why)
                return
            typed, field = found
            chosen = True
        between = (field.before or "").endswith(" ") and field.after.startswith(" ")
        if chosen and typed.was:
            text = around(field.selected, typed.was.text)
            self._put(replace(typed.was, text=text), typed, front, field, over=True)
        elif chosen and not self._back(1 + between, front):  # all that is selected
            self._listener.failed("Nothing undone", "Another window came in front")
        elif chosen or self._erase(typed, front):
            if typed.was:
                self._put(typed.was, typed, front, field)
            else:
                self._past.undone(typed, self._last_input())
                self._listener.done("Taken back")

    def _erase(self, words: Typed, front: Front) -> bool:
        """What was erased before something came in between is kept, to be typed again."""
        erased = self._back(len(words.text), front)
        left = len(words.text) - erased
        if left:
            if erased:
                rest = replace(words, text=words.text[:left], tick=self._last_input())
                self._past.swap(words, rest)
                self._half = rest
                self._rest, self._kept_at = words.text[left:], self._clock()
            told = "Start again to put it back" if erased else "Another window came in front"
            self._listener.failed("Text not changed", told)
        return not left

    def _restyle(self, tone: Style, front: Front, field: Field) -> bool:
        """Changes the selected text, or else the last words. False when there is neither and
        the request may just be something to type."""
        chosen = bool(field.selected.strip())
        old = (
            self._past.highlighted(front.handle, field.selected)
            if chosen
            else self._at_cursor(front, field)
        )
        if not chosen and not old and field.before == "":
            return False
        self._raw = ""
        if len(field.selected) > LONGEST_SELECTED:
            self._listener.failed("Text not changed", "Select a shorter part")
            return True
        if not chosen and not old:
            whole = self._fields.text() or ""
            texts = self._past.elsewhere(front.handle, field.before or "", whole)
            if not (found := self._highlight(texts, front)):
                self._listener.failed("Nothing to change", "Select the text first")
                return True
            old, field = found
            chosen = True
        old = old or Typed(field.selected, front.handle, own=False)
        window, place = front.handle, self._place(front, field)
        shown = field.selected if chosen else old.text
        new = rewrite(tone, old.raw, shown, self._mine, place)
        front = self._front()
        now = self._field(front)
        at_cursor = not now.selected and self._at_cursor(front, now) is old
        here = now.selected == shown if chosen else at_cursor
        if front.game or now.password or front.handle != window or not here:
            self._listener.failed("Text not changed", "It is no longer where it was")
        elif new.strip() == shown.strip():
            self._listener.done("")
        elif chosen or self._erase(old, front):  # typing replaces a selection by itself
            was = replace(old, text=shown)  # the spaces around it may not be highlighted
            changed = Typed(new, front.handle, raw=old.raw, was=was)
            self._put(changed, old, front, now, over=chosen)
        return True

    def _put(
        self, words: Typed, old: Typed, front: Front, field: Field, over: bool = False
    ) -> None:
        """Types words in the place of others. What does not go in is kept, except when nothing
        did and the others are still there."""
        typed = self._write(words.text, front)
        if over and not typed:
            self._listener.failed("Text not changed", "Another window came in front")
            return
        self._half = replace(
            words,
            text=words.text[:typed],
            window=front.handle,
            tick=self._last_input(),
            follows=old.follows,
        )
        self._past.swap(old, self._half)
        self._again, self._rest = words.text, words.text[typed:]
        self._kept_at = self._clock()
        if self._rest:
            self._listener.failed("Not all typed", "Start again for the rest")
        else:
            self._listener.done("")
            self._keep_looking(words.text, front, field)

    # ---- learning ----

    def _keep_looking(
        self, typed: str, front: Front, field: Field, place: Place | None = None
    ) -> None:
        if self._mine.learn and field.known and field.key:
            threading.Thread(
                target=self._watch,
                args=(typed, front.handle, field, place),
                name="learn",
                daemon=True,
            ).start()

    def _watch(self, typed: str, window: int, field: Field, place: Place | None) -> None:
        """Looks at the field for a while, for words that the person fixes by hand, and for whether
        it was sent. Without a place nothing is learned: another tone has spellings of its own."""
        mine = self._mine
        known = learn.Known(
            {word.lower(): word for word in mine.words},
            learn.common_words(),
            lambda short, said: (
                mine.shorts.get(said.lower(), "").lower() == short.lower()
                or bool(undone(short, said))
            ),
            mine.knows,
        )
        watch = learn.Watch(lambda now: learn.fixes(typed, now, known))
        until, took = self._clock() + _WATCH, 0.0
        while self._clock() < until:
            time.sleep(max(_LOOK_EVERY, _LOOKING * took))
            if self._state != OFF or self._closing or self._front().handle != window:
                break
            began = self._clock()
            here = self._fields.focused()
            if here.password or here.key != field.key:
                break  # another box, whose text is none of Bawk's business
            text = self._fields.text(field.key)
            if text is not None and _is_empty(text, here):
                if self._state == OFF:
                    self._past.left(window)
                break
            if not watch.see(text or ""):
                break
            took = self._clock() - began
        if not place:
            return
        found, chat = watch.found, place.style is Style.TEXTING
        if not (found.names or found.reverted or found.words or found.shorts or found.lengthened):
            return

        def learned(now: Settings) -> Settings:
            for heard, meant in found.names:
                now = now.fixed(heard, meant, ordinary=False)
            for meant, heard in found.reverted:
                now = now.unlearned(heard, meant)
            for heard, meant in found.words:
                now = now.fixed(heard, meant, ordinary=True)
            for said, short in found.shorts if chat else ():
                now = now.with_short(said, short, learned=True)
            for short, said in found.lengthened if chat else ():
                now = now.wrote_out(short, said, undone(short, said))
            return now

        try:
            self._store.change(learned)
        except OSError as error:
            log.warning("not learned: %s", type(error).__name__)


def _asked(said: str) -> Style | None:
    """`said` in small letters, without the mark at its end."""
    wanted = _RESTYLE.fullmatch(said)
    if not wanted:
        return None
    return Style.CASUAL if wanted[1] == "casual" else Style.FORMAL


def _is_empty(text: str, field: Field) -> bool:
    """Some programs give the hint in an empty box, "Message #general", as its text."""
    return text.strip() in ("", field.name.strip())


def _is_read(read: Future[str]) -> bool:
    return read.done() and not read.cancelled() and not read.exception()


class _Taken:
    """The sound so far. Long speech is read along the way, and the rest at every pause."""

    def __init__(
        self, reading: ThreadPoolExecutor, speech: Reader, show: Callable[[str], None]
    ) -> None:
        self._reading, self._speech, self._show_words = reading, speech, show
        self._meter = sound.Meter()
        self._rest = np.zeros(0, np.float32)
        self._parts: list[Future[str]] = []
        self._ahead: Future[str] | None = None  # the rest as read at the last pause
        self._ahead_size = 0
        self._spoken = False  # something was, since then
        self.heard = False

    def add(self, new: Samples) -> int:
        level = self._meter.level(new)
        self._rest = np.concatenate([self._rest, new])
        self.heard = self.heard or sound.peak(new) >= sound.SILENT_PEAK
        if level:  # even a soft one: better to read again than to lose a quiet word
            self._spoken = True
            self._goes_on()
        if self._rest.size >= CHUNK:
            cut = sound.quietest_cut(self._rest)
            self._parts.append(self._reading.submit(self._speech.read, self._rest[:cut]))
            self._rest, self._spoken = self._rest[cut:], True
            self._drop_ahead()
        return level

    def _goes_on(self) -> None:
        """After a pause. What was read there is done with when it was long, so that the wait after
        the last word never grows with the length of all that was said."""
        if self._ahead and self._ahead_size >= _LONG_ENOUGH:
            self._parts.append(self._ahead)
            self._rest, self._ahead = self._rest[self._ahead_size :], None
        else:
            self._drop_ahead()

    def _drop_ahead(self) -> None:
        if self._ahead:
            self._ahead.cancel()  # still waiting for its turn: nobody needs it any more
        self._ahead = None

    def read_ahead(self) -> None:
        if not self._spoken or self._ahead or self._rest.size < RATE // 2:
            return
        self._spoken = False
        self._ahead_size = self._rest.size
        self._ahead = self._reading.submit(self._speech.read, self._rest)
        self._ahead.add_done_callback(self._show)

    def words(self, over: Callable[[], bool]) -> str:
        """All of them, or none when it is over before they are read."""
        last = self._ahead or self._reading.submit(self._speech.read, self._rest)
        while wait([*self._parts, last], 0.05).not_done:
            if over():
                return ""
        return " ".join(filter(None, [part.result() for part in [*self._parts, last]]))

    def _show(self, read: Future[str]) -> None:
        if _is_read(read) and read not in self._parts:
            earlier = [p.result() for p in list(self._parts) if _is_read(p)]
            self._show_words(" ".join(filter(None, [*earlier, read.result()])))
