"""Storage volumes tab of the Servers and configuration page: the volumes of the
mailbox server Diamante is connected to, in a table, with create, modify, make
current and delete as confirmed plans."""

from __future__ import annotations

from typing import Any

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QLineEdit,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from diamante.core.i18n import t
from diamante.core.values import human_size
from diamante.modules.servers import volumes
from diamante.qt.dialogs import Dialog, ask_line
from diamante.qt.page import fit_columns, item_data, make_tree, mark, tree_item
from diamante.qt.widgets import StatusLabel, add_row, muted

KB = 1024


class VolumeDialog(Dialog):
    """``values`` = (name, rootpath, type, compress, threshold in bytes) or None."""

    def __init__(self, parent: QWidget | None, volume: volumes.Volume | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(t("vol.edit") if volume else t("vol.new"))
        self.values: tuple[str, str, int, bool, int] | None = None
        form = QFormLayout(self)
        self.name = QLineEdit(volume.name if volume else "")
        add_row(form, t("vol.col.name"), self.name)
        self.kind = QComboBox()
        for kind in volumes.TYPES:
            self.kind.addItem(t(f"vol.type.{kind}"), kind)
        if volume:
            self.kind.setCurrentIndex(max(self.kind.findData(volume.type), 0))
            self.kind.setEnabled(False)  # the type of a volume is not changed
        add_row(form, t("vol.col.type"), self.kind)
        self.path = QLineEdit(volume.rootpath if volume else "")
        self.path.setPlaceholderText(t("vol.path_hint"))
        add_row(form, t("vol.col.path"), self.path)
        self.compress = QCheckBox(t("attrtree.on"))
        self.compress.setChecked(bool(volume and volume.compress))
        add_row(form, t("vol.col.compress"), self.compress)
        self.threshold = QSpinBox()
        self.threshold.setRange(0, 1024 * 1024)
        self.threshold.setSuffix(" KB")
        self.threshold.setValue((volume.threshold if volume else 4096) // KB)
        add_row(form, t("vol.col.threshold"), self.threshold)
        note = muted(t("vol.dialog_note"))
        note.setWordWrap(True)
        form.addRow(note)
        self.error = StatusLabel()
        form.addRow(self.error)
        from diamante.modules.accounts.qt import _buttons

        buttons = _buttons(self, "account.f.build")
        buttons.accepted.connect(self.collect)
        form.addRow(buttons)
        self.setMinimumWidth(480)

    def collect(self) -> None:
        kind = int(self.kind.currentData())
        threshold = self.threshold.value() * KB
        try:
            name, path = volumes._checked(self.name.text(), self.path.text(), kind, threshold)
        except ValueError as exc:
            self.error.set("danger", str(exc))
            return
        self.values = (name, path, kind, self.compress.isChecked(), threshold)
        self.accept()


class VolumesTab(QWidget):
    """``page``: the Servers page (``start``, ``client``, ``runner``, ``status``)."""

    def __init__(self, page: Any) -> None:
        super().__init__()
        self.page = page
        self.volumes: list[volumes.Volume] = []
        box = QVBoxLayout(self)
        host = page.profile.host if page.profile is not None else ""
        note = muted(t("vol.note", host=host))
        note.setWordWrap(True)
        box.addWidget(note)
        box.addLayout(
            page.row(
                page.primary(page.button("vol.read", self.load)),
                page.button("vol.new", self.new),
                page.button("vol.edit", self.edit),
                page.button("vol.make_current", self.make_current),
                page.danger(page.button("vol.delete", self.delete)),
            )
        )
        self.tree = make_tree(
            [
                t("vol.col.name"),
                t("vol.col.type"),
                t("vol.col.path"),
                t("vol.col.compress"),
                t("vol.col.threshold"),
                t("vol.col.current"),
            ],
            empty=t("vol.press_read"),
        )
        self.tree.setAccessibleName(t("vol.tab"))
        self.tree.itemActivated.connect(lambda _i, _c: self.edit())
        box.addWidget(self.tree, 1)

    def load(self) -> None:
        if self.page.busy or self.page.profile is None:
            return

        def work() -> list[volumes.Volume]:
            try:
                return volumes.list_volumes(self.page.client())
            except Exception:
                self.page.drop_client()
                raise

        self.page.start(work, self.listed, text=t("vol.reading"), failed_key="queue.error")

    def listed(self, found: list[volumes.Volume]) -> None:
        self.volumes = found
        self.tree.clear()
        for v in found:
            row = (
                v.name,
                v.type_text,
                v.rootpath,
                t("report.yes") if v.compress else t("report.no"),
                human_size(v.threshold),
                t("vol.current") if v.current else "",
            )
            self.tree.addTopLevelItem(mark(tree_item(row, v.id), None))
        fit_columns(self.tree)
        self.page.status.set("ok", t("vol.listed", count=len(found)))

    def _chosen(self) -> volumes.Volume | None:
        items = self.tree.selectedItems()
        chosen = item_data(items[0]) if len(items) == 1 else None
        found = next((v for v in self.volumes if v.id == chosen), None)
        if found is None and not self.page.busy:
            self.page.status.set("warning", t("vol.choose"))
        return found

    def _build(self, make: Any) -> None:
        self.page.runner.build(make, reload=None, after=self.load)

    def new(self) -> None:
        if self.page.busy or self.page.profile is None:
            return
        dialog = VolumeDialog(self)
        if dialog.exec() != QDialog.DialogCode.Accepted or dialog.values is None:
            return
        name, path, kind, compress, threshold = dialog.values
        self._build(
            lambda c: volumes.plan_create(
                name, path, kind, compress, threshold, volumes.list_volumes(c)
            )
        )

    def edit(self) -> None:
        volume = self._chosen()
        if volume is None:
            return
        dialog = VolumeDialog(self, volume)
        if dialog.exec() != QDialog.DialogCode.Accepted or dialog.values is None:
            return
        name, path, _kind, compress, threshold = dialog.values
        self._build(lambda _c: volumes.plan_modify(volume, name, path, compress, threshold))

    def make_current(self) -> None:
        volume = self._chosen()
        if volume is not None:
            self._build(lambda _c: volumes.plan_current(volume))

    def delete(self) -> None:
        volume = self._chosen()
        if volume is None:
            return
        typed = ask_line(self, t("dom.delete_title"), t("dom.delete_label", name=volume.name))
        if typed is None:
            return
        if typed.strip() != volume.name:
            self.page.status.set("warning", t("dom.delete_mismatch"))
            return
        self._build(lambda _c: volumes.plan_delete(volume))
