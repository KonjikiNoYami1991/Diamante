"""Sections of an object card: one rounded button per section, wrapping onto more
rows when they do not fit, so none is ever cut off or hidden behind scroll arrows.

:class:`SectionTabs` offers the part of ``QTabWidget`` the cards use (``addTab``,
``setTabText``, ``setCurrentIndex``, ``currentChanged``...). Left / Right move between
the sections, like in a tab bar.
"""

from __future__ import annotations

from PySide6.QtCore import QPoint, QRect, QSize, Qt, Signal
from PySide6.QtGui import QKeyEvent, QResizeEvent
from PySide6.QtWidgets import (
    QBoxLayout,
    QButtonGroup,
    QFrame,
    QLayout,
    QLayoutItem,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)


class FlowLayout(QLayout):
    """Lays widgets out left to right and wraps them onto the next row."""

    def __init__(self, parent: QWidget | None = None, spacing: int = 2) -> None:
        super().__init__(parent)
        self._items: list[QLayoutItem] = []
        self.setContentsMargins(0, 0, 0, 0)
        self.setSpacing(spacing)

    def addItem(self, item: QLayoutItem) -> None:
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int) -> QLayoutItem | None:
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index: int) -> QLayoutItem | None:
        return self._items.pop(index) if 0 <= index < len(self._items) else None

    def expandingDirections(self) -> Qt.Orientation:
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        return self._place(QRect(0, 0, width, 0), apply=False)

    def setGeometry(self, rect: QRect) -> None:
        super().setGeometry(rect)
        self._place(rect, apply=True)

    def sizeHint(self) -> QSize:
        return self.minimumSize()

    def minimumSize(self) -> QSize:
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        return size

    def _place(self, rect: QRect, *, apply: bool) -> int:
        x, y, row = rect.x(), rect.y(), 0
        gap = self.spacing()
        for item in self._items:
            widget = item.widget()
            if widget is not None and widget.isHidden():
                continue
            hint = item.sizeHint()
            if x > rect.x() and x + hint.width() > rect.right() + 1:
                x, y, row = rect.x(), y + row + gap, 0
            if apply:
                item.setGeometry(QRect(QPoint(x, y), hint))
            x += hint.width() + gap
            row = max(row, hint.height())
        return y + row - rect.y()


class _Bar(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.flow = FlowLayout(self)
        policy = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        return self.flow.heightForWidth(width)


class _SectionButton(QToolButton):
    def keyPressEvent(self, event: QKeyEvent) -> None:
        step = {Qt.Key.Key_Right: 1, Qt.Key.Key_Left: -1}.get(Qt.Key(event.key()))
        tabs = self.property("tabs")
        if step is None or not isinstance(tabs, SectionTabs):
            super().keyPressEvent(event)
            return
        tabs.step(step)


class ReflowArea(QScrollArea):
    """Holds one section. When the card is too narrow for a section built as columns
    side by side, the columns go one under the other (and the section scrolls) instead
    of squeezing what is beside the card or cutting the fields."""

    def __init__(self, page: QWidget) -> None:
        super().__init__()
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.viewport().setAutoFillBackground(False)
        page.setAutoFillBackground(False)
        self.setWidget(page)
        layout = page.layout()
        sideways = (QBoxLayout.Direction.LeftToRight, QBoxLayout.Direction.RightToLeft)
        self.box = (
            layout if isinstance(layout, QBoxLayout) and layout.direction() in sideways else None
        )
        self.wide = 0  # the width the columns need side by side

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self.reflow()

    def reflow(self) -> None:
        box, page = self.box, self.widget()
        if box is None or page is None:
            return
        if box.direction() == QBoxLayout.Direction.LeftToRight:
            self.wide = page.minimumSizeHint().width()
        narrow = self.viewport().width() < self.wide
        wanted = QBoxLayout.Direction.TopToBottom if narrow else QBoxLayout.Direction.LeftToRight
        if box.direction() != wanted:
            box.setDirection(wanted)


class SectionTabs(QWidget):
    currentChanged = Signal(int)

    def __init__(self) -> None:
        super().__init__()
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(6)
        self.bar = _Bar()
        box.addWidget(self.bar)
        self.stack = QStackedWidget()
        box.addWidget(self.stack, 1)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.buttons: list[QToolButton] = []
        self.pages: list[QWidget] = []

    def setDocumentMode(self, _on: bool) -> None:
        """Nothing to do: kept so the cards can treat this like a ``QTabWidget``."""

    def addTab(self, widget: QWidget, title: str) -> int:
        index = self.stack.addWidget(ReflowArea(widget))
        self.pages.append(widget)
        button = _SectionButton()
        button.setObjectName("sectionTab")
        button.setText(title)
        button.setCheckable(True)
        button.setProperty("tabs", self)
        button.setAccessibleName(title)
        button.clicked.connect(lambda _c=False, w=widget: self.setCurrentWidget(w))
        self.group.addButton(button)
        self.bar.flow.addWidget(button)
        self.buttons.append(button)
        if index == 0:
            button.setChecked(True)
        return index

    def count(self) -> int:
        return self.stack.count()

    def widget(self, index: int) -> QWidget | None:
        return self.pages[index] if 0 <= index < len(self.pages) else None

    def indexOf(self, widget: QWidget) -> int:
        return self.pages.index(widget) if widget in self.pages else -1

    def currentIndex(self) -> int:
        return self.stack.currentIndex()

    def currentWidget(self) -> QWidget | None:
        return self.widget(self.stack.currentIndex())

    def tabText(self, index: int) -> str:
        return self.buttons[index].text() if 0 <= index < len(self.buttons) else ""

    def setTabText(self, index: int, text: str) -> None:
        if 0 <= index < len(self.buttons):
            self.buttons[index].setText(text)
            self.buttons[index].setAccessibleName(text)
            self.bar.flow.invalidate()
            self.bar.updateGeometry()

    def setTabToolTip(self, index: int, text: str) -> None:
        if 0 <= index < len(self.buttons):
            self.buttons[index].setToolTip(text)

    def setCurrentWidget(self, widget: QWidget) -> None:
        self.setCurrentIndex(self.indexOf(widget))

    def setCurrentIndex(self, index: int) -> None:
        if not 0 <= index < self.stack.count():
            return
        self.buttons[index].setChecked(True)
        if index != self.stack.currentIndex():
            self.stack.setCurrentIndex(index)
            self.currentChanged.emit(index)

    def step(self, by: int) -> None:
        """The next (1) or previous (-1) section, with the keyboard focus on it."""
        index = (self.currentIndex() + by) % max(self.count(), 1)
        self.setCurrentIndex(index)
        self.buttons[index].setFocus()
