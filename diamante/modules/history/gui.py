"""History tab (CustomTkinter): trends of queues, services and mailbox quotas.

Reading the server is read-only; the readings are saved only in the local history file.
Recording happens when asked ("Record now"), automatically while the tab is open if the
option is on, or from the CLI (``diamante history record``, e.g. in a scheduled task).
Every chart has the same numbers in the table below it.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from tkinter import ttk
from typing import Any

import customtkinter as ctk

from diamante.core import secrets
from diamante.core.errors import DiamanteError
from diamante.core.i18n import t
from diamante.core.redact import redact
from diamante.gui.charts import LineChart, Series
from diamante.gui.util import run_in_background
from diamante.modules.history.forecast import Forecast, forecast_account, forecast_all
from diamante.modules.history.recorder import RecordResult, record
from diamante.modules.history.store import HistoryStore
from diamante.modules.history.units import human_bytes, human_count
from diamante.modules.queue.gui import _style_tree

VIEWS = ("queue", "services", "quota")
RANGES = (1, 7, 30, 90, 365)
AUTO_MINUTES = (15, 30, 60)


class HistoryTab(ctk.CTkFrame):
    def __init__(self, master: Any, app: Any) -> None:
        super().__init__(master, fg_color="transparent")
        self.app = app
        self.profile = app.current
        self.store = HistoryStore(self.profile) if self.profile else None
        self._busy = False
        self._auto_job: str | None = None
        self.forecasts: dict[str, Forecast] = {}
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)
        self.grid_rowconfigure(2, weight=1)

        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.grid(row=0, column=0, sticky="ew", pady=(0, 4))
        self.view_names = {t(f"hist.view.{v}"): v for v in VIEWS}
        self.view = ctk.StringVar(value=next(iter(self.view_names)))
        ctk.CTkSegmentedButton(
            bar, values=list(self.view_names), variable=self.view, command=lambda _v: self.render()
        ).pack(side="left")
        self.range_names = {t("hist.range", days=d): d for d in RANGES}
        self.range = ctk.StringVar(value=t("hist.range", days=30))
        ctk.CTkOptionMenu(
            bar,
            values=list(self.range_names),
            variable=self.range,
            command=lambda _v: self.render(),
        ).pack(side="left", padx=8)
        self.record_btn = ctk.CTkButton(bar, text=t("hist.record"), command=self.record_now)
        self.record_btn.pack(side="left")
        self.auto = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(
            bar, text=t("hist.auto"), variable=self.auto, command=self._auto_changed
        ).pack(side="left", padx=(12, 4))
        self.auto_every = ctk.StringVar(value=str(AUTO_MINUTES[1]))
        ctk.CTkOptionMenu(
            bar, values=[str(m) for m in AUTO_MINUTES], variable=self.auto_every, width=70
        ).pack(side="left")
        ctk.CTkLabel(bar, text=t("hist.minutes")).pack(side="left", padx=(4, 0))
        self.status = ctk.CTkLabel(self, text="", anchor="w", justify="left")
        self.status.grid(row=3, column=0, sticky="ew", pady=(4, 0))

        self.chart = LineChart(self, value_format=human_count)
        self.chart.grid(row=1, column=0, sticky="nsew")

        holder = ctk.CTkFrame(self)
        holder.grid(row=2, column=0, sticky="nsew", pady=(6, 0))
        holder.grid_columnconfigure(0, weight=1)
        holder.grid_rowconfigure(0, weight=1)
        _style_tree(self)
        self.table = ttk.Treeview(holder, show="headings", selectmode="browse", height=8)
        self.table.bind("<<TreeviewSelect>>", lambda _e: self._selected())
        scroll = ttk.Scrollbar(holder, orient="vertical", command=self.table.yview)
        self.table.configure(yscrollcommand=scroll.set)
        self.table.grid(row=0, column=0, sticky="nsew")
        scroll.grid(row=0, column=1, sticky="ns")
        self.render()

    # ------------------------------------------------------------------ helpers
    @property
    def view_id(self) -> str:
        return self.view_names[self.view.get()]

    @property
    def days(self) -> int:
        return self.range_names.get(self.range.get(), 30)

    def _since(self) -> datetime:
        return datetime.now(UTC) - timedelta(days=self.days)

    def _columns(self, cols: list[tuple[str, int]]) -> None:
        self.table.delete(*self.table.get_children())
        self.table.configure(columns=[c for c, _ in cols])
        for col, width in cols:
            self.table.heading(col, text=t(f"hist.col.{col}"))
            self.table.column(col, width=width, stretch=col in ("subject", "account"))

    # ------------------------------------------------------------------ recording
    def record_now(self) -> None:
        if self._busy or self.profile is None:
            return
        if not self.profile.use_admin:
            self.status.configure(text=t("hist.need_admin"))
            return
        profile = self.profile
        try:  # keyring on the Tk thread
            password = secrets.require_password(profile.id)
        except DiamanteError as exc:
            self.status.configure(text=str(exc))
            return
        self._busy = True
        self.record_btn.configure(state="disabled")
        self.status.configure(text=t("hist.recording"))
        store = self.store

        def work() -> RecordResult:
            return record(profile, lambda: password, store=store)

        run_in_background(self, work, self._recorded)

    def _recorded(self, result: Any, error: BaseException | None) -> None:
        if not self.winfo_exists():
            return
        self._busy = False
        self.record_btn.configure(state="normal")
        if error is not None:
            self.status.configure(text=t("hist.failed", detail=str(redact(str(error)))))
            return
        text = t("hist.recorded", rows=result.rows, accounts=result.accounts)
        if result.errors:
            text += " — " + t("hist.partial", detail="; ".join(result.errors))
        self.status.configure(text=text)
        self.render()

    def _auto_changed(self) -> None:
        if self._auto_job is not None:
            self.after_cancel(self._auto_job)
            self._auto_job = None
        if self.auto.get():
            self.record_now()
            self._schedule()

    def _schedule(self) -> None:
        minutes = int(self.auto_every.get())
        self._auto_job = self.after(minutes * 60_000, self._auto_tick)

    def _auto_tick(self) -> None:
        self._auto_job = None
        if self.auto.get() and self.winfo_exists():
            self.record_now()
            self._schedule()

    def destroy(self) -> None:
        if self._auto_job is not None:
            self.after_cancel(self._auto_job)
            self._auto_job = None
        super().destroy()

    # ------------------------------------------------------------------ rendering
    def render(self) -> None:
        if self.store is None:
            return
        getattr(self, f"_render_{self.view_id}")()
        last = self.store.last_recorded()
        if not self._busy and not self.status.cget("text"):
            self.status.configure(
                text=t("hist.last", when=last.astimezone().strftime("%Y-%m-%d %H:%M"))
                if last
                else t("hist.never")
            )

    def _render_queue(self) -> None:
        assert self.store is not None
        since = self._since()
        servers = [s for s in self.store.subjects("queue") if "/" not in s]
        series = []
        self._columns([("subject", 300), ("last", 100), ("max", 100), ("avg", 100)])
        for server in servers:
            pts = self.store.series("queue", server, since=since)
            if not pts:
                continue
            series.append(Series(server, [(p.ts, p.value) for p in pts]))
            values = [p.value for p in pts]
            self.table.insert(
                "",
                "end",
                values=(
                    server,
                    human_count(values[-1]),
                    human_count(max(values)),
                    human_count(sum(values) / len(values)),
                ),
            )
        self.chart.value_format = human_count
        self.chart.binary = False
        self.chart.set_data(series, empty_text=t("hist.empty"))

    def _render_services(self) -> None:
        assert self.store is not None
        since = self._since()
        down = self.store.series("services_down", since=since)
        total = self.store.series("services_total", since=since)
        self._columns([("subject", 300), ("last", 100), ("max", 100), ("avg", 100)])
        series = []
        for label, pts in ((t("hist.services_down"), down), (t("hist.services_total"), total)):
            if not pts:
                continue
            series.append(Series(label, [(p.ts, p.value) for p in pts]))
            values = [p.value for p in pts]
            self.table.insert(
                "",
                "end",
                values=(
                    label,
                    human_count(values[-1]),
                    human_count(max(values)),
                    human_count(sum(values) / len(values)),
                ),
            )
        self.chart.value_format = human_count
        self.chart.binary = False
        self.chart.set_data(series, empty_text=t("hist.empty"))

    def _render_quota(self) -> None:
        assert self.store is not None
        window = max(self.days, 7)
        found = forecast_all(self.store, window_days=window)
        self.forecasts = {}
        self._columns(
            [
                ("account", 260),
                ("used", 90),
                ("limit", 90),
                ("percent", 70),
                ("per_day", 140),
                ("days_left", 120),
                ("full_on", 110),
            ]
        )
        for f in found:
            item = self.table.insert(
                "",
                "end",
                values=(
                    f.account,
                    human_bytes(f.used),
                    human_bytes(f.limit),
                    f"{f.percent:.1f}%",
                    human_bytes(f.per_day) if f.per_day > 0 else t("hist.flat"),
                    f"{f.days_left:.0f}" if f.days_left is not None else "—",
                    f.full_on.astimezone().strftime("%Y-%m-%d") if f.full_on else "—",
                ),
            )
            self.forecasts[item] = f
        first = next(iter(self.forecasts), None)
        if first:
            self.table.selection_set(first)
        self._chart_account(self.forecasts[first].account if first else None)

    def _chart_account(self, account: str | None) -> None:
        assert self.store is not None
        self.chart.value_format = human_bytes
        self.chart.binary = True
        if account is None:
            self.chart.set_data([], empty_text=t("hist.empty_quota"))
            return
        pts = self.store.series("quota_used", account, since=self._since())
        f = forecast_account(self.store, account, window_days=max(self.days, 7))
        limit = (t("hist.quota_limit"), f.limit) if f else None
        self.chart.set_data([Series(account, [(p.ts, p.value) for p in pts])], limit=limit)

    def _selected(self) -> None:
        if self.view_id != "quota":
            return
        sel = self.table.selection()
        f = self.forecasts.get(sel[0]) if sel else None
        if f is not None:
            self._chart_account(f.account)
