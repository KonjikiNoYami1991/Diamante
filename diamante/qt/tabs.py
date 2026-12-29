"""Sections of an object card: one rounded button per section, wrapping onto more
rows when they do not fit, so none is ever cut off or hidden behind scroll arrows.
A card with many sections (the account) lists them down its left side instead, under
group headings (:meth:`SectionTabs.set_side`, :meth:`SectionTabs.add_group`).

:class:`SectionTabs` offers the part of ``QTabWidget`` the cards use (``addTab``,
``setTabText``, ``setCurrentIndex``, ``currentChanged``...). Left / Right (Up / Down
in a side list) move between the sections, like in a tab bar.
"""

from __future__ import annotations

from PySide6.QtCore import QPoint, QRect, QSize, Qt, Signal
from PySide6.QtGui import QFontMetrics, QKeyEvent, QResizeEvent
from PySide6.QtWidgets import (
    QAbstractButton,
    QBoxLayout,
    QButtonGroup,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLayout,
    QLayoutItem,
    QPushButton,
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


_STEPS = {Qt.Key.Key_Right: 1, Qt.Key.Key_Left: -1, Qt.Key.Key_Down: 1, Qt.Key.Key_Up: -1}


def _step_of(button: QAbstractButton, event: QKeyEvent) -> bool:
    """Move to the next / previous section with the arrow keys."""
    step = _STEPS.get(Qt.Key(event.key()))
    tabs = button.property("tabs")
    if step is None or not isinstance(tabs, SectionTabs):
        return False
    tabs.step(step)
    return True


class _SectionButton(QToolButton):
    def keyPressEvent(self, event: QKeyEvent) -> None:
        if not _step_of(self, event):
            super().keyPressEvent(event)


class _SideButton(QPushButton):
    """A section in the side list (a push button: its text can be left aligned)."""

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if not _step_of(self, event):
            super().keyPressEvent(event)


class ReflowArea(QScrollArea):
    """Holds one section and fits it to the width of the card, instead of squeezing
    what is beside the card or cutting the fields. In steps, as the card gets narrower:
    columns built side by side go one under the other, then the labels of the forms
    go above their fields. The section scrolls only when even that is not enough."""

    WIDE, STACKED, WRAPPED = 0, 1, 2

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
        self.state = self.WIDE
        self.need: dict[int, int] = {}  # the width each step needs, once measured

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self.reflow()

    def _forms(self) -> list[QFormLayout]:
        page = self.widget()
        return page.findChildren(QFormLayout) if page is not None else []

    def _apply(self, state: int) -> None:
        if state == self.state:
            return
        self.state = state
        if self.box is not None:
            stacked = state >= self.STACKED
            self.box.setDirection(
                QBoxLayout.Direction.TopToBottom if stacked else QBoxLayout.Direction.LeftToRight
            )
        policy = (
            QFormLayout.RowWrapPolicy.WrapAllRows
            if state == self.WRAPPED
            else QFormLayout.RowWrapPolicy.DontWrapRows
        )
        for form in self._forms():
            form.setRowWrapPolicy(policy)

    def _measure(self) -> int:
        page = self.widget()
        width = page.minimumSizeHint().width() if page is not None else 0
        self.need[self.state] = width
        return width

    def reflow(self) -> None:
        if self.widget() is None:
            return
        room = self.viewport().width()
        self._measure()
        target = self.state
        while target > self.WIDE and room >= self.need.get(target - 1, room + 1):
            target -= 1  # a wider step is known to fit again
        self._apply(target)
        while self.state < self.WRAPPED and room < self._measure():
            self._apply(self.state + 1)

    @property
    def wide(self) -> int:
        """The width the section needs with its columns side by side."""
        return self.need.get(self.WIDE, 0)


class SectionTabs(QWidget):
    currentChanged = Signal(int)

    def __init__(self) -> None:
        super().__init__()
        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(0, 0, 0, 0)
        self.box.setSpacing(6)
        self.bar = _Bar()
        self.box.addWidget(self.bar)
        self.stack = QStackedWidget()
        self.box.addWidget(self.stack, 1)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.buttons: list[QAbstractButton] = []
        self.pages: list[QWidget] = []
        self.side: QScrollArea | None = None
        self.side_box: QVBoxLayout | None = None

    def set_side(self) -> None:
        """List the sections down the left side, for a card with many of them. Call it
        before the first ``addTab``; ``add_group`` then puts a heading in the list."""
        if self.side is not None or self.buttons:
            return
        self.bar.hide()
        self.box.removeWidget(self.stack)
        row = QHBoxLayout()
        row.setSpacing(12)
        self.side = QScrollArea()
        self.side.setObjectName("sectionList")
        self.side.setWidgetResizable(True)
        self.side.setFrameShape(QFrame.Shape.NoFrame)
        self.side.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.side.viewport().setAutoFillBackground(False)
        holder = QWidget()
        holder.setAutoFillBackground(False)
        self.side_box = QVBoxLayout(holder)
        self.side_box.setContentsMargins(0, 0, 6, 0)
        self.side_box.setSpacing(1)
        self.side_box.addStretch(1)
        self.side.setWidget(holder)
        row.addWidget(self.side)
        row.addWidget(self.stack, 1)
        self.box.addLayout(row, 1)

    def add_group(self, title: str) -> None:
        """A heading above the sections added next (side list only)."""
        if self.side_box is None:
            return
        label = QLabel(title)
        label.setObjectName("sectionGroup")
        self.side_box.insertWidget(self.side_box.count() - 1, label)

    def _fit_side(self) -> None:
        """Wide enough for the longest section in bold, so that choosing one never
        moves the others."""
        if self.side is None or self.side_box is None:
            return
        width = 0
        for button in self.buttons:
            font = button.font()
            font.setBold(True)
            width = max(width, QFontMetrics(font).horizontalAdvance(button.text()))
        bar = self.side.verticalScrollBar().sizeHint().width()
        self.side.setFixedWidth(min(width + 34 + bar, 240))

    def setDocumentMode(self, _on: bool) -> None:
        """Nothing to do: kept so the cards can treat this like a ``QTabWidget``."""

    def addTab(self, widget: QWidget, title: str) -> int:
        index = self.stack.addWidget(ReflowArea(widget))
        self.pages.append(widget)
        button: QAbstractButton = _SectionButton() if self.side_box is None else _SideButton()
        button.setObjectName("sectionTab" if self.side_box is None else "sectionSide")
        button.setText(title)
        button.setCheckable(True)
        button.setProperty("tabs", self)
        button.setAccessibleName(title)
        button.clicked.connect(lambda _c=False, w=widget: self.setCurrentWidget(w))
        self.group.addButton(button)
        self.buttons.append(button)
        if self.side_box is None:
            self.bar.flow.addWidget(button)
        else:
            self.side_box.insertWidget(self.side_box.count() - 1, button)
            self._fit_side()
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
            self._fit_side()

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
