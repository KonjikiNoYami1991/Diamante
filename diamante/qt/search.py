"""Search as you type in the main window's search box (M17a). Read-only.

After a short pause in typing (and at least ``QUICK_MIN_CHARS`` characters) one
``SearchDirectoryRequest`` looks for accounts, lists, aliases, resources and domains;
the results are shown under the box together with the matching recent objects, best
matches first. Only one search runs at a time: text typed meanwhile is searched as soon
as the running one ends, and results for text that is no longer in the box are
dropped. Admin profiles only (the request needs an admin token).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from PySide6.QtCore import QObject, QTimer

from diamante.core import secrets
from diamante.core.i18n import t
from diamante.core.profiles import Profile
from diamante.core.redact import redact
from diamante.core.soap import SoapClient
from diamante.modules.finder.api import QUICK_MIN_CHARS, DirEntry, quick_search
from diamante.qt.worker import run_in_background

DEBOUNCE_MS = 350


@dataclass(frozen=True)
class Target:
    """What a row of the search list opens: an object kind and name (see
    :func:`target_of`)."""

    kind: str
    name: str


def target_of(entry: DirEntry) -> Target:
    """Where a directory result opens. An alias opens what it points to; a resource and
    anything without a page of its own open in Find."""
    if entry.kind == "alias":
        if entry.target and entry.target_type in ("", "account"):
            return Target("account", entry.target)
        if entry.target and entry.target_type == "dl":
            return Target("dl", entry.target)
        return Target("find", entry.target or entry.name)
    if entry.kind == "resource":
        return Target("find", entry.name)
    return Target(entry.kind, entry.name)


def row_text(entry: DirEntry) -> str:
    """One line per result: name — kind · display name / alias target."""
    kind = t(f"find.kind.{entry.kind}")
    extra = entry.display
    if entry.kind == "alias":
        extra = t("find.points_to", target=entry.target or "?")
    return f"{entry.name} — {kind}" + (f" · {extra}" if extra else "")


class DirectorySearch(QObject):
    """The background half of the search box; ``on_results(text, entries)`` is called on
    the GUI thread with the results for ``text``."""

    def __init__(
        self,
        parent: QObject,
        on_results: Callable[[str, list[DirEntry]], None],
        on_error: Callable[[str], None],
    ) -> None:
        super().__init__(parent)
        self.on_results = on_results
        self.on_error = on_error
        self.profile: Profile | None = None
        self.client: SoapClient | None = None
        self.domains_allowed = True
        self.running = False
        self.wanted = ""  # the latest text to search for
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(DEBOUNCE_MS)
        self.timer.timeout.connect(self.run)

    def set_profile(self, profile: Profile | None) -> None:
        """A new profile: forget the session and what this profile may search."""
        if profile is not None and self.profile is not None and profile.id == self.profile.id:
            self.profile = profile
            return
        self.profile = profile
        self.client = None
        self.domains_allowed = True
        self.wanted = ""

    @property
    def available(self) -> bool:
        return self.profile is not None and self.profile.use_admin

    def text_changed(self, text: str) -> None:
        self.wanted = text.strip()
        if self.available and len(self.wanted) >= QUICK_MIN_CHARS:
            self.timer.start()
        else:
            self.timer.stop()

    def run(self) -> None:
        if self.running or not self.available or len(self.wanted) < QUICK_MIN_CHARS:
            return
        profile, text, domains = self.profile, self.wanted, self.domains_allowed
        assert profile is not None
        self.running = True

        def work() -> tuple[list[DirEntry], bool]:
            if self.client is None:  # only this worker uses it: one search at a time
                client = SoapClient(profile, lambda: secrets.require_password(profile.id))
                client.login()
                self.client = client
            return quick_search(self.client, text, domains=domains)

        def done(result: Any, error: BaseException | None) -> None:
            self.running = False
            if self.profile is None or self.profile.id != profile.id:
                return  # the profile changed meanwhile
            if error is not None:
                self.client = None
                self.on_error(t("qt.search_failed", detail=str(redact(str(error)))))
            else:
                entries, self.domains_allowed = result
                if text == self.wanted:
                    self.on_results(text, entries)
            if self.wanted != text:
                self.run()  # typed on while this one ran

        run_in_background(self, work, done)
