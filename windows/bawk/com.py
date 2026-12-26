"""Windows' component interface, which every thread has to open in a way of its own choice."""

import sys
import threading

_lock = threading.Lock()


def load() -> None:
    """Loading comtypes chooses for the thread that does it, so a thread that ends does it."""
    with _lock:
        if "comtypes.client" not in sys.modules:
            loader = threading.Thread(target=__import__, args=("comtypes.client",))
            loader.start()
            loader.join()
