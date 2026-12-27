"""Keeps the words when a rule fails: they are written without that rule."""

import logging
from collections.abc import Callable

log = logging.getLogger("bawk")


def safely(rule: Callable[[str], str], text: str) -> str:
    try:
        return rule(text)
    except Exception as error:  # type and place only: a message could carry words
        trace = error.__traceback__
        while trace and trace.tb_next:
            trace = trace.tb_next
        where = f"{trace.tb_frame.f_code.co_name}:{trace.tb_lineno}" if trace else "?"
        log.error("a writing rule failed: %s in %s", type(error).__name__, where)
        return text
