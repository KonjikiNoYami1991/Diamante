"""A small line chart drawn on a Tk canvas (no plotting library).

Series differ by colour *and* dash pattern and are named in a legend, so the chart is
readable without colours; the same values are always available as a table elsewhere.
"""

from __future__ import annotations

import math
import tkinter as tk
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime

import customtkinter as ctk

PALETTE = ("#1565C0", "#C62828", "#2E7D32", "#6A1B9A", "#EF6C00", "#00838F")
DASHES: tuple[tuple[int, ...], ...] = ((), (6, 3), (2, 3), (8, 3, 2, 3), (4, 4), (1, 2))
PAD_LEFT, PAD_RIGHT, PAD_TOP, PAD_BOTTOM = 70, 16, 16, 44


@dataclass
class Series:
    label: str
    points: list[tuple[datetime, float]]
    color: str = ""
    dash: tuple[int, ...] = field(default_factory=tuple)


def nice_ticks(low: float, high: float, count: int = 5) -> list[float]:
    """Round tick values covering [low, high]."""
    if high <= low:
        high = low + 1
    raw = (high - low) / max(count, 1)
    magnitude = 10 ** math.floor(math.log10(raw))
    step = next(m * magnitude for m in (1, 2, 2.5, 5, 10) if m * magnitude >= raw)
    start = (low // step) * step
    ticks = [round(start, 10)]
    while ticks[-1] < high - step * 1e-9:
        ticks.append(round(ticks[-1] + step, 10))
    return ticks


class LineChart(ctk.CTkFrame):
    def __init__(
        self,
        master: tk.Misc,
        *,
        value_format: Callable[[float], str] = lambda v: f"{v:g}",
        height: int = 260,
        binary: bool = False,
    ) -> None:
        super().__init__(master)
        self.value_format = value_format
        self.binary = binary  # byte values: ticks on powers of 1024 (1 GB, 2 GB...)
        self.series: list[Series] = []
        self.limit: tuple[str, float] | None = None
        self.empty_text = ""
        self.canvas = tk.Canvas(self, height=height, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.legend = ctk.CTkLabel(self, text="", justify="left", anchor="w")
        self.legend.pack(fill="x", padx=6, pady=(2, 4))
        self.canvas.bind("<Configure>", lambda _e: self.draw())

    def set_data(
        self,
        series: Sequence[Series],
        *,
        limit: tuple[str, float] | None = None,
        empty_text: str = "",
    ) -> None:
        self.series = []
        for i, s in enumerate(series):
            self.series.append(
                Series(
                    s.label,
                    sorted(s.points),
                    s.color or PALETTE[i % len(PALETTE)],
                    s.dash or DASHES[i % len(DASHES)],
                )
            )
        self.limit = limit
        self.empty_text = empty_text
        self.draw()

    def _colors(self) -> tuple[str, str, str]:
        dark = ctk.get_appearance_mode().lower() == "dark"
        return ("#2B2B2B", "#DDDDDD", "#555555") if dark else ("#FFFFFF", "#222222", "#BBBBBB")

    def draw(self) -> None:
        c = self.canvas
        c.delete("all")
        bg, fg, grid = self._colors()
        c.configure(bg=bg)
        width, height = max(c.winfo_width(), 200), max(c.winfo_height(), 120)
        points = [p for s in self.series for p in s.points]
        if not points:
            c.create_text(width / 2, height / 2, text=self.empty_text, fill=fg)
            self.legend.configure(text="")
            return
        x0, x1 = PAD_LEFT, width - PAD_RIGHT
        y0, y1 = PAD_TOP, height - PAD_BOTTOM
        t_min = min(p[0] for p in points).timestamp()
        t_max = max(p[0] for p in points).timestamp()
        if t_max <= t_min:
            t_max = t_min + 3600
        values = [p[1] for p in points] + ([self.limit[1]] if self.limit else [])
        v_min, v_max = min(0.0, min(values)), max(values)
        top = v_max * 1.05 if v_max > 0 else 1.0
        if self.binary and top >= 1024:
            unit = 1024.0 ** math.floor(math.log(top, 1024))
            ticks = [v * unit for v in nice_ticks(v_min / unit, top / unit)]
        else:
            ticks = nice_ticks(v_min, top)
        v_min, v_max = ticks[0], ticks[-1]

        def sx(ts: float) -> float:
            return x0 + (ts - t_min) / (t_max - t_min) * (x1 - x0)

        def sy(v: float) -> float:
            return y1 - (v - v_min) / (v_max - v_min or 1) * (y1 - y0)

        for tick in ticks:
            y = sy(tick)
            c.create_line(x0, y, x1, y, fill=grid, dash=(1, 3))
            c.create_text(x0 - 6, y, text=self.value_format(tick), anchor="e", fill=fg)
        span_days = (t_max - t_min) / 86400
        fmt = "%H:%M" if span_days < 1.5 else "%d/%m" if span_days < 300 else "%m/%Y"
        for i in range(5):
            ts = t_min + (t_max - t_min) * i / 4
            label = datetime.fromtimestamp(ts).strftime(fmt)
            anchor = "w" if i == 0 else "e" if i == 4 else "center"
            c.create_text(sx(ts), y1 + 14, text=label, fill=fg, anchor=anchor)
        c.create_line(x0, y1, x1, y1, fill=fg)
        c.create_line(x0, y0, x0, y1, fill=fg)
        if self.limit:
            y = sy(self.limit[1])
            c.create_line(x0, y, x1, y, fill="#C62828", width=2, dash=(10, 4))
            c.create_text(x1, y - 8, text=self.limit[0], anchor="e", fill=fg)
        for s in self.series:
            coords = [v for ts, val in s.points for v in (sx(ts.timestamp()), sy(val))]
            if len(coords) >= 4:
                c.create_line(*coords, fill=s.color, width=2, dash=s.dash or None)
            for ts, val in s.points[-1:]:
                x, y = sx(ts.timestamp()), sy(val)
                c.create_oval(x - 3, y - 3, x + 3, y + 3, outline=s.color, fill=s.color)
        lines = []
        for s in self.series:
            pattern = "—" if not s.dash else "- -" if len(s.dash) == 2 and s.dash[0] > 2 else "···"
            last = s.points[-1][1] if s.points else 0
            lines.append(f"{pattern} {s.label}: {self.value_format(last)}")
        self.legend.configure(text="\n".join(lines))
