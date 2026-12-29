"""What can be done with an object, the same from wherever it is shown: its card, a
row of a list, the Overview. Compare it with another one, make a copy of it, see who
has access to it, see what the person can open.

``object_entries`` gives the right-click entries of an object; :class:`PickDialog`
asks for "the other object" by searching the directory while typing, so a name never
has to be remembered or typed whole. Everything here only reads: a copy is a plan of
the object's own page, confirmed there like every change.
"""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
    QWidget,
)

from diamante.core import secrets
from diamante.core.i18n import t
from diamante.core.redact import redact
from diamante.core.soap import SoapClient
from diamante.qt.dialogs import Dialog
from diamante.qt.search import DirectorySearch
from diamante.qt.widgets import StatusLabel, add_row, muted
from diamante.qt.worker import run_in_background

# kinds the Compare page reads side by side
COMPARABLE = ("account", "dl", "resource", "cos", "domain")
# kinds with a mailbox someone may have been given access to
WITH_ACCESS = ("account", "dl", "resource")
# kinds found by the directory search; the others are listed whole (they are few)
SEARCHED = ("account", "dl", "resource", "domain")
MenuEntry = tuple[str, Any, bool]


def object_entries(app: Any, kind: str, name: str, *, opened: bool = False) -> list[MenuEntry]:
    """Right-click entries of one object. None of them changes Carbonio by itself:
    "Duplicate" opens a form whose plan is confirmed like every other change."""
    out: list[MenuEntry] = []
    if not name:
        return out
    if not opened and kind in getattr(app, "openers", {}):
        out.append((t("obj.open"), lambda: app.open_object(kind, name), False))
    if app.can_compare(kind):
        out.append((t("obj.compare"), lambda: app.compare_objects(kind, [name]), False))
    if app.can_duplicate(kind):
        out.append((t("obj.duplicate"), lambda: app.duplicate_object(kind, name), False))
    if kind in WITH_ACCESS and "whohas" in getattr(app, "openers", {}):
        out.append((t("obj.who_has"), lambda: app.open_object("whohas", name), False))
    if kind == "account" and "reverse" in getattr(app, "openers", {}):
        out.append((t("obj.can_open"), lambda: app.open_object("reverse", name), False))
    return out


class PickDialog(Dialog):
    """Choose one object of a kind: type a few letters, pick from what is found.
    The objects of that kind opened recently are offered before anything is typed."""

    def __init__(
        self, parent: QWidget | None, app: Any, kind: str, title: str, *, exclude: str = ""
    ) -> None:
        super().__init__(parent)
        self.app, self.kind, self.exclude = app, kind, exclude.lower()
        self.chosen: str | None = None
        self.whole: list[tuple[str, str]] | None = None  # kinds listed whole
        self.setWindowTitle(title)
        self.resize(520, 440)
        box = QVBoxLayout(self)
        box.addWidget(muted(t(f"obj.pick.hint.{'search' if kind in SEARCHED else 'list'}")))
        self.query = QLineEdit()
        self.query.setPlaceholderText(t(f"obj.pick.placeholder.{kind}"))
        self.query.setAccessibleName(title)
        self.query.setClearButtonEnabled(True)
        self.query.textEdited.connect(self._edited)
        self.query.returnPressed.connect(self.collect)
        box.addWidget(self.query)
        self.list = QListWidget()
        self.list.setAccessibleName(t("obj.pick.results"))
        self.list.itemActivated.connect(lambda _item: self.collect())
        box.addWidget(self.list, 1)
        self.note = StatusLabel()
        box.addWidget(self.note)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(t("obj.pick.choose"))
        buttons.button(QDialogButtonBox.StandardButton.Ok).setProperty("role", "primary")
        buttons.accepted.connect(self.collect)
        buttons.rejected.connect(self.reject)
        box.addWidget(buttons)
        self.directory = DirectorySearch(self, self._found, self._failed)
        self.directory.set_profile(getattr(app, "current", None))
        self.recent = self._recent()
        self.show_rows(self.recent)
        if kind not in SEARCHED:
            self._load_whole()
        self.query.setFocus()

    # -- rows --------------------------------------------------------------------
    def _recent(self) -> list[tuple[str, str]]:
        recents = getattr(self.app, "recents", None)
        if recents is None:
            return []
        seen: dict[str, tuple[str, str]] = {}
        for item in recents.favourites() + recents.recent():
            if item.kind == self.kind:
                seen.setdefault(item.name.lower(), (item.name, t("obj.pick.recent")))
        return list(seen.values())

    def show_rows(self, rows: list[tuple[str, str]]) -> None:
        """``rows``: (name, what to say beside it)."""
        self.list.clear()
        for name, extra in rows:
            if name.lower() == self.exclude:
                continue
            item = QListWidgetItem(f"{name}  —  {extra}" if extra else name)
            item.setData(Qt.ItemDataRole.UserRole, name)
            self.list.addItem(item)
        if self.list.count():
            self.list.setCurrentRow(0)

    def names(self) -> list[str]:
        return [self.list.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.list.count())]

    def _edited(self, text: str) -> None:
        needle = text.strip().lower()
        if self.kind in SEARCHED:
            self.show_rows([r for r in self.recent if needle in r[0].lower()])
            self.directory.text_changed(text)
            return
        rows = self.whole if self.whole is not None else self.recent
        self.show_rows([r for r in rows if needle in f"{r[0]} {r[1]}".lower()])

    def _found(self, text: str, entries: list[Any]) -> None:
        if text != self.query.text().strip():
            return
        rows = [(e.name, e.display) for e in entries if e.kind == self.kind]
        self.show_rows(rows)
        if rows:
            self.note.clear_status()
        else:
            self.note.set("info", t("obj.pick.none", text=text))

    def _failed(self, message: str) -> None:
        self.note.set("warning", message)

    def _load_whole(self) -> None:
        """Classes of service are few and not found by the directory search: read
        them all once (read-only)."""
        profile = getattr(self.app, "current", None)
        if profile is None:
            return

        def work() -> list[tuple[str, str]]:
            from diamante.modules.accounts.api import all_cos

            client = SoapClient(profile, lambda: secrets.require_password(profile.id))
            client.login()
            try:
                return [(c.name, "") for c in all_cos(client)]
            finally:
                client.close()

        def done(rows: Any, error: BaseException | None) -> None:
            if error is not None:
                self.note.set("warning", t("qt.search_failed", detail=str(redact(str(error)))))
                return
            self.whole = sorted(rows, key=lambda r: r[0].lower())
            self._edited(self.query.text())

        run_in_background(self, work, done)

    def collect(self) -> None:
        item = self.list.currentItem()
        typed = self.query.text().strip()
        if item is not None:
            self.chosen = str(item.data(Qt.ItemDataRole.UserRole))
        elif typed:
            self.chosen = typed  # a whole name typed by hand is good too
        else:
            self.note.set("warning", t("obj.pick.empty"))
            return
        self.accept()


def pick_object(app: Any, kind: str, title: str, *, exclude: str = "") -> str | None:
    """Ask for one object of ``kind`` (None when cancelled)."""
    parent = app if isinstance(app, QWidget) else None
    dialog = PickDialog(parent, app, kind, title, exclude=exclude)
    if dialog.exec() != QDialog.DialogCode.Accepted:
        return None
    return dialog.chosen


class DuplicateDialog(Dialog):
    """The form of a copy: the model it starts from, the values of the new object
    itself, what to bring along. ``values`` is None when cancelled; ``check(values)``
    returns what is wrong (shown in the form) or None."""

    def __init__(
        self,
        parent: QWidget | None,
        title: str,
        source: str,
        fields: list[tuple[str, str, str, str]],
        checks: list[tuple[str, str, bool]] | None = None,
        *,
        note: str = "",
        check: Any = None,
    ) -> None:
        """``fields``: (key, label, value, placeholder); ``checks``: (key, label, on)."""
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(480)
        self.values: dict[str, Any] | None = None
        self.check = check
        form = QFormLayout(self)
        model = QLabel(source)
        model.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        font = model.font()
        font.setBold(True)
        model.setFont(font)
        form.addRow(QLabel(t("obj.dup.model")), model)
        self.entries: dict[str, QLineEdit] = {}
        for key, label, value, placeholder in fields:
            entry = QLineEdit(value)
            entry.setPlaceholderText(placeholder)
            add_row(form, label, entry)
            self.entries[key] = entry
        self.boxes: dict[str, QCheckBox] = {}
        for key, label, on in checks or []:
            box = QCheckBox(label)
            box.setChecked(on)
            form.addRow("", box)
            self.boxes[key] = box
        if note:
            form.addRow(muted(note))
        self.error = StatusLabel()
        form.addRow(self.error)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(t("obj.dup.build"))
        buttons.button(QDialogButtonBox.StandardButton.Ok).setProperty("role", "primary")
        buttons.accepted.connect(self.collect)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)
        if self.entries:
            next(iter(self.entries.values())).setFocus()

    def collect(self) -> None:
        values: dict[str, Any] = {k: e.text().strip() for k, e in self.entries.items()}
        values.update({k: b.isChecked() for k, b in self.boxes.items()})
        if self.check is not None:
            try:
                problem = self.check(values)
            except ValueError as exc:
                problem = str(exc)
            if problem:
                self.error.set("danger", problem)
                return
        self.values = values
        self.accept()


def ask_duplicate(dialog: DuplicateDialog) -> dict[str, Any] | None:
    if dialog.exec() != QDialog.DialogCode.Accepted:
        return None
    return dialog.values
