"""Health dashboard page (Qt). Read-only."""

from __future__ import annotations

import time
from datetime import datetime
from typing import Any

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QCheckBox, QGridLayout, QGroupBox, QLabel, QVBoxLayout, QWidget

from diamante.core.i18n import t
from diamante.modules.health.checks import CHECKS, CheckResult, Status, run_dashboard
from diamante.qt.outline import DataTable
from diamante.qt.page import STATUS_KIND, ModulePage
from diamante.qt.widgets import Badge, muted

AUTO_REFRESH_S = 60


def size(n: float) -> str:
    value = float(n)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{n} B"


# What a section shows: sentences on top, then an optional table (headers, rows).
Rows = list[tuple[list[object], str | None]]
View = tuple[list[str], list[str], Rows]


class Section(QGroupBox):
    """One box of the dashboard: a status badge, a sentence or two and a table."""

    def __init__(self, title_key: str) -> None:
        super().__init__(t(title_key))
        layout = QVBoxLayout(self)
        self.badge_holder = QVBoxLayout()
        layout.addLayout(self.badge_holder)
        self.hint = muted(t("health.not_read"))
        self.hint.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(self.hint, 1)
        self.headline = QLabel()
        self.headline.setWordWrap(True)
        self.headline.setTextFormat(Qt.TextFormat.PlainText)
        self.headline.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.headline.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.headline)
        self.table = DataTable([])
        self.table.setAccessibleName(t(title_key))
        layout.addWidget(self.table, 1)
        self.headline.setVisible(False)
        self.table.setVisible(False)
        self.filler = QWidget()  # keeps a short sentence at the top when there is no table
        layout.addWidget(self.filler, 1)
        self.filler.setVisible(False)
        self.badge: QLabel | None = None

    def show_result(self, status: Status | None, view: View) -> None:
        if self.badge is not None:
            self.badge_holder.removeWidget(self.badge)  # gone now, not at the next event
            self.badge.hide()
            self.badge.deleteLater()
            self.badge = None
        if status is not None:
            self.badge = Badge(
                STATUS_KIND[status.name] if status is not Status.UNKNOWN else "warning",
                t("health.status." + status.name),
            )
            self.badge_holder.addWidget(self.badge)
        sentences, headers, rows = view
        self.headline.setText("\n".join(sentences))
        self.headline.setVisible(bool(sentences))
        self.table.set_headers(headers)
        self.table.set_rows(rows)
        self.table.setVisible(bool(headers and rows))
        self.filler.setVisible(not self.table.isVisibleTo(self))
        self.hint.setVisible(False)

    def is_shown(self) -> bool:
        return not self.hint.isVisibleTo(self)

    def toPlainText(self) -> str:
        table = self.table.toPlainText() if self.table.isVisibleTo(self) else ""
        return "\n".join(x for x in (self.headline.text(), table) if x)


def level(percent: float, warn: float, crit: float) -> tuple[str, str | None]:
    """A fill level in words and its mark: critical, warning or normal."""
    if percent >= crit:
        return t("health.level.critical"), "danger"
    if percent >= warn:
        return t("health.level.warning"), "warning"
    return t("health.level.ok"), None


class HealthPage(ModulePage):
    def __init__(self, app: Any) -> None:
        super().__init__(app, "health.title")
        self._last_run = 0.0
        self.refresh_btn = self.primary(self.button("health.refresh", self.refresh))
        self.auto = QCheckBox(t("health.auto_refresh", seconds=AUTO_REFRESH_S))
        self.updated = QLabel(t("health.never_updated"))
        self.root.addLayout(self.row(self.refresh_btn, self.auto, self.updated))
        grid = QGridLayout()
        self.sections = {
            key: Section(f"health.section.{key}")
            for key in ("health", "services", "queue", "quota")
        }
        for section, (r, c) in zip(
            self.sections.values(), ((0, 0), (0, 1), (1, 0), (1, 1)), strict=True
        ):
            grid.addWidget(section, r, c)
        self.root.addLayout(grid, 1)
        self.status.set("info", t("health.press_refresh"))
        self.root.addWidget(self.status)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(1000)

    def quick_actions(self) -> list[tuple[str, Any]]:
        return [(t("qt.quick.health"), self.refresh)]

    def refresh(self) -> None:
        profile = self.profile
        if profile is None or self.busy:
            return
        password = self.guard(self.password)
        if password is None:
            return
        self._last_run = time.monotonic()
        self.updated.setText(t("health.loading"))
        self.start(lambda: run_dashboard(profile, password), self.show_results)

    def _tick(self) -> None:
        if (
            self.auto.isChecked()
            and not self.busy
            and time.monotonic() - self._last_run >= AUTO_REFRESH_S
        ):
            self.refresh()

    def show_results(self, results: dict[str, CheckResult]) -> None:
        self.updated.setText(t("health.updated_at", time=datetime.now().strftime("%H:%M:%S")))
        self.status.clear_status()
        for check in CHECKS:
            result = results[check]
            renderer = getattr(self, f"render_{check}")
            view: View = (
                renderer(result)
                if result.status is not Status.UNKNOWN or result.details
                else ([result.summary], [], [])
            )
            self.sections[check].show_result(result.status, view)
        worst = max(results.values(), key=lambda r: r.status)
        if self.profile is not None:
            self.log(f"[{self.profile.name}] {worst.line()}")

    @staticmethod
    def render_health(r: CheckResult) -> View:
        healthy = r.details.get("healthy")
        return ([t("health.healthy") if healthy else t("health.unhealthy")], [], [])

    @staticmethod
    def render_services(r: CheckResult) -> View:
        services = r.details.get("services", [])
        down = [s for s in services if not s["running"]]
        sentence = t("health.services_summary", down=len(down), total=len(services))
        ordered = sorted(services, key=lambda s: (s["running"], s["server"], s["service"]))
        rows: Rows = [
            (
                [
                    s["service"],
                    s["server"],
                    ("✔ " + t("health.svc.running"))
                    if s["running"]
                    else ("✖ " + t("health.svc.down")),
                ],
                None if s["running"] else "danger",
            )
            for s in ordered
        ]
        headers = [t("health.col.service"), t("health.col.server"), t("health.col.state")]
        return [sentence], headers, rows

    def render_queue(self, r: CheckResult) -> View:
        assert self.profile is not None
        th = self.profile.thresholds
        sentence = t("health.queue_thresholds", warn=th.queue_warn, crit=th.queue_crit)
        servers = r.details.get("servers", [])
        names = sorted({q for s in servers if not s.get("error") for q in s["queues"]})
        headers = [
            t("health.col.server"),
            t("health.col.total"),
            *(
                t(f"queue.kind.{q}") if t(f"queue.kind.{q}") != f"queue.kind.{q}" else q
                for q in names
            ),
        ]
        rows: Rows = []
        for server in servers:
            if server.get("error"):
                rows.append(
                    (
                        [
                            server["server"],
                            "? " + t("health.not_read_error", error=server["error"]),
                        ],
                        "danger",
                    )
                )
                continue
            total = server["total"]
            kind = (
                "danger"
                if total >= th.queue_crit
                else "warning"
                if total >= th.queue_warn
                else None
            )
            rows.append(
                ([server["server"], total, *(server["queues"].get(q, 0) for q in names)], kind)
            )
        return [sentence], headers, rows

    def render_quota(self, r: CheckResult) -> View:
        assert self.profile is not None
        th = self.profile.thresholds
        errors = [t("health.not_read_error", error=e) for e in r.details.get("errors", [])]
        if r.details.get("unlimited"):  # no limit to compare with: the largest instead
            rows: Rows = [
                ([acc["name"], size(acc["used"])], None) for acc in r.details.get("largest", [])
            ]
            sentences = [t("health.quota_unlimited")]
            if rows:
                sentences.append(t("health.quota_largest"))
            headers = [t("health.col.mailbox"), t("health.col.used")]
            return sentences + errors, headers, rows
        rows = []
        for acc in r.details.get("accounts", []):
            words, kind = level(acc["percent"], th.quota_warn_pct, th.quota_crit_pct)
            icon = {"danger": "✖ ", "warning": "⚠ "}.get(kind or "", "")
            rows.append(
                (
                    [
                        acc["name"],
                        f"{acc['percent']:.1f}%",
                        size(acc["used"]),
                        size(acc["limit"]),
                        icon + words,
                    ],
                    kind,
                )
            )
        headers = [
            t("health.col.mailbox"),
            t("health.col.percent"),
            t("health.col.used"),
            t("health.col.limit"),
            t("health.col.level"),
        ]
        sentence = t("health.quota_thresholds", warn=th.quota_warn_pct, crit=th.quota_crit_pct)
        return [sentence, *errors], headers, rows
