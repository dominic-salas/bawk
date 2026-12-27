"""What has the keyboard: a text box or not, a password box, and the text around the cursor.

Read through UI Automation, as a screen reader does. A program that answers slowly or not at
all only costs the details, so every question has a time limit. Never asked about a game."""

import logging
import queue
import re
import threading
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from bawk import com
from bawk.window import is_terminal

log = logging.getLogger("bawk")

_EDIT, _COMBO, _DOCUMENT = 50004, 50003, 50030  # kinds of control
_SCREENS = {50020, 50025, 50030, 50032, 50033}  # what a terminal calls its text, or its window
_VALUE, _TEXT = 10002, 10014  # patterns
_READ_ONLY = 40015  # of a piece of text
# A custom control, a spreadsheet's cell, a document, a window and a pane: some programs call a
# text box one of these and say no more. The makers below always tell a text box from the rest.
_SAYS_LITTLE = {50025, 50029, 50030, 50032, 50033}
_TELLS_ALL = {"Chrome", "Gecko", "Qt", "WPF", "XAML"}
_START, _END, _CHARACTER = 0, 1, 0
_AROUND = 300  # characters looked at on each side of the cursor
_LONGEST = 20_000
LONGEST_SELECTED = 2000
# Labels of boxes for secrets that programs don't always mark as such.
_SECRET = re.compile(
    r"\b(pass ?(word|code|phrase)|pin(code)?|otp(code)?|cvv|cvc|csc|2 ?fa|mot de passe)\b"
    r"|\b(security|verification|one[- ]time|auth(entication)?|recovery|backup|sms) (code|key)\b"
    r"|\b(card|account|social insurance|social security|routing|sin|ssn) (number|no)\b|\bssn\b"
    r"|\b(\d|four|six|eight)[- ]digit\b"
    r"|^\W*(enter |type )?(the |your )?(sms )?code[\W\d]*$",
    re.IGNORECASE,
)
# "PINInput", "loginPassword", "otp1" and "card-number" are more words than one.
_JOINED = re.compile(
    r"(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])|(?<=[A-Za-z])(?=\d)|(?<=\d)(?=[A-Za-z])|[_-]+"
)
_INVISIBLE = re.compile("[\ufeff\u200b\u200c\u200d\ufffc]")


@dataclass(frozen=True)
class Field:
    password: bool = False
    one_line: bool = False
    name: str = ""
    before: str | None = None  # None when the program does not say
    after: str = ""
    selected: str = ""
    key: str = ""  # tells this box from every other one; empty when the program does not say
    known: bool = True  # False when the program does not say: then it may be a password box
    box: bool = True  # letters go into it as text; anywhere else they could be shortcuts


UNKNOWN = Field(known=False)


class Fields:
    """Asks from a thread of its own, and a new one if a program holds that one up."""

    def __init__(self, patience: float = 0.6) -> None:
        self._patience = patience
        self._questions: queue.SimpleQueue[Any] | None = None
        self._changing = threading.Lock()  # dictation and learning both ask

    def warm(self) -> None:
        """Starts asking for real sooner. No program is asked anything yet."""
        self._ask(lambda _: None, patience=10)

    def focused(self) -> Field:
        found = self._ask(lambda automation: _describe(automation.GetFocusedElement()))
        return found if isinstance(found, Field) else UNKNOWN

    def takes_text(self) -> bool | None:
        """Whether letters typed now become text in a box that is not for a secret. None when the
        program does not say."""
        found = self._ask(lambda automation: _is_open(automation.GetFocusedElement()))
        return found if isinstance(found, bool) else None

    def secret(self) -> bool | None:
        """Whether the cursor is in a box for a password, PIN or code. None when the program
        does not say."""
        found = self._ask(lambda automation: _is_secret(automation.GetFocusedElement()))
        return found if isinstance(found, bool) else None

    def text(self, key: str = "") -> str | None:
        """All the text in the field. With a key, only when it is that one."""
        found = self._ask(lambda automation: _whole_text(automation.GetFocusedElement(), key))
        return found if isinstance(found, str) else None

    def select(self, text: str) -> bool:
        """Highlights this text in the field, the last one if it is there more than once."""
        return bool(self._ask(lambda automation: _select(automation.GetFocusedElement(), text)))

    def _ask(self, question: Callable[[Any], Any], patience: float | None = None) -> Any:
        reply: queue.SimpleQueue[Any] = queue.SimpleQueue()
        with self._changing:
            if self._questions is None:
                self._questions = queue.SimpleQueue()
                threading.Thread(
                    target=_answer, args=(self._questions,), name="fields", daemon=True
                ).start()
            asked = self._questions
            asked.put((question, reply))
        try:
            return reply.get(timeout=patience or self._patience)
        except queue.Empty:
            with self._changing:
                asked.put(None)
                if self._questions is asked:
                    self._questions = None
            log.info("the program in front did not describe its field in time")
            return None


def _answer(questions: "queue.SimpleQueue[Any]") -> None:
    com.load()
    import comtypes
    import comtypes.client

    comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)  # type: ignore[no-untyped-call]
    comtypes.client.GetModule("UIAutomationCore.dll")
    from comtypes.gen.UIAutomationClient import CUIAutomation8, IUIAutomation2

    automation = comtypes.client.CreateObject(CUIAutomation8, interface=IUIAutomation2)
    automation.ConnectionTimeout = automation.TransactionTimeout = 1000
    while (asked := questions.get()) is not None:
        question, reply = asked
        try:
            reply.put(question(automation))
        except Exception as error:  # type only: a message could carry words
            log.info("field not described: %s", type(error).__name__)
            reply.put(None)


def _describe(element: Any) -> Field:
    kind = element.CurrentControlType
    if _is_secret(element):
        return Field(password=True)
    takes = _takes_text(element)
    if takes is False:
        return Field(box=False)
    before, after, selected = _around(element)
    return Field(
        one_line=kind in (_EDIT, _COMBO) and not _many_lines(element),
        name=str(element.CurrentName or ""),
        before=before,
        after=after,
        selected=selected,
        key=_key(element),
        known=takes is not None,
    )


def _is_open(element: Any) -> bool | None:
    return False if _is_secret(element) else _takes_text(element)


def _takes_text(element: Any) -> bool | None:
    """A player, a button or a page takes letters as shortcuts. None when the program does not
    say enough to tell."""
    from comtypes.gen.UIAutomationClient import IUIAutomationTextPattern, IUIAutomationValuePattern

    if not element.CurrentIsEnabled:
        return False
    kind, maker = element.CurrentControlType, str(element.CurrentFrameworkId or "")
    if maker != "Chrome" and kind in _SCREENS and is_terminal(element.CurrentProcessId):
        return True
    if element.CurrentClassName == "Scintilla":  # an editor in many programs, which does not say
        return True
    value, text = element.GetCurrentPattern(_VALUE), element.GetCurrentPattern(_TEXT)
    if value and value.QueryInterface(IUIAutomationValuePattern).CurrentIsReadOnly:
        return False
    if text:
        text = text.QueryInterface(IUIAutomationTextPattern)
        chosen = text.GetSelection()
        here = chosen.GetElement(0) if chosen and chosen.Length else text.DocumentRange
        fixed = here.GetAttributeValue(_READ_ONLY)
        if isinstance(fixed, bool):
            return not fixed
        if maker == "Chrome":  # a selection with a mention in it, which itself can't be changed
            return "readonly=true" not in str(element.CurrentAriaProperties or "").lower()
    # A date in a page is an "edit" too, but has no text of its own.
    if value and kind in (_EDIT, _DOCUMENT) and (text or maker != "Chrome"):
        return True
    return None if kind in _SAYS_LITTLE and maker not in _TELLS_ALL else False


def secret_label(label: str) -> bool:
    """Whether a box with this label, or this name in the program, asks for a secret."""
    return any(_SECRET.search(text) for text in (label, _JOINED.sub(" ", label)))


def _is_secret(element: Any) -> bool:
    if element.CurrentIsPassword:
        return True
    if element.CurrentControlType not in (_EDIT, _COMBO):
        return False
    labels = str(element.CurrentName or ""), str(element.CurrentAutomationId or "")
    if not any(map(secret_label, labels)):
        return False
    return not _is_editor(element)  # a chat's box can be named after a channel, "Message #pin"


def _key(element: Any) -> str:
    try:
        return ".".join(str(part) for part in element.GetRuntimeId() or ())
    except Exception:  # then nothing is learned there
        return ""


def _many_lines(element: Any) -> bool:
    # What Chromium and Firefox say of a text area or an editor.
    aria = str(element.CurrentAriaProperties or "").replace(" ", "").lower()
    if "multiline=false" in aria:
        return False
    if _is_editor(element):
        return True
    box = element.CurrentBoundingRectangle
    if box.bottom - box.top > 60:
        return True
    # A one-line box of Windows' own has this style; the rest are taken to have many lines
    # unless they are named like an address bar or a search box.
    name = f"{element.CurrentName} {element.CurrentAutomationId}".lower()
    return not re.search(r"address|search|url|find|subject|omnibox|file name", name)


def _is_editor(element: Any) -> bool:
    aria = str(element.CurrentAriaProperties or "").replace(" ", "").lower()
    role = str(element.CurrentAriaRole or "").lower()
    return "multiline=true" in aria or "contenteditable" in aria or role == "document"


def _around(element: Any) -> tuple[str | None, str, str]:
    from comtypes.gen.UIAutomationClient import IUIAutomationTextPattern

    pattern = element.GetCurrentPattern(_TEXT)
    if not pattern:
        value = _value(element)
        return ("" if value == "" else None), "", ""
    pattern = pattern.QueryInterface(IUIAutomationTextPattern)
    chosen = pattern.GetSelection()
    if not chosen or not chosen.Length:
        return None, "", ""
    here, all_of_it = chosen.GetElement(0), pattern.DocumentRange
    before, after = here.Clone(), here.Clone()
    before.MoveEndpointByRange(_END, here, _START)
    before.MoveEndpointByUnit(_START, _CHARACTER, -_AROUND)
    # The step back can leave the field, such as into the messages above a chat box.
    if before.CompareEndpoints(_START, all_of_it, _START) < 0:
        before.MoveEndpointByRange(_START, all_of_it, _START)
    after.MoveEndpointByRange(_START, here, _END)
    after.MoveEndpointByUnit(_END, _CHARACTER, 20)
    if after.CompareEndpoints(_END, all_of_it, _END) > 0:
        after.MoveEndpointByRange(_END, all_of_it, _END)
    selected = _seen(here.GetText(LONGEST_SELECTED + 1))
    return _seen(before.GetText(_AROUND * 2)), _seen(after.GetText(40)), selected


def _select(element: Any, text: str) -> bool:
    from comtypes.gen.UIAutomationClient import IUIAutomationTextPattern

    pattern = None if _is_open(element) is False else element.GetCurrentPattern(_TEXT)
    if not pattern:
        return False
    whole = pattern.QueryInterface(IUIAutomationTextPattern).DocumentRange
    found = whole.FindText(text, True, False)
    if not found:
        return False
    found.Select()
    return True


def _whole_text(element: Any, key: str) -> str | None:
    from comtypes.gen.UIAutomationClient import IUIAutomationTextPattern

    if _is_secret(element) or (key and _key(element) != key):
        return None
    pattern = element.GetCurrentPattern(_TEXT)
    if not pattern:
        return _value(element)
    whole = pattern.QueryInterface(IUIAutomationTextPattern).DocumentRange
    return _seen(whole.GetText(_LONGEST))


def _value(element: Any) -> str | None:
    from comtypes.gen.UIAutomationClient import IUIAutomationValuePattern

    pattern = element.GetCurrentPattern(_VALUE)
    if not pattern:
        return None
    return _seen(pattern.QueryInterface(IUIAutomationValuePattern).CurrentValue or "")


def _seen(text: str) -> str:
    text = _INVISIBLE.sub("", text.replace("\r\n", "\n").replace("\r", "\n"))
    return text.replace("\xa0", " ")
