"""A small line chart drawn with QPainter (no plotting library, no QtCharts).

Series differ by colour *and* dash pattern and are named in a legend, so the chart is
readable without colours; the same values are always available as a table elsewhere.
Colours come from the active theme, so the chart follows light / dark / high contrast.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPaintEvent, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from diamante.qt import theme

# Series colours with at least 3:1 contrast on the chart background of each theme.
SERIES_LIGHT = ("#1565C0", "#C62828", "#2E7D32", "#6A1B9A", "#B45309", "#00838F")
SERIES_DARK = ("#64B5F6", "#FF8A80", "#81C784", "#CE93D8", "#FFB74D", "#4DD0E1")
DASHES: tuple[tuple[int, ...], ...] = ((), (6, 3), (2, 3), (8, 3, 2, 3), (4, 4), (1, 2))
PAD_LEFT, PAD_RIGHT, PAD_TOP, PAD_BOTTOM = 76, 16, 16, 30
LEGEND_LINE = 18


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


def series_colours() -> tuple[str, ...]:
    base = QColor(theme.current().base)
    return SERIES_DARK if base.lightness() < 128 else SERIES_LIGHT


def legend_lines(series: Sequence[Series], value_format: Callable[[float], str]) -> list[str]:
    lines = []
    for s in series:
        pattern = "—" if not s.dash else "- -" if len(s.dash) == 2 and s.dash[0] > 2 else "···"
        last = s.points[-1][1] if s.points else 0
        lines.append(f"{pattern} {s.label}: {value_format(last)}")
    return lines


class LineChart(QWidget):
    def __init__(
        self,
        *,
        value_format: Callable[[float], str] = lambda v: f"{v:g}",
        binary: bool = False,
        min_height: int = 240,
    ) -> None:
        super().__init__()
        self.value_format = value_format
        self.binary = binary  # byte values: ticks on powers of 1024 (1 GB, 2 GB...)
        self.series: list[Series] = []
        self.limit: tuple[str, float] | None = None
        self.empty_text = ""
        self.setMinimumHeight(min_height)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    def set_data(
        self,
        series: Sequence[Series],
        *,
        limit: tuple[str, float] | None = None,
        empty_text: str = "",
    ) -> None:
        colours = series_colours()
        self.series = [
            Series(
                s.label,
                sorted(s.points),
                s.color or colours[i % len(colours)],
                s.dash or DASHES[i % len(DASHES)],
            )
            for i, s in enumerate(series)
        ]
        self.limit = limit
        self.empty_text = empty_text
        lines = legend_lines(self.series, self.value_format)
        if limit:
            lines.append(f"- - {limit[0]}: {self.value_format(limit[1])}")
        # Screen readers get the numbers as text (the table below has them all).
        self.setAccessibleDescription("; ".join(lines) or empty_text)
        self.update()

    def legend(self) -> list[str]:
        return legend_lines(self.series, self.value_format)

    # -- drawing -----------------------------------------------------------------
    def paintEvent(self, event: QPaintEvent) -> None:
        del event
        palette = theme.current()
        fg, bg, grid = QColor(palette.text), QColor(palette.base), QColor(palette.border)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), bg)
        width, height = max(self.width(), 200), max(self.height(), 120)
        points = [pt for s in self.series for pt in s.points]
        p.setPen(fg)
        if not points:
            p.drawText(QRectF(0, 0, width, height), Qt.AlignmentFlag.AlignCenter, self.empty_text)
            p.end()
            return
        legend_h = LEGEND_LINE * len(self.series) + 6
        x0, x1 = PAD_LEFT, width - PAD_RIGHT
        y0, y1 = PAD_TOP, height - PAD_BOTTOM - legend_h
        if y1 - y0 < 40:
            y1 = y0 + 40
        t_min = min(pt[0] for pt in points).timestamp()
        t_max = max(pt[0] for pt in points).timestamp()
        if t_max <= t_min:
            t_max = t_min + 3600
        values = [pt[1] for pt in points] + ([self.limit[1]] if self.limit else [])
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

        grid_pen = QPen(grid, 1, Qt.PenStyle.DotLine)
        for tick in ticks:
            y = sy(tick)
            p.setPen(grid_pen)
            p.drawLine(QPointF(x0, y), QPointF(x1, y))
            p.setPen(fg)
            p.drawText(
                QRectF(0, y - 9, x0 - 6, 18),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                self.value_format(tick),
            )
        span_days = (t_max - t_min) / 86400
        fmt = "%H:%M" if span_days < 1.5 else "%d/%m" if span_days < 300 else "%m/%Y"
        for i in range(5):
            ts = t_min + (t_max - t_min) * i / 4
            label = datetime.fromtimestamp(ts).strftime(fmt)
            align = (
                Qt.AlignmentFlag.AlignLeft
                if i == 0
                else Qt.AlignmentFlag.AlignRight
                if i == 4
                else Qt.AlignmentFlag.AlignHCenter
            )
            x = sx(ts)
            box = (
                QRectF(x, y1 + 4, 80, 18)
                if i == 0
                else QRectF(x - 80, y1 + 4, 80, 18)
                if i == 4
                else QRectF(x - 40, y1 + 4, 80, 18)
            )
            p.drawText(box, align | Qt.AlignmentFlag.AlignTop, label)
        p.setPen(QPen(fg, 1))
        p.drawLine(QPointF(x0, y1), QPointF(x1, y1))
        p.drawLine(QPointF(x0, y0), QPointF(x0, y1))
        if self.limit:
            y = sy(self.limit[1])
            pen = QPen(QColor(palette.danger_text), 2)
            pen.setDashPattern([5, 2])
            p.setPen(pen)
            p.drawLine(QPointF(x0, y), QPointF(x1, y))
            p.setPen(fg)
            p.drawText(
                QRectF(x0, y - 20, x1 - x0, 18),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignBottom,
                self.limit[0],
            )
        for s in self.series:
            colour = QColor(s.color)
            pen = QPen(colour, 2)
            if s.dash:
                pen.setDashPattern([max(d / 2, 0.5) for d in s.dash])
            p.setPen(pen)
            path = QPainterPath()
            for i, (ts, val) in enumerate(s.points):
                pt = QPointF(sx(ts.timestamp()), sy(val))
                if i == 0:
                    path.moveTo(pt)
                else:
                    path.lineTo(pt)
            if len(s.points) >= 2:
                p.drawPath(path)
            for ts, val in s.points[-1:]:
                p.setPen(colour)
                p.setBrush(colour)
                p.drawEllipse(QPointF(sx(ts.timestamp()), sy(val)), 3, 3)
                p.setBrush(Qt.BrushStyle.NoBrush)
        # legend: a sample of each line, then its name and last value
        ly = height - legend_h + 4
        for s in self.series:
            pen = QPen(QColor(s.color), 2)
            if s.dash:
                pen.setDashPattern([max(d / 2, 0.5) for d in s.dash])
            p.setPen(pen)
            p.drawLine(QPointF(8, ly + LEGEND_LINE / 2), QPointF(40, ly + LEGEND_LINE / 2))
            p.setPen(fg)
            p.drawText(
                QRectF(48, ly, width - 56, LEGEND_LINE),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                f"{s.label}: {self.value_format(s.points[-1][1] if s.points else 0)}",
            )
            ly += LEGEND_LINE
        p.end()
