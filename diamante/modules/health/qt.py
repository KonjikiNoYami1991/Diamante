"""Health dashboard page (Qt). Read-only."""

from __future__ import annotations

import time
from datetime import datetime
from typing import Any

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QCheckBox, QGridLayout, QGroupBox, QLabel, QVBoxLayout

from diamante.core.i18n import t
from diamante.modules.health.checks import CHECKS, CheckResult, Status, run_dashboard
from diamante.qt.page import STATUS_KIND, ModulePage
from diamante.qt.widgets import Badge, ReadOnlyText, muted

AUTO_REFRESH_S = 60


def size(n: float) -> str:
    value = float(n)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{n} B"


class Section(QGroupBox):
    def __init__(self, title_key: str) -> None:
        super().__init__(t(title_key))
        layout = QVBoxLayout(self)
        self.badge_holder = QVBoxLayout()
        layout.addLayout(self.badge_holder)
        self.hint = muted(t("health.not_read"))
        self.hint.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(self.hint, 1)
        self.text = ReadOnlyText(wrap=True)
        self.text.setAccessibleName(t(title_key))
        layout.addWidget(self.text, 1)
        self.text.setVisible(False)
        self.badge: QLabel | None = None

    def show_result(self, status: Status | None, lines: list[str]) -> None:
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
        self.text.set_lines(lines)
        self.hint.setVisible(False)
        self.text.setVisible(True)


class HealthPage(ModulePage):
    def __init__(self, app: Any) -> None:
        super().__init__(app, "health.title")
        self._last_run = 0.0
        self.refresh_btn = self.button("health.refresh", self.refresh)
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
            lines = (
                renderer(result)
                if result.status is not Status.UNKNOWN or result.details
                else [result.summary]
            )
            self.sections[check].show_result(result.status, lines)
        worst = max(results.values(), key=lambda r: r.status)
        if self.profile is not None:
            self.log(f"[{self.profile.name}] {worst.line()}")

    @staticmethod
    def render_health(r: CheckResult) -> list[str]:
        return [t("health.healthy") if r.details.get("healthy") else t("health.unhealthy")]

    @staticmethod
    def render_services(r: CheckResult) -> list[str]:
        services = r.details.get("services", [])
        down = [s for s in services if not s["running"]]
        lines = [t("health.services_summary", down=len(down), total=len(services))]
        lines += [f"✖ {s['service']} @ {s['server']}" for s in down]
        if not down and services:
            by_server: dict[str, int] = {}
            for s in services:
                by_server[s["server"]] = by_server.get(s["server"], 0) + 1
            lines += [f"✔ {server}: {n}" for server, n in sorted(by_server.items())]
        return lines

    def render_queue(self, r: CheckResult) -> list[str]:
        assert self.profile is not None
        th = self.profile.thresholds
        lines = [t("health.queue_thresholds", warn=th.queue_warn, crit=th.queue_crit)]
        for server in r.details.get("servers", []):
            if server.get("error"):
                lines.append(f"? {server['server']}: {server['error']}")
                continue
            parts = ", ".join(f"{k} {v}" for k, v in sorted(server["queues"].items()))
            lines.append(f"{server['server']}: {server['total']}  ({parts})")
        return lines

    def render_quota(self, r: CheckResult) -> list[str]:
        assert self.profile is not None
        th = self.profile.thresholds
        lines = [t("health.quota_thresholds", warn=th.quota_warn_pct, crit=th.quota_crit_pct)]
        for acc in r.details.get("accounts", []):
            mark = (
                "✖"
                if acc["percent"] >= th.quota_crit_pct
                else ("⚠" if acc["percent"] >= th.quota_warn_pct else " ")
            )
            lines.append(
                f"{mark} {acc['percent']:5.1f}%  {acc['name']}  "
                f"({size(acc['used'])} / {size(acc['limit'])})"
            )
        if r.details.get("unlimited"):  # no limit to compare with: the largest instead
            lines = [t("health.quota_unlimited")]
            largest = r.details.get("largest", [])
            if largest:
                lines.append(t("health.quota_largest"))
                lines += [f"  {size(acc['used']):>10}  {acc['name']}" for acc in largest]
        lines += [f"? {e}" for e in r.details.get("errors", [])]
        return lines
