"""Object card: one object (account, list, domain…) with a header, an action bar and
sub-tabs. Pages build a card and fill its tabs; actions that change Carbonio must go
through the page's plan / confirmation flow, never directly."""

from __future__ import annotations

from collections.abc import Callable, Iterable

from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QPushButton,
    QTabWidget,
    QToolButton,
    QTreeWidget,
    QVBoxLayout,
    QWidget,
)

from diamante.core.i18n import t
from diamante.qt.page import make_tree, tree_item
from diamante.qt.widgets import Badge, muted


class ObjectCard(QWidget):
    def __init__(self, empty_text: str, on_close: Callable[[], None] | None = None) -> None:
        """``on_close``: the page empties itself (state, entry box) and calls
        :meth:`reset`; without it the card has no close button."""
        super().__init__()
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        head = QHBoxLayout()
        self.title = QLabel("")
        self.title.setProperty("role", "title")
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
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        box.addWidget(self.tabs, 1)
        self.empty = muted(empty_text)
        box.addWidget(self.empty)
        self.action_widgets: list[QWidget] = []
        self.set_empty(True)

    def set_empty(self, empty: bool) -> None:
        self.empty.setVisible(empty)
        self.tabs.setVisible(not empty)
        for w in self.action_widgets:
            w.setEnabled(not empty)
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

    def add_action(self, button: QWidget) -> QWidget:
        self.actions.addWidget(button)
        self.action_widgets.append(button)
        return button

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
        box.addWidget(self.tree, 1)

    def set_rows(self, rows: Iterable[tuple[str, str]]) -> None:
        self.tree.clear()
        for name, value in rows:
            self.tree.addTopLevelItem(tree_item((name, value), name))
        self.tree.resizeColumnToContents(0)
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
