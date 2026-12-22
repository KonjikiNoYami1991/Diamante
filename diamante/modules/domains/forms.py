"""Edit forms of the domain card (settings) and of the class of service card
(policies): one control per attribute, values in words, only what changed is sent."""

from __future__ import annotations

import re
import zoneinfo
from collections.abc import Callable, Mapping

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from diamante.core.i18n import t
from diamante.core.values import as_int
from diamante.modules.domains import api
from diamante.modules.domains.text import ENUM_VALUES, enum, status_text
from diamante.qt.widgets import add_row, muted

_DURATION = re.compile(r"^\s*(\d+)\s*(ms|[smhd])?\s*$")
UNITS = ("d", "h", "m", "s")
Getter = Callable[[], list[str]]
Setter = Callable[[list[str]], None]


class DurationField(QWidget):
    """A duration "{number}{unit}" as a number and a unit (days, hours, minutes,
    seconds); unknown forms are kept as they are until the administrator changes them."""

    def __init__(self) -> None:
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        self.number = QSpinBox()
        self.number.setRange(0, 1_000_000)
        self.unit = QComboBox()
        for unit in UNITS:
            self.unit.addItem(t(f"dom.unit_name.{unit}"), unit)
        row.addWidget(self.number)
        row.addWidget(self.unit)
        row.addStretch(1)
        self._raw = ""

    def set_value(self, value: str) -> None:
        self._raw = value
        m = _DURATION.match(value or "")
        number, unit = (int(m.group(1)), m.group(2) or "s") if m else (0, "d")
        if unit == "ms":  # shown in seconds
            number, unit = number // 1000, "s"
        self.number.setValue(number)
        self.unit.setCurrentIndex(max(self.unit.findData(unit), 0))

    def value(self) -> str:
        return f"{self.number.value()}{self.unit.currentData()}"

    def setAccessibleName(self, name: str) -> None:
        super().setAccessibleName(name)
        self.number.setAccessibleName(name)
        self.unit.setAccessibleName(name + " - " + t("dom.unit_label"))


def _column(box: QWidget) -> QVBoxLayout:
    """A group box at the top of its column (no stretched rows)."""
    column = QVBoxLayout()
    column.addWidget(box)
    column.addStretch(1)
    return column


def _text_box(height: int = 70) -> QPlainTextEdit:
    box = QPlainTextEdit()
    box.setTabChangesFocus(True)
    box.setMaximumHeight(height)
    return box


class AttrForm(QWidget):
    """A form of attribute fields; ``changed()`` gives only the attributes whose field
    now differs from what was shown."""

    def __init__(self) -> None:
        super().__init__()
        self.fields: dict[str, tuple[QWidget, Getter, Setter]] = {}
        self._shown: dict[str, list[str]] = {}

    def add(
        self, form: QFormLayout, attr: str, label: str, widget: QWidget, get: Getter, put: Setter
    ) -> None:
        if not label:  # drawn elsewhere by the form itself
            pass
        elif isinstance(widget, QCheckBox):
            widget.setAccessibleName(label)
            form.addRow("", widget)
        else:
            add_row(form, label + ":", widget)
        self.fields[attr] = (widget, get, put)

    def line(self, form: QFormLayout, attr: str, label: str) -> QLineEdit:
        field = QLineEdit()
        field.setClearButtonEnabled(True)
        self.add(
            form,
            attr,
            label,
            field,
            lambda: [field.text().strip()],
            lambda v: field.setText(", ".join(v)),
        )
        return field

    def notes(self, form: QFormLayout, attr: str, label: str) -> QPlainTextEdit:
        box = _text_box()
        self.add(
            form,
            attr,
            label,
            box,
            lambda: [box.toPlainText().strip()],
            lambda v: box.setPlainText("\n".join(v)),
        )
        return box

    def lines(self, form: QFormLayout, attr: str, label: str) -> QPlainTextEdit:
        """Many values, one per line."""
        box = _text_box()
        box.setPlaceholderText(t("dom.one_per_line"))
        self.add(
            form,
            attr,
            label,
            box,
            lambda: [x.strip() for x in box.toPlainText().splitlines() if x.strip()],
            lambda v: box.setPlainText("\n".join(v)),
        )
        return box

    def number(
        self, form: QFormLayout, attr: str, label: str, maximum: int = 100_000, zero: str = ""
    ) -> QSpinBox:
        """``zero``: what 0 means, shown in the box; 0 removes the attribute."""
        spin = QSpinBox()
        spin.setRange(0, maximum)
        if zero:
            spin.setSpecialValueText(zero)
        self.add(
            form,
            attr,
            label,
            spin,
            lambda: [str(spin.value())] if spin.value() or not zero else [],
            lambda v: spin.setValue(as_int(v[0] if v else "0", 0)),
        )
        return spin

    def check(self, form: QFormLayout, attr: str, label: str) -> QCheckBox:
        box = QCheckBox(label)
        self.add(
            form,
            attr,
            label,
            box,
            lambda: ["TRUE" if box.isChecked() else "FALSE"],
            lambda v: box.setChecked(bool(v) and v[0].upper() == "TRUE"),
        )
        return box

    def duration(self, form: QFormLayout, attr: str, label: str) -> DurationField:
        field = DurationField()
        self.add(
            form,
            attr,
            label,
            field,
            lambda: [field.value()],
            lambda v: field.set_value(v[0] if v else ""),
        )
        return field

    def choice(
        self, form: QFormLayout, attr: str, label: str, options: list[tuple[str, str]]
    ) -> QComboBox:
        """``options``: (value, words); the value "" means not set."""
        combo = QComboBox()

        def put(values: list[str]) -> None:
            combo.clear()
            for value, words in options:
                combo.addItem(words, value)
            current = values[0] if values else ""
            if combo.findData(current) < 0:  # a value Diamante does not know: kept
                combo.addItem(current, current)
            combo.setCurrentIndex(combo.findData(current))

        self.add(
            form,
            attr,
            label,
            combo,
            lambda: [combo.currentData()] if combo.currentData() else [],
            put,
        )
        return combo

    def show(self, attrs: Mapping[str, list[str]]) -> None:
        for attr, (_w, get, put) in self.fields.items():
            put(list(attrs.get(attr, [])))
            self._shown[attr] = get()

    def changed(self) -> dict[str, list[str]]:
        out = {}
        for attr, (_w, get, _p) in self.fields.items():
            now = get()
            if now != self._shown.get(attr):
                out[attr] = now
        return out


class DomainForm(AttrForm):
    """The settings of a domain (``zimbraDomainType`` is shown, not changed)."""

    def __init__(self, save: QWidget) -> None:
        super().__init__()
        outer = QHBoxLayout(self)
        left = QGroupBox(t("dom.form.general"))
        form = QFormLayout(left)
        self.type_label = QLabel()
        form.addRow(t("dom.set.zimbraDomainType") + ":", self.type_label)
        self.line(form, "description", t("dom.set.description"))
        self.choice(
            form,
            "zimbraDomainStatus",
            t("dom.set.zimbraDomainStatus"),
            [(s, status_text(s)) for s in api.STATUSES],
        )
        self.default_cos = QComboBox()
        self.add(
            form,
            "zimbraDomainDefaultCOSId",
            t("dom.set.zimbraDomainDefaultCOSId"),
            self.default_cos,
            lambda: [self.default_cos.currentData()] if self.default_cos.currentData() else [],
            self._put_default,
        )
        self.choice(
            form,
            "zimbraGalMode",
            t("dom.set.zimbraGalMode"),
            [("", t("dom.form.not_set"))]
            + [(v, enum("zimbraGalMode", v)) for v in ENUM_VALUES["zimbraGalMode"]],
        )
        self.tz = QComboBox()
        self.tz.setEditable(True)
        self.tz.addItem("", "")
        for name in sorted(zoneinfo.available_timezones()):
            self.tz.addItem(name, name)
        self.add(
            form,
            "zimbraPrefTimeZoneId",
            t("dom.set.zimbraPrefTimeZoneId"),
            self.tz,
            lambda: [self.tz.currentText().strip()] if self.tz.currentText().strip() else [],
            lambda v: self.tz.setCurrentText(v[0] if v else ""),
        )
        self.notes(form, "zimbraNotes", t("dom.set.zimbraNotes"))
        form.addRow(save)
        right = QGroupBox(t("dom.form.limits"))
        rform = QFormLayout(right)
        self.number(
            rform,
            "zimbraDomainMaxAccounts",
            t("dom.set.zimbraDomainMaxAccounts"),
            zero=t("dom.form.no_limit"),
        )
        self.cos_box = QWidget()
        self.cos_form = QFormLayout(self.cos_box)
        self.cos_form.setContentsMargins(0, 0, 0, 0)
        self.cos_spins: dict[str, QSpinBox] = {}
        rform.addRow(QLabel(t("dom.set.zimbraDomainCOSMaxAccounts") + ":"))
        rform.addRow(self.cos_box)
        self.add(
            rform, "zimbraDomainCOSMaxAccounts", "", QWidget(), self._get_cos_max, self._put_cos_max
        )
        self.lines(rform, "zimbraVirtualHostname", t("dom.set.zimbraVirtualHostname"))
        self.line(rform, "zimbraPublicServiceHostname", t("dom.set.zimbraPublicServiceHostname"))
        self.choice(
            rform,
            "carbonioPublicFreeBusyAllowed",
            t("dom.set.carbonioPublicFreeBusyAllowed"),
            [("", t("dom.form.not_set")), ("TRUE", t("report.yes")), ("FALSE", t("report.no"))],
        )
        outer.addLayout(_column(left), 1)
        outer.addLayout(_column(right), 1)
        self._cos: list[api.Cos] = []
        self._cos_order: list[str] = []

    def show_domain(self, domain: api.Domain, cos: list[api.Cos]) -> None:
        self._cos = sorted(cos, key=lambda c: c.name.lower())
        while self.cos_form.rowCount():
            self.cos_form.removeRow(0)
        self.cos_spins = {}
        for c in self._cos:
            spin = QSpinBox()
            spin.setRange(0, 1_000_000)
            spin.setSpecialValueText(t("dom.form.no_limit"))
            add_row(self.cos_form, c.name + ":", spin)
            self.cos_spins[c.id] = spin
        kind = domain.get("zimbraDomainType") or "local"
        self.type_label.setText(enum("zimbraDomainType", kind))
        self.show(domain.attrs)

    def _put_default(self, values: list[str]) -> None:
        self.default_cos.clear()
        self.default_cos.addItem(t("dom.form.server_default"), "")
        for c in self._cos:
            self.default_cos.addItem(c.name, c.id)
        current = values[0] if values else ""
        if self.default_cos.findData(current) < 0:
            self.default_cos.addItem(current, current)
        self.default_cos.setCurrentIndex(self.default_cos.findData(current))

    def _put_cos_max(self, values: list[str]) -> None:
        self._cos_order = []
        for spin in self.cos_spins.values():
            spin.setValue(0)
        for value in values:
            cos_id, _s, limit = value.rpartition(":")
            if cos_id in self.cos_spins:
                self.cos_spins[cos_id].setValue(as_int(limit, 0))
                self._cos_order.append(cos_id)

    def _get_cos_max(self) -> list[str]:
        ids = self._cos_order + [i for i in self.cos_spins if i not in self._cos_order]
        return [f"{i}:{self.cos_spins[i].value()}" for i in ids if self.cos_spins[i].value()]


class CosForm(AttrForm):
    """The policies of a class of service."""

    def __init__(self, save: QWidget) -> None:
        super().__init__()
        outer = QHBoxLayout(self)
        left = QGroupBox(t("dom.form.password"))
        form = QFormLayout(left)
        self.line(form, "description", t("dom.pol.description"))
        self.number(
            form, "zimbraPasswordMinLength", t("dom.pol.zimbraPasswordMinLength"), maximum=128
        )
        self.number(form, "zimbraPasswordMaxAge", t("dom.pol.zimbraPasswordMaxAge"), maximum=3650)
        self.check(form, "zimbraPasswordLockoutEnabled", t("dom.pol.zimbraPasswordLockoutEnabled"))
        self.number(
            form,
            "zimbraPasswordLockoutMaxFailures",
            t("dom.pol.zimbraPasswordLockoutMaxFailures"),
            maximum=1000,
        )
        self.duration(
            form, "zimbraPasswordLockoutDuration", t("dom.pol.zimbraPasswordLockoutDuration")
        )
        form.addRow(muted(t("dom.form.lockout_zero")))
        self.notes(form, "zimbraNotes", t("dom.pol.zimbraNotes"))
        form.addRow(save)
        right_box = QWidget()
        right = QVBoxLayout(right_box)
        right.setContentsMargins(0, 0, 0, 0)
        keep = QGroupBox(t("dom.form.retention"))
        kform = QFormLayout(keep)
        for attr in (
            "zimbraMailMessageLifetime",
            "zimbraMailTrashLifetime",
            "zimbraMailSpamLifetime",
        ):
            self.duration(kform, attr, t(f"dom.pol.{attr}"))
        kform.addRow(muted(t("dom.form.lifetime_zero")))
        right.addWidget(keep)
        other = QGroupBox(t("dom.form.other"))
        oform = QFormLayout(other)
        self.check(
            oform, "zimbraFeatureMobileSyncEnabled", t("dom.pol.zimbraFeatureMobileSyncEnabled")
        )
        self.pool = QListWidget()
        self.pool.setMaximumHeight(110)
        self.add(
            oform,
            "zimbraMailHostPool",
            t("dom.pol.zimbraMailHostPool.named"),
            self.pool,
            self._get_pool,
            self._put_pool,
        )
        right.addWidget(other)
        right.addStretch(1)
        outer.addLayout(_column(left), 1)
        outer.addWidget(right_box, 1)
        self._servers: dict[str, str] = {}
        self._pool_order: list[str] = []

    def show_cos(self, cos: api.Cos, servers: Mapping[str, str]) -> None:
        self._servers = dict(servers)
        self.show(cos.attrs)

    def _put_pool(self, values: list[str]) -> None:
        self.pool.clear()
        self._pool_order = list(values)
        ids = list(dict.fromkeys([*values, *sorted(self._servers, key=self._servers.get)]))
        for server_id in ids:
            item = QListWidgetItem(self._servers.get(server_id, server_id))
            item.setData(Qt.ItemDataRole.UserRole, server_id)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(
                Qt.CheckState.Checked if server_id in values else Qt.CheckState.Unchecked
            )
            self.pool.addItem(item)

    def _get_pool(self) -> list[str]:
        return [
            self.pool.item(i).data(Qt.ItemDataRole.UserRole)
            for i in range(self.pool.count())
            if self.pool.item(i).checkState() == Qt.CheckState.Checked
        ]
