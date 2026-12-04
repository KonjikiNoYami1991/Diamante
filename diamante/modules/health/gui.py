"""Health dashboard tab (CustomTkinter). Read-only."""

from __future__ import annotations

import time
from datetime import datetime
from typing import Any

import customtkinter as ctk

from diamante.core import secrets
from diamante.core.i18n import t
from diamante.gui import themes
from diamante.gui.util import run_in_background
from diamante.modules.health.checks import CHECKS, CheckResult, Status, run_dashboard

AUTO_REFRESH_S = 60
STATUS_COLORS = {
    Status.OK: themes.OK,
    Status.WARNING: themes.WARNING,
    Status.CRITICAL: themes.DANGER,
    Status.UNKNOWN: "#6D6D6D",
}


def _size(n: int) -> str:
    value = float(n)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{n} B"


class Section(ctk.CTkFrame):
    def __init__(self, master: Any, title_key: str) -> None:
        super().__init__(master)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)
        head = ctk.CTkFrame(self, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", padx=8, pady=(8, 4))
        ctk.CTkLabel(head, text=t(title_key), font=ctk.CTkFont(size=15, weight="bold")).pack(
            side="left"
        )
        self.badge = ctk.CTkLabel(
            head,
            text="",
            corner_radius=6,
            text_color=themes.ON_BADGE,
            font=ctk.CTkFont(weight="bold"),
        )
        self.badge.pack(side="right")
        self.text = ctk.CTkTextbox(self, height=120, wrap="word")
        self.text.grid(row=1, column=0, sticky="nsew", padx=8, pady=(0, 8))
        self.text.configure(state="disabled")

    def show(self, status: Status | None, lines: list[str]) -> None:
        if status is None:
            self.badge.configure(text="", fg_color="transparent")
        else:
            self.badge.configure(
                text=f" {t('health.status.' + status.name)} ", fg_color=STATUS_COLORS[status]
            )
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.insert("end", "\n".join(lines))
        self.text.configure(state="disabled")


class HealthTab(ctk.CTkFrame):
    """Four sections (health, services, queues, quota) refreshed in a worker thread."""

    def __init__(self, master: Any, app: Any) -> None:
        super().__init__(master, fg_color="transparent")
        self.app = app
        self.profile = app.current
        self._busy = False
        self._last_run = 0.0
        self.grid_columnconfigure((0, 1), weight=1, uniform="col")
        self.grid_rowconfigure((1, 2), weight=1)

        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 6))
        self.refresh_btn = ctk.CTkButton(bar, text=t("health.refresh"), command=self.refresh)
        self.refresh_btn.pack(side="left")
        self.auto = ctk.BooleanVar(value=False)
        ctk.CTkSwitch(
            bar,
            text=t("health.auto_refresh", seconds=AUTO_REFRESH_S),
            variable=self.auto,
            onvalue=True,
            offvalue=False,
        ).pack(side="left", padx=12)
        self.updated = ctk.CTkLabel(bar, text=t("health.never_updated"))
        self.updated.pack(side="right")

        self.sections = {
            "health": Section(self, "health.section.health"),
            "services": Section(self, "health.section.services"),
            "queue": Section(self, "health.section.queue"),
            "quota": Section(self, "health.section.quota"),
        }
        for section, (row, col) in zip(
            self.sections.values(), ((1, 0), (1, 1), (2, 0), (2, 1)), strict=True
        ):
            section.grid(row=row, column=col, sticky="nsew", padx=4, pady=4)
            section.show(None, [t("health.press_refresh")])
        self.after(1000, self._tick)

    # -- refresh -----------------------------------------------------------
    def refresh(self) -> None:
        if self._busy or self.profile is None:
            return
        self._busy = True
        self._last_run = time.monotonic()
        self.refresh_btn.configure(state="disabled")
        self.updated.configure(text=t("health.loading"))
        profile = self.profile

        def work() -> dict[str, CheckResult]:
            return run_dashboard(profile, lambda: secrets.require_password(profile.id))

        run_in_background(self, work, self._done)

    def _tick(self) -> None:
        if not self.winfo_exists():
            return
        if (
            self.auto.get()
            and not self._busy
            and (time.monotonic() - self._last_run >= AUTO_REFRESH_S)
        ):
            self.refresh()
        self.after(1000, self._tick)

    def _done(self, results: dict[str, CheckResult] | None, error: BaseException | None) -> None:
        if not self.winfo_exists():
            return
        self._busy = False
        self.refresh_btn.configure(state="normal")
        self.updated.configure(
            text=t("health.updated_at", time=datetime.now().strftime("%H:%M:%S"))
        )
        if error is not None or results is None:
            for section in self.sections.values():
                section.show(Status.UNKNOWN, [str(error)])
            return
        for check in CHECKS:
            result = results[check]
            renderer = getattr(self, f"_render_{check}")
            lines = (
                renderer(result)
                if result.status is not Status.UNKNOWN or result.details
                else [result.summary]
            )
            self.sections[check].show(result.status, lines)
        if hasattr(self.app, "log_line"):
            worst = max(results.values(), key=lambda r: r.status)
            self.app.log_line(f"[{self.profile.name}] {worst.line()}")

    # -- renderers (localized) --------------------------------------------
    @staticmethod
    def _render_health(r: CheckResult) -> list[str]:
        healthy = r.details.get("healthy")
        return [t("health.healthy") if healthy else t("health.unhealthy")]

    @staticmethod
    def _render_services(r: CheckResult) -> list[str]:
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

    def _render_queue(self, r: CheckResult) -> list[str]:
        th = self.profile.thresholds
        lines = [t("health.queue_thresholds", warn=th.queue_warn, crit=th.queue_crit)]
        for server in r.details.get("servers", []):
            if server.get("error"):
                lines.append(f"? {server['server']}: {server['error']}")
                continue
            parts = ", ".join(f"{k} {v}" for k, v in sorted(server["queues"].items()))
            lines.append(f"{server['server']}: {server['total']}  ({parts})")
        return lines

    def _render_quota(self, r: CheckResult) -> list[str]:
        th = self.profile.thresholds
        lines = [t("health.quota_thresholds", warn=th.quota_warn_pct, crit=th.quota_crit_pct)]
        for acc in r.details.get("accounts", []):
            mark = (
                "✖"
                if acc["percent"] >= th.quota_crit_pct
                else ("!" if acc["percent"] >= th.quota_warn_pct else " ")
            )
            lines.append(
                f"{mark} {acc['percent']:5.1f}%  {acc['name']}  "
                f"({_size(acc['used'])} / {_size(acc['limit'])})"
            )
        lines += [f"? {e}" for e in r.details.get("errors", [])]
        return lines
