"""Object card: one object (account, list, domain…) with a header, an action bar and
sub-tabs. Pages build a card and fill its tabs; actions that change Carbonio must go
through the page's plan / confirmation flow, never directly."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QPushButton,
    QToolButton,
    QTreeWidget,
    QVBoxLayout,
    QWidget,
)

from diamante.core.i18n import t
from diamante.qt.page import make_tree, tree_item
from diamante.qt.tabs import SectionTabs
from diamante.qt.widgets import Badge, muted


class CardStart(QWidget):
    """What an empty card shows: how to start, and the objects of its kind opened
    recently (favourites first, marked ★); Enter or a double click opens one. With
    ``app`` and ``kind`` the list is read again each time the panel is shown."""

    LIMIT = 12

    def __init__(
        self, hint: str, on_open: Callable[[str], None], *, app: Any = None, kind: str = ""
    ) -> None:
        super().__init__()
        self.app, self.kind = app, kind
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 8, 0, 0)
        self.hint = muted(hint)
        box.addWidget(self.hint)
        self.title = QLabel(f"<b>{t('qt.card.recent')}</b>")
        self.open_hint = muted(t("qt.card.open_hint"))
        self.open_hint.setWordWrap(False)
        head = QHBoxLayout()
        head.addWidget(self.title)
        head.addWidget(self.open_hint)
        head.addStretch(1)
        box.addLayout(head)
        self.list = QListWidget()
        self.list.setAccessibleName(t("qt.card.recent"))
        self.list.setMaximumWidth(520)
        self.title.setBuddy(self.list)
        self.list.itemActivated.connect(self._open)
        box.addWidget(self.list, 1)
        # takes the space only while the list is hidden: the hint stays at the top
        box.addStretch(0)
        self.on_open = on_open
        self.set_items([], [])

    def set_items(self, recent: list[str], favourites: list[str]) -> None:
        self.list.clear()
        seen = set()
        for name, star in [(n, True) for n in favourites] + [(n, False) for n in recent]:
            if name.lower() in seen:
                continue
            seen.add(name.lower())
            item = QListWidgetItem(f"★ {name}" if star else name)
            item.setData(Qt.ItemDataRole.UserRole, name)
            if star:
                item.setToolTip(t("qt.card.favourite"))
            self.list.addItem(item)
        has = self.list.count() > 0
        for widget in (self.title, self.open_hint, self.list):
            widget.setVisible(has)

    def refresh(self) -> None:
        recents = getattr(self.app, "recents", None)
        if recents is None or not self.kind:
            self.set_items([], [])
            return
        self.set_items(
            [i.name for i in recents.recent() if i.kind == self.kind][: self.LIMIT],
            [i.name for i in recents.favourites() if i.kind == self.kind],
        )

    def showEvent(self, event: Any) -> None:
        super().showEvent(event)
        self.refresh()

    def names(self) -> list[str]:
        return [self.list.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.list.count())]

    def _open(self, item: QListWidgetItem) -> None:
        self.on_open(item.data(Qt.ItemDataRole.UserRole))


class ObjectCard(QWidget):
    def __init__(
        self,
        empty_text: str,
        on_close: Callable[[], None] | None = None,
        *,
        start: CardStart | None = None,
    ) -> None:
        """``on_close``: the page empties itself (state, entry box) and calls
        :meth:`reset`; without it the card has no close button. ``start``: shown
        instead of ``empty_text`` while empty, and the actions are hidden, not just
        disabled, until an object is open."""
        super().__init__()
        self.setObjectName("panel")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        box = QVBoxLayout(self)
        box.setContentsMargins(14, 10, 14, 12)
        self.action_widgets: list[QWidget] = []
        head = QHBoxLayout()
        self.head = head
        self.title = QLabel("")
        self.title.setProperty("role", "cardtitle")
        self.title.setTextInteractionFlags(self.title.textInteractionFlags())
        head.addWidget(self.title)
        self.badges = QHBoxLayout()
        head.addLayout(self.badges)
        head.addStretch(1)
        self.close_btn: QPushButton | None = None
        if on_close is not None:
            self.close_btn = QPushButton(t("qt.card_close"))
            self.close_btn.setAccessibleName(t("qt.card_close_name"))
            self.close_btn.setToolTip(t("qt.card_close_name"))
            self.close_btn.clicked.connect(lambda _c=False: on_close())
            head.addWidget(self.close_btn)
        box.addLayout(head)
        self.subtitle = muted("")
        box.addWidget(self.subtitle)
        self.actions = QHBoxLayout()
        box.addLayout(self.actions)
        self.tabs = SectionTabs()
        box.addWidget(self.tabs, 1)
        self.start = start
        self.empty: QWidget = start if start is not None else muted(empty_text)
        box.addWidget(self.empty, 1 if start is not None else 0)
        if start is None:
            box.addStretch(0)
        self.set_empty(True)

    def set_empty(self, empty: bool) -> None:
        self.is_empty = empty
        self.empty.setVisible(empty)
        if self.start is not None:  # no blank header lines above the start panel
            self.title.setVisible(not empty)
            self.subtitle.setVisible(not empty)
        self.tabs.setVisible(not empty)
        for w in self.action_widgets:
            w.setEnabled(not empty)
            if self.start is not None:
                w.setVisible(not empty)
        if self.close_btn is not None:
            self.close_btn.setVisible(not empty)

    def reset(self) -> None:
        """Back to the empty card: no title, subtitle or badges."""
        self.title.setText("")
        self.subtitle.setText("")
        self._clear_badges()
        self.set_empty(True)

    def _clear_badges(self) -> None:
        while self.badges.count():
            widget = self.badges.takeAt(0).widget()
            if widget is not None:
                widget.deleteLater()

    def set_header(self, title: str, subtitle: str, badges: Iterable[tuple[str, str]]) -> None:
        self.title.setText(title)
        self.subtitle.setText(subtitle)
        self._clear_badges()
        for kind, text in badges:
            self.badges.addWidget(Badge(kind, text))
        self.set_empty(False)

    def badge_texts(self) -> list[str]:
        out = []
        for i in range(self.badges.count()):
            widget = self.badges.itemAt(i).widget()
            if isinstance(widget, QLabel):
                out.append(widget.text())
        return out

    def add_header_button(self, button: QWidget) -> QWidget:
        """A button beside Close (e.g. Reload), shown only while an object is open."""
        index = self.head.indexOf(self.close_btn) if self.close_btn is not None else -1
        self.head.insertWidget(index if index >= 0 else self.head.count(), button)
        self.action_widgets.append(button)
        button.setVisible(not self.is_empty)
        return button

    def add_action(self, button: QWidget) -> QWidget:
        self.actions.addWidget(button)
        self.action_widgets.append(button)
        button.setEnabled(not self.is_empty)
        if self.start is not None:
            button.setVisible(not self.is_empty)
        return button

    def add_object_actions(self, app: Any, kind: str, current: Callable[[], str]) -> None:
        """ "Compare…" and "Duplicate…" first in the bar, the same on every card:
        ``current()`` is the name of the object shown. Shown only when the Compare
        page is enabled / a page can copy this kind."""
        modules = [m.id for m in app.modules()] if hasattr(app, "modules") else []
        if "compare" in modules and hasattr(app, "compare_objects"):
            button = QPushButton(t("obj.compare"))
            button.setToolTip(t("obj.compare_tip"))
            button.clicked.connect(lambda _c=False: app.compare_objects(kind, [current()]))
            self.add_action(button)
        if hasattr(app, "can_duplicate") and app.can_duplicate(kind):
            button = QPushButton(t("obj.duplicate"))
            button.setToolTip(t("obj.duplicate_tip"))
            button.clicked.connect(lambda _c=False: app.duplicate_object(kind, current()))
            self.add_action(button)

    def add_menu_action(
        self, text: str, entries: list[tuple[str, Callable[[], None]]], *, danger: bool = False
    ) -> QToolButton:
        """A button with a drop-down of related actions (e.g. Status ▾)."""
        button = QToolButton()
        button.setText(text)
        button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        if danger:
            button.setProperty("role", "danger")
        menu = QMenu(button)
        for label, slot in entries:
            menu.addAction(label, slot)
        button.setMenu(menu)
        button.setAccessibleName(text)
        self.add_action(button)
        return button

    def end_actions(self) -> None:
        self.actions.addStretch(1)

    def add_tab_group(self, title: str) -> None:
        """Sections down the left side of the card, under headings: for a card with
        too many sections for one row. Call it before the sections of each group."""
        self.tabs.set_side()
        self.tabs.add_group(title)

    def add_tab(self, widget: QWidget, title: str) -> int:
        widget.setAccessibleName(title)
        return self.tabs.addTab(widget, title)


class AttributeTable(QWidget):
    """Name / value table with a filter box, for the General tab of a card."""

    def __init__(self) -> None:
        super().__init__()
        box = QVBoxLayout(self)
        self.filter = QLineEdit()
        self.filter.setPlaceholderText(t("qt.filter_attrs"))
        self.filter.setAccessibleName(t("qt.filter_attrs"))
        self.filter.setClearButtonEnabled(True)
        self.filter.textChanged.connect(lambda _s: self.apply_filter())
        box.addWidget(self.filter)
        self.tree: QTreeWidget = make_tree([t("qt.col.attribute"), t("qt.col.value")], multi=True)
        self.tree.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        box.addWidget(self.tree, 1)

    def set_rows(self, rows: Iterable[tuple[str, str]]) -> None:
        self.tree.clear()
        for name, value in rows:
            item = tree_item((name, value), name)
            item.setToolTip(1, value)  # a long value is cut in a narrow card
            self.tree.addTopLevelItem(item)
        self.tree.resizeColumnToContents(0)
        self.tree.setColumnWidth(1, 60)  # the rest of the width: never a scroll bar
        self.apply_filter()

    def apply_filter(self) -> None:
        needle = self.filter.text().strip().lower()
        for i in range(self.tree.topLevelItemCount()):
            item = self.tree.topLevelItem(i)
            text = (item.text(0) + " " + item.text(1)).lower()
            item.setHidden(bool(needle) and needle not in text)


def small_button(text: str, slot: Callable[[], None]) -> QPushButton:
    button = QPushButton(text)
    button.clicked.connect(lambda _c=False: slot())
    return button
