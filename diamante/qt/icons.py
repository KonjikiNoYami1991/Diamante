"""Line icons of the navigation rail, drawn from small SVG paths in this file.

The shapes are simple and our own (no third-party icon set, no product logos). Each
icon is rendered in the theme's colours: the text colour normally, the highlight text
colour when its button is checked.
"""

from __future__ import annotations

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

# 24x24 viewBox, stroked with the colour put in place of {c}
SHAPES: dict[str, str] = {
    "home": '<path d="M3 11 L12 4 L21 11"/><path d="M5 10 V20 H10 V14 H14 V20 H19 V10"/>',
    "monitoring": '<path d="M3 12 H7 L9.5 6 L13.5 18 L16 12 H21"/>',
    "users": (
        '<circle cx="9" cy="8" r="3.2"/><path d="M3.5 19 C4 14.5 14 14.5 14.5 19"/>'
        '<circle cx="16.5" cy="9" r="2.4"/><path d="M15.5 14 C18.5 13.6 20.6 15.5 20.8 18.5"/>'
    ),
    "mailboxes": (
        '<rect x="3" y="6" width="18" height="13" rx="1.5"/><path d="M3.5 7 L12 13 L20.5 7"/>'
    ),
    "admin": (
        '<path d="M5 4 V20"/><path d="M12 4 V20"/><path d="M19 4 V20"/>'
        '<rect x="3" y="13" width="4" height="3" rx="1"/>'
        '<rect x="10" y="7" width="4" height="3" rx="1"/>'
        '<rect x="17" y="14" width="4" height="3" rx="1"/>'
    ),
    "favourites": (
        '<path d="M12 3.5 L14.6 9 L20.5 9.6 L16 13.6 L17.3 19.5 L12 16.5 L6.7 19.5'
        ' L8 13.6 L3.5 9.6 L9.4 9 Z"/>'
    ),
    "other": (
        '<rect x="4" y="4" width="6.5" height="6.5" rx="1"/>'
        '<rect x="13.5" y="4" width="6.5" height="6.5" rx="1"/>'
        '<rect x="4" y="13.5" width="6.5" height="6.5" rx="1"/>'
        '<rect x="13.5" y="13.5" width="6.5" height="6.5" rx="1"/>'
    ),
    "plus": '<path d="M12 5 V19"/><path d="M5 12 H19"/>',
    "search": '<circle cx="10.5" cy="10.5" r="6"/><path d="M15 15 L20.5 20.5"/>',
    "compare": (
        '<rect x="3" y="4.5" width="7" height="15" rx="1.5"/>'
        '<rect x="14" y="4.5" width="7" height="15" rx="1.5"/>'
        '<path d="M5.5 9 H7.5"/><path d="M5.5 12 H7.5"/><path d="M16.5 9 H18.5"/>'
        '<path d="M16.5 15 H18.5"/>'
    ),
    "copy": (
        '<rect x="8.5" y="8.5" width="11.5" height="11.5" rx="2"/>'
        '<path d="M5.5 15.5 H5 A1.5 1.5 0 0 1 3.5 14 V5 A1.5 1.5 0 0 1 5 3.5 H14'
        ' A1.5 1.5 0 0 1 15.5 5 V5.5"/>'
    ),
    "person_add": (
        '<circle cx="10" cy="8" r="3.4"/><path d="M3.5 19.5 C4 14.5 16 14.5 16.5 19.5"/>'
        '<path d="M19 6.5 V11.5"/><path d="M16.5 9 H21.5"/>'
    ),
    "key": (
        '<circle cx="8" cy="15.5" r="3.8"/><path d="M10.8 12.8 L19.5 4"/>'
        '<path d="M16 7.5 L18.5 10"/><path d="M18.5 5 L20.5 7"/>'
    ),
    "eye": (
        '<path d="M2.5 12 C5.5 6.5 18.5 6.5 21.5 12 C18.5 17.5 5.5 17.5 2.5 12 Z"/>'
        '<circle cx="12" cy="12" r="2.8"/>'
    ),
    "lock": (
        '<rect x="5" y="10.5" width="14" height="9.5" rx="2"/>'
        '<path d="M8 10.5 V7.5 A4 4 0 0 1 16 7.5 V10.5"/>'
    ),
    "layers": (
        '<path d="M12 3.5 L21 8.5 L12 13.5 L3 8.5 Z"/><path d="M3.5 12.5 L12 17.2 L20.5 12.5"/>'
        '<path d="M3.5 16.2 L12 20.9 L20.5 16.2"/>'
    ),
}


def svg(name: str, colour: str) -> bytes:
    body = SHAPES.get(name, SHAPES["other"])
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
        f'stroke="{colour}" stroke-width="1.7" stroke-linecap="round" '
        f'stroke-linejoin="round">{body}</svg>'
    ).encode()


def pixmap(name: str, colour: str, size: int = 24, ratio: float = 2.0) -> QPixmap:
    px = QPixmap(int(size * ratio), int(size * ratio))
    px.fill(Qt.GlobalColor.transparent)
    painter = QPainter(px)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    QSvgRenderer(QByteArray(svg(name, colour))).render(painter, QRectF(px.rect()))
    painter.end()
    px.setDevicePixelRatio(ratio)
    return px


def icon(name: str, colour: str, checked_colour: str | None = None) -> QIcon:
    """``colour`` normally; ``checked_colour`` when the button is checked."""
    out = QIcon()
    out.addPixmap(pixmap(name, colour), QIcon.Mode.Normal, QIcon.State.Off)
    out.addPixmap(pixmap(name, checked_colour or colour), QIcon.Mode.Normal, QIcon.State.On)
    return out
