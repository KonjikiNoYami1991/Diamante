"""Run slow work (SOAP calls, files) off the GUI thread and get the result back on it."""

from __future__ import annotations

import threading
from collections.abc import Callable
from typing import Any

import shiboken6
from PySide6.QtCore import QObject, Signal

_ALIVE: set[_Relay] = set()


class _Relay(QObject):
    """Lives on the GUI thread: a signal emitted by the worker is delivered there."""

    finished = Signal(object, object)

    def __init__(
        self, owner: QObject, on_done: Callable[[Any, BaseException | None], None]
    ) -> None:
        super().__init__()
        self._owner = owner
        self._on_done = on_done
        self.finished.connect(self._deliver)

    def _deliver(self, result: Any, error: BaseException | None) -> None:
        _ALIVE.discard(self)
        if shiboken6.isValid(self._owner):  # the window may have been closed meanwhile
            self._on_done(result, error)


def run_in_background(
    owner: QObject,
    work: Callable[[], Any],
    on_done: Callable[[Any, BaseException | None], None],
) -> threading.Thread:
    """Run ``work`` in a daemon thread; call ``on_done(result, error)`` on the GUI thread
    (not at all if ``owner`` no longer exists). ``work`` must not touch widgets."""
    relay = _Relay(owner, on_done)
    _ALIVE.add(relay)

    def runner() -> None:
        try:
            result, error = work(), None
        except BaseException as exc:  # reported to the UI, never swallowed
            result, error = None, exc
        relay.finished.emit(result, error)

    thread = threading.Thread(target=runner, daemon=True, name="diamante-qt-worker")
    thread.start()
    return thread
