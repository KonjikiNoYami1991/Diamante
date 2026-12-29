"""Base of a module page in the Qt interface, and small helpers shared by pages."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

from PySide6.QtCore import SIGNAL, QEvent, QObject, QPoint, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QKeySequence, QPainter, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QMenu,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from diamante.core import paths, secrets, tables
from diamante.core.errors import DiamanteError
from diamante.core.i18n import t
from diamante.core.profiles import Profile
from diamante.core.redact import redact
from diamante.core.scope import scope_of
from diamante.core.soap import SoapClient
from diamante.core.writes import PlannedChange
from diamante.qt import confirm, theme
from diamante.qt.outline import OutlineView
from diamante.qt.widgets import StatusLabel, title_label
from diamante.qt.worker import run_in_background

# Extra right-click entries of a table: (label, action, changes_carbonio). Entries that
# change Carbonio must run through the page's confirmation flow; they are marked "…".
MenuEntry = tuple[str, Callable[[], None], bool]
MENU_ATTR = "_diamante_menu"

STATUS_KIND = {"OK": "ok", "WARNING": "warning", "CRITICAL": "danger", "UNKNOWN": "info"}


class ModulePage(QWidget):
    """``app`` is the main window (``current``, ``store``, ``log_line``, ``remember``...)."""

    def __init__(self, app: Any, title_key: str) -> None:
        super().__init__()
        self.app = app
        self.profile: Profile | None = getattr(app, "current", None)
        self.busy = False
        self.scope_note: StatusLabel | None = None
        self._busy_widgets: list[QWidget] = []
        self.root = QVBoxLayout(self)
        self.title_text = t(title_key)
        self.header = QHBoxLayout()  # the title, then the page's main buttons
        self.header.addWidget(title_label(self.title_text))
        self.header.addStretch(1)
        self.root.addLayout(self.header)
        self.status = StatusLabel()
        self._client: SoapClient | None = None
        self.dry_run: QCheckBox | None = None
        self.write_hint: StatusLabel | None = None

    # -- helpers -----------------------------------------------------------------
    def button(self, key: str, slot: Callable[[], Any], *, busy: bool = True) -> QPushButton:
        btn = QPushButton(t(key))
        btn.clicked.connect(lambda _checked=False: slot())
        if busy:
            self._busy_widgets.append(btn)
        return btn

    def row(self, *widgets: QWidget | None, stretch: bool = True) -> QHBoxLayout:
        box = QHBoxLayout()
        for w in widgets:
            if w is not None:
                box.addWidget(w)
        if stretch:
            box.addStretch(1)
        return box

    def set_busy(self, busy: bool, text: str = "") -> None:
        self.busy = busy
        for w in self._busy_widgets:
            w.setEnabled(not busy)
        if busy:
            self.status.set("busy", text or t("qt.working"))

    def password(self) -> Callable[[], str]:
        """Read the password now (GUI thread); the worker gets a closure."""
        assert self.profile is not None
        value = secrets.require_password(self.profile.id)
        return lambda: value

    def start(
        self,
        work: Callable[[], Any],
        done: Callable[[Any], None],
        *,
        text: str = "",
        failed_key: str = "qt.failed",
    ) -> bool:
        """Run ``work`` in the background; ``done(result)`` on success, an error otherwise."""
        if self.busy:
            return False
        self.set_busy(True, text)

        def finished(result: Any, error: BaseException | None) -> None:
            self.set_busy(False)
            if error is not None:
                message = t(failed_key, detail=str(redact(str(error))))
                hint = error_hint(error)
                self.status.set("danger", f"{message} {hint}".strip())
                return
            self.status.clear_status()
            done(result)

        run_in_background(self, work, finished)
        return True

    def guard(self, fn: Callable[[], Any]) -> Any:
        """Run ``fn`` on the GUI thread, turning known errors into a status line."""
        try:
            return fn()
        except (ValueError, DiamanteError) as exc:
            self.status.set("danger", str(redact(str(exc))))
            return None

    # -- server session --------------------------------------------------------
    def client(self) -> SoapClient:
        """Called only from the worker (one at a time): one login reused by the page."""
        if self._client is None:
            profile = self.profile
            assert profile is not None
            client = SoapClient(profile, lambda: secrets.require_password(profile.id))
            client.login()
            self._client = client
        return self._client

    def drop_client(self) -> None:
        """After an error the next operation logs in again."""
        self._client = None

    # -- write mode --------------------------------------------------------------
    @property
    def writable(self) -> bool:
        return bool(self.profile and self.profile.write_mode_enabled)

    def make_dry_run(self) -> QCheckBox:
        """Dry-run switch: forced on (and disabled) when the profile is read-only."""
        box = QCheckBox(t("write.dry_run"))
        box.setChecked(not self.writable)
        box.setEnabled(self.writable)
        self.dry_run = box
        return box

    def is_dry_run(self) -> bool:
        return not self.writable or self.dry_run is None or self.dry_run.isChecked()

    def add_scope_note(self) -> StatusLabel | None:
        """On a page that lists domains: a line saying a delegated admin sees only its
        own domains (or every domain, when its rights could not be read). Nothing for
        a global admin. Added to the page where it is called."""
        text = scope_of(self.profile).note()
        if text is None:
            return None
        label = StatusLabel()
        label.set("warning" if scope_of(self.profile).unknown else "info", text)
        label.setAccessibleName(t("scope.name"))
        self.root.addWidget(label)
        self.scope_note = label
        return label

    def read_only_hint(self, key: str) -> QWidget | None:
        if self.writable:
            return None
        hint = StatusLabel()
        hint.set("warning", t(key))
        return hint

    def write_bar(self, hint_key: str) -> QWidget:
        """The bar at the bottom of a page that writes: Dry run and, on a read-only
        profile, a short warning (the page's full explanation in its tooltip)."""
        bar = QWidget()
        bar.setObjectName("writeBar")
        row = QHBoxLayout(bar)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.make_dry_run())
        if not self.writable:
            hint = StatusLabel()
            hint.set("warning", t("write.read_only_short"))
            hint.setWordWrap(False)
            hint.setToolTip(t(hint_key))
            hint.setAccessibleDescription(t(hint_key))
            row.addWidget(hint)
            self.write_hint = hint
        row.addStretch(1)
        return bar

    def results_box(self) -> tuple[QGroupBox, OutlineView]:
        """ "Results" of the plans run from the page, one row per step with its outcome
        marked: hidden while empty, with Clear."""
        box = QGroupBox(t("qt.results"))
        layout = QVBoxLayout(box)
        text = OutlineView()
        text.setAccessibleName(t("qt.results"))
        layout.addWidget(text)
        clear = QPushButton(t("qt.clear_short"))
        clear.setAccessibleName(t("qt.clear_results"))
        clear.setToolTip(t("qt.clear_results"))
        clear.clicked.connect(lambda _c=False: text.clear())
        foot = QHBoxLayout()
        foot.addStretch(1)
        foot.addWidget(clear)
        layout.addLayout(foot)
        text.textChanged.connect(lambda: box.setVisible(bool(text.toPlainText())))
        box.setVisible(False)
        return box, text

    def ask_discard(self) -> bool:
        """Changes typed in a form and not saved yet: ask before they are lost
        (Cancel, the safe answer, is the default and Esc)."""
        from diamante.qt.dialogs import ask

        return ask(
            self,
            t("qt.unsaved.title"),
            t("qt.unsaved.text"),
            t("qt.unsaved.discard"),
            kind="warning",
        )

    def leave_ok(self, current: str | None, wanted: str, unsaved: bool) -> bool:
        """True when the page may show ``wanted`` instead of ``current``: always for
        the same object (a reload after saving), otherwise only without unsaved
        changes or when the administrator chooses to discard them."""
        if not unsaved or current is None or current.lower() == wanted.lower():
            return True
        return self.ask_discard()

    def primary(self, btn: QPushButton) -> QPushButton:
        """The main action of a page or form (filled with the accent colour)."""
        btn.setProperty("role", "primary")
        btn.setDefault(False)
        return btn

    def danger(self, btn: QPushButton) -> QPushButton:
        btn.setProperty("role", "danger")
        return btn

    def confirm_and_run(
        self,
        change: PlannedChange,
        work: Callable[[bool], Any],
        done: Callable[[Any, bool], None] | None = None,
    ) -> bool:
        """Confirmation dialog, then ``work(dry_run)`` in the background.

        ``done(result, dry_run)`` runs on success; the default shows the write result
        (``write.result.*``) and logs it.
        """
        if self.busy or self.profile is None:
            return False
        dry_run = self.is_dry_run()
        if not confirm.ask_confirmation(self, change, dry_run=dry_run):
            return False
        profile = self.profile

        def finished(result: Any) -> None:
            self.log(f"[{profile.name}] {change.summary}: {result}")
            if done is not None:
                done(result, dry_run)
            elif isinstance(result, str):
                self.status.set("ok", t(f"write.result.{result}"))

        def failed_safe() -> Any:
            try:
                return work(dry_run)
            except Exception:
                self._client = None
                raise

        return self.start(failed_safe, finished, text=t("qt.working"))

    def shutdown(self) -> None:
        """Called when the window closes or is rebuilt (e.g. another profile): stop
        long-running work. Most pages have nothing to stop."""

    def quick_actions(self) -> list[tuple[str, Callable[[], None]]]:
        """Shortcuts shown on the Overview page and in the command palette. A label that
        ends with "…" opens a dialog; anything that changes Carbonio still asks for
        confirmation in the page's own flow."""
        return []

    def log(self, line: str) -> None:
        if hasattr(self.app, "log_line"):
            self.app.log_line(line)


def error_hint(error: BaseException) -> str:
    """What to do about a failure, in words (the technical detail stays beside it)."""
    from diamante.core import errors

    for kind, key in (
        (errors.TlsError, "qt.hint.tls"),
        (errors.RequestTimeout, "qt.hint.timeout"),
        (errors.TransportError, "qt.hint.network"),
        (errors.AuthFailed, "qt.hint.auth"),
        (errors.AuthExpired, "qt.hint.expired"),
        (errors.PermissionDenied, "qt.hint.rights"),
        (errors.TwoFactorRequired, "qt.hint.two_factor"),
    ):
        if isinstance(error, kind):
            return t(key)
    return ""


class EmptyTree(QTreeWidget):
    """A table that says what to do while it is empty (never fake content inside it):
    ``empty_text`` is drawn in the middle, in the secondary text colour."""

    def __init__(self, empty_text: str = "") -> None:
        super().__init__()
        self.empty_text = empty_text or t("qt.table_empty")
        self.itemActivated.connect(lambda _item, _column: self._open_default())

    def _open_default(self) -> None:
        """Double click or Enter on a row: when the page gives the tree no action of
        its own, the first entry of its right-click menu that only reads (e.g. "Open
        account card") runs. Entries that change something never run this way."""
        if self.receivers(SIGNAL("itemActivated(QTreeWidgetItem*,int)")) > 1:
            return
        builder = getattr(self, MENU_ATTR, None)
        if builder is None:
            return
        for _label, slot, writes in builder():
            if not writes:
                slot()
                return

    def paintEvent(self, event: Any) -> None:
        super().paintEvent(event)
        if self.topLevelItemCount() or not self.empty_text:
            return
        painter = QPainter(self.viewport())
        painter.setPen(self.palette().color(self.palette().ColorRole.PlaceholderText))
        area = self.viewport().rect().adjusted(16, 16, -16, -16)
        flags = Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap
        painter.drawText(area, int(flags), self.empty_text)
        painter.end()


def make_tree(headers: list[str], *, multi: bool = False, empty: str = "") -> QTreeWidget:
    tree = EmptyTree(empty)
    tree.setHeaderLabels(headers)
    # a name for screen readers until the page gives a better one
    tree.setAccessibleName(t("qt.table_named", columns=", ".join(h for h in headers if h)))
    tree.setAlternatingRowColors(True)
    tree.setRootIsDecorated(False)
    tree.setUniformRowHeights(True)
    tree.setSelectionMode(
        QAbstractItemView.SelectionMode.ExtendedSelection
        if multi
        else QAbstractItemView.SelectionMode.SingleSelection
    )
    tree.header().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
    tree.header().setStretchLastSection(True)
    tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
    tree.customContextMenuRequested.connect(lambda pos: show_tree_menu(tree, pos))
    QShortcut(QKeySequence.StandardKey.Copy, tree, lambda: copy_selection(tree))
    return tree


def set_tree_menu(tree: QTreeWidget, builder: Callable[[], list[MenuEntry]]) -> None:
    """Page-specific right-click entries, computed when the menu opens (selection aware)."""
    setattr(tree, MENU_ATTR, builder)


def tree_menu(tree: QTreeWidget) -> QMenu:
    menu = QMenu(tree)
    builder = getattr(tree, MENU_ATTR, None)
    entries = builder() if builder is not None else []
    for label, slot, changes in entries:
        action = menu.addAction(label + ("…" if changes else ""))
        action.triggered.connect(lambda _c=False, s=slot: s())
    if entries:
        menu.addSeparator()
    copy = menu.addAction(t("qt.copy_rows"))
    copy.setShortcut(QKeySequence.StandardKey.Copy)
    copy.setEnabled(bool(tree.selectedItems()))
    copy.triggered.connect(lambda _c=False: copy_selection(tree))
    menu.addAction(t("qt.copy_all")).triggered.connect(lambda _c=False: copy_all(tree))
    menu.addSeparator()
    empty = not table_rows(tree)
    for fmt in tables.FORMATS:
        action = menu.addAction(t(f"qt.export_{fmt}"))
        action.setEnabled(not empty)
        action.triggered.connect(lambda _c=False, f=fmt: ask_export(tree, f))
    return menu


def show_tree_menu(tree: QTreeWidget, pos: QPoint) -> None:
    tree_menu(tree).exec(tree.viewport().mapToGlobal(pos))


def table_header(tree: QTreeWidget) -> list[str]:
    header = tree.headerItem()
    return [header.text(c) for c in range(tree.columnCount())]


def table_rows(tree: QTreeWidget) -> list[tables.Row]:
    """Every row as shown: hidden (filtered out) rows are left out, children keep
    their depth, also when their group is collapsed."""
    rows: list[tables.Row] = []

    def walk(item: QTreeWidgetItem, depth: int) -> None:
        if item.isHidden():
            return
        cells = tuple(item.text(c) for c in range(tree.columnCount()))
        visible_children = any(not item.child(i).isHidden() for i in range(item.childCount()))
        rows.append(tables.Row(cells, depth, visible_children))
        for i in range(item.childCount()):
            walk(item.child(i), depth + 1)

    for i in range(tree.topLevelItemCount()):
        walk(tree.topLevelItem(i), 0)
    return rows


def copy_all(tree: QTreeWidget) -> str:
    """Header and every visible row (children indented), tab separated."""
    lines = ["\t".join(table_header(tree))]
    for row in table_rows(tree):
        cells = list(row.cells)
        cells[0] = "  " * row.depth + cells[0]
        lines.append("\t".join(cells))
    text = "\n".join(lines)
    QApplication.clipboard().setText(text)
    return text


def table_title(tree: QTreeWidget) -> str:
    """The table's accessible name, else the title of the page it is on."""
    if tree.accessibleName():
        return tree.accessibleName()
    page = page_of_widget(tree)
    return page.title_text if page is not None else "Diamante"


def page_of_widget(widget: QWidget) -> ModulePage | None:
    parent = widget.parentWidget()
    while parent is not None and not isinstance(parent, ModulePage):
        parent = parent.parentWidget()
    return parent


def export_tree(tree: QTreeWidget, path: Path) -> Path:
    """Write the table as shown to ``path`` (.xlsx or .csv) and say so on the page."""
    rows = table_rows(tree)
    page = page_of_widget(tree)
    try:
        written = tables.export_table(path, table_title(tree), table_header(tree), rows)
    except (OSError, ValueError) as exc:
        if page is not None:
            page.status.set("danger", t("qt.export_failed", detail=str(exc)))
        raise
    if page is not None:
        page.status.set("ok", t("qt.exported", count=len(rows), path=str(written)))
    return written


def ask_export(tree: QTreeWidget, fmt: str) -> Path | None:
    suggested = paths.exports_dir() / f"{tables.file_stem(table_title(tree))}.{fmt}"
    chosen, _ = QFileDialog.getSaveFileName(
        tree, t(f"qt.export_{fmt}"), str(suggested), t(f"qt.export_filter_{fmt}")
    )
    if not chosen:
        return None
    path = Path(chosen)
    if path.suffix.lower() != f".{fmt}":
        path = path.with_name(path.name + f".{fmt}")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        return export_tree(tree, path)
    except (OSError, ValueError):
        return None  # already shown on the page


def tree_item(values: Iterable[object], data: object = None) -> QTreeWidgetItem:
    item = QTreeWidgetItem([str(v) for v in values])
    if data is not None:
        item.setData(0, Qt.ItemDataRole.UserRole, data)
    return item


def item_data(item: QTreeWidgetItem | None) -> Any:
    return None if item is None else item.data(0, Qt.ItemDataRole.UserRole)


def copy_selection(tree: QTreeWidget) -> str:
    lines = [
        "\t".join(item.text(c) for c in range(tree.columnCount())) for item in tree.selectedItems()
    ]
    text = "\n".join(lines)
    if text:
        QApplication.clipboard().setText(text)
    return text


FIT_ATTR = "_diamante_fit"
MIN_COLUMN = 44  # a column squeezed by its neighbours still shows a few letters
NAME_SHARE = 60  # per cent of the width the first column may take from the others
HEADING_ROOM = 96  # how much of a long heading is kept over short values


class _WidthFit(QObject):
    """Keeps the columns of a list inside its width (see :func:`keep_in_width`)."""

    def __init__(self, tree: QTreeWidget) -> None:
        super().__init__(tree)
        self.tree = tree
        tree.viewport().installEventFilter(self)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.Type.Resize:
            self.fit(tips=False)
        return False

    def fit(self, *, tips: bool = True) -> None:
        tree = self.tree
        header, count = tree.header(), tree.columnCount()
        room = tree.viewport().width()
        if count == 0 or room <= 0:
            return
        filled = tree.topLevelItemCount() > 0
        wants = []
        for c in range(count):
            head = header.sectionSizeHint(c)
            # a long heading over short values does not take room from the others
            head = min(head, HEADING_ROOM) if filled else head
            wants.append(max(tree.sizeHintForColumn(c), head, MIN_COLUMN))
        total = sum(wants)
        if total <= room or not filled:  # an empty list keeps its headings whole
            widths = list(wants)
            widths[0] += max(room - total, 0)  # the name takes what is left
        else:
            # the name first (up to most of the width), then the short columns whole;
            # the widest of the others are cut to one common width
            first = min(wants[0], room * NAME_SHARE // 100)
            others = wants[1:]
            cap, left = 0, room - first
            for done, want in enumerate(sorted(others)):
                cap = left // (len(others) - done)
                if want > cap:
                    break
                left -= want
            widths = [first] + [max(MIN_COLUMN, min(w, cap)) for w in others]
            widths[0] = max(MIN_COLUMN, widths[0] + room - sum(widths))
        for c, width in enumerate(widths):
            if tree.columnWidth(c) != width:
                tree.setColumnWidth(c, width)
        if tips:
            self.tips()

    def tips(self) -> None:
        """The whole text of every cell as its tooltip: a cut one can still be read."""
        tree = self.tree
        stack = [tree.topLevelItem(i) for i in range(tree.topLevelItemCount())]
        while stack:
            item = stack.pop()
            for c in range(tree.columnCount()):
                if item.text(c) and not item.toolTip(c):
                    item.setToolTip(c, item.text(c))
            stack += [item.child(i) for i in range(item.childCount())]


def keep_in_width(tree: QTreeWidget) -> None:
    """For a list beside an object card: its columns always fit its width, so it never
    scrolls sideways. Narrow columns keep their size, the first takes the rest; when
    there is not enough room the widest columns are cut and cut texts get a tooltip.
    ``fit_columns`` on such a list fits it again after it is filled."""
    tree.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    tree.header().setStretchLastSection(False)
    tree.header().setMinimumSectionSize(MIN_COLUMN)
    tree.setTextElideMode(Qt.TextElideMode.ElideRight)
    fit = _WidthFit(tree)
    setattr(tree, FIT_ATTR, fit)
    fit.fit()


def fit_columns(tree: QTreeWidget, max_width: int = 420) -> None:
    fit = getattr(tree, FIT_ATTR, None)
    if isinstance(fit, _WidthFit):
        fit.fit()
        return
    for c in range(tree.columnCount()):
        tree.resizeColumnToContents(c)
        if tree.columnWidth(c) > max_width:
            tree.setColumnWidth(c, max_width)


def text_brush(kind: str) -> QBrush:
    """Text colour of a problem row ("danger" or "warning"), from the current theme (the
    pairs are WCAG AA tested). Always pair it with words: colour is never the only cue."""
    palette = theme.current()
    return QBrush(QColor(palette.danger_text if kind == "danger" else palette.warning_text))


def mark(item: QTreeWidgetItem, kind: str | None) -> QTreeWidgetItem:
    if kind:
        brush = text_brush(kind)
        for c in range(item.columnCount()):
            item.setForeground(c, brush)
    return item


def add_group(
    tree: QTreeWidget,
    title: str,
    rows: Iterable[tuple[Iterable[object], object, str | None]],
    *,
    expanded: bool = True,
    needle: str = "",
) -> int:
    """A bold parent row "title (n)" with one child per row (values, data, mark kind);
    rows not containing ``needle`` (lowercase) are left out. Returns how many were added."""
    kept = [
        (list(values), data, kind)
        for values, data, kind in rows
        if not needle or needle in " ".join(str(v) for v in values).lower()
    ]
    if not kept:
        return 0
    parent = QTreeWidgetItem([f"{title} ({len(kept)})"])
    font = QFont(tree.font())
    font.setBold(True)
    parent.setFont(0, font)
    tree.addTopLevelItem(parent)
    parent.setFirstColumnSpanned(True)
    for values, data, kind in kept:
        parent.addChild(mark(tree_item(values, data), kind))
    parent.setExpanded(expanded)
    return len(kept)
