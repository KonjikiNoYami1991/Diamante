"""Draw the small arrow pictures the Qt style sheet uses (combo boxes, spin boxes,
menu buttons): diamante/assets/ui/{down,up}-<theme>.png and their @2x twins.

Development-time tool; run it again when a theme's text colour changes.

    python tools/make_ui_assets.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "diamante" / "assets" / "ui"
SIZE = 10

sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def main() -> int:
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPen, QPolygonF

    from diamante.qt.theme import PALETTES

    app = QGuiApplication.instance() or QGuiApplication([])
    OUT.mkdir(parents=True, exist_ok=True)
    for name, palette in PALETTES.items():
        for direction in ("down", "up"):
            for scale, suffix in ((1, ""), (2, "@2x")):
                side = SIZE * scale
                image = QImage(side, side, QImage.Format.Format_ARGB32)
                image.fill(Qt.GlobalColor.transparent)
                painter = QPainter(image)
                painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                pen = QPen(QColor(palette.text), 1.6 * scale)
                pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
                painter.setPen(pen)
                a, b = (0.33, 0.67) if direction == "down" else (0.67, 0.33)
                points = [(0.18, a), (0.5, b), (0.82, a)]
                painter.drawPolyline(QPolygonF([QPointF(x * side, y * side) for x, y in points]))
                painter.end()
                image.save(str(OUT / f"{direction}-{name}{suffix}.png"))
    del app
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
