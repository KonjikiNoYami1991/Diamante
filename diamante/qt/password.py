"""Asking for a password that the profile does not save (like FileZilla's "Ask for
password"): a dialog on the GUI thread, also when a background job needs it. The
answer is kept in memory for this session only (``secrets.remember_session``)."""

from __future__ import annotations

import threading
from dataclasses import dataclass, field

from PySide6.QtCore import QObject, QThread, Signal
from PySide6.QtWidgets import QInputDialog, QLineEdit, QWidget

from diamante.core.errors import ConfigError
from diamante.core.i18n import t
from diamante.core.profiles import ProfileStore


def ask_password_dialog(parent: QWidget | None, name: str, username: str) -> str | None:
    """The dialog itself (replaced in tests); None when cancelled."""
    text, ok = QInputDialog.getText(
        parent,
        t("password.prompt_title", name=name),
        t("password.prompt_label", name=name, username=username),
        QLineEdit.EchoMode.Password,
    )
    return text if ok and text else None


@dataclass
class _Request:
    profile_id: str
    done: threading.Event = field(default_factory=threading.Event)
    value: str | None = None


class PasswordAsker(QObject):
    """Installed with ``secrets.set_asker``; callable from any thread."""

    _asked = Signal(object)

    def __init__(self, parent: QWidget, store: ProfileStore) -> None:
        super().__init__(parent)
        self.parent_widget = parent
        self.store = store
        self._lock = threading.Lock()  # one question at a time
        self._asked.connect(self._answer)  # queued when emitted by a worker thread

    def __call__(self, profile_id: str) -> str | None:
        if QThread.currentThread() is self.thread():
            return self._ask(profile_id)
        from diamante.core import secrets

        with self._lock:
            known = secrets.session_password(profile_id)  # typed while we waited
            if known:
                return known
            request = _Request(profile_id)
            self._asked.emit(request)
            request.done.wait()
            return request.value

    def _answer(self, request: _Request) -> None:
        try:
            request.value = self._ask(request.profile_id)
        finally:
            request.done.set()

    def _ask(self, profile_id: str) -> str | None:
        try:
            profile = self.store.get(profile_id)
        except ConfigError:
            return None
        return ask_password_dialog(self.parent_widget, profile.name, profile.username)
