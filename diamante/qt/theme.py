"""Themes of the Qt interface: light, dark, high contrast, or follow the system.

Every pair of foreground / background colours a user reads is listed in
:data:`TEXT_PAIRS` and checked against WCAG 2.1 AA (contrast ratio >= 4.5) by a test.
Status is never shown by colour alone: widgets pair it with an icon and words.
When the operating system asks for more contrast (Windows high contrast), the high
contrast theme is used whatever the setting.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QColor, QGuiApplication, QPalette
from PySide6.QtWidgets import QApplication, QWidget

SYSTEM = "system"
WCAG_AA = 4.5


@dataclass(frozen=True)
class Palette:
    window: str
    base: str
    alt_base: str
    text: str
    muted: str  # secondary text, placeholders
    button: str
    button_text: str
    border: str
    highlight: str
    highlight_text: str
    link: str
    focus: str
    danger_text: str
    warning_text: str
    ok_text: str
    badge_danger: str
    badge_warning: str
    badge_ok: str
    badge_text: str
    line: str  # outlines of panels and separators (decoration, not a control's edge)
    bar: str  # the top bar of the window
    bar_text: str


PALETTES: dict[str, Palette] = {
    "dark": Palette(
        window="#1B1D21",
        base="#24262B",
        alt_base="#2A2D33",
        text="#E8EAED",
        muted="#A7ABB2",
        button="#2F3238",
        button_text="#F0F0F0",
        border="#7A7F88",
        highlight="#3F6FE0",
        highlight_text="#FFFFFF",
        link="#8AB4F8",
        focus="#FFB300",
        danger_text="#FF8A80",
        warning_text="#FFCC66",
        ok_text="#8BD48F",
        badge_danger="#B71C1C",
        badge_warning="#8A4B00",
        badge_ok="#1B5E20",
        badge_text="#FFFFFF",
        line="#3A3E46",
        bar="#111317",
        bar_text="#FFFFFF",
    ),
    "light": Palette(
        window="#F5F6F8",
        base="#FFFFFF",
        alt_base="#F0F2F5",
        text="#1B1F24",
        muted="#5B6370",
        button="#FFFFFF",
        button_text="#1B1F24",
        border="#858C96",
        highlight="#2B59D9",
        highlight_text="#FFFFFF",
        link="#2B59D9",
        focus="#B34700",
        danger_text="#B71C1C",
        warning_text="#7A4100",
        ok_text="#1B5E20",
        badge_danger="#B71C1C",
        badge_warning="#8A4B00",
        badge_ok="#1B5E20",
        badge_text="#FFFFFF",
        line="#DDE1E7",
        bar="#14213D",
        bar_text="#FFFFFF",
    ),
    "high_contrast": Palette(
        window="#000000",
        base="#000000",
        alt_base="#101010",
        text="#FFFFFF",
        muted="#E0E0E0",
        button="#000000",
        button_text="#FFFFFF",
        border="#FFFFFF",
        highlight="#FFFF00",
        highlight_text="#000000",
        link="#00FFFF",
        focus="#00FFFF",
        danger_text="#FF8080",
        warning_text="#FFE066",
        ok_text="#80FF80",
        badge_danger="#FF8080",
        badge_warning="#FFE066",
        badge_ok="#80FF80",
        badge_text="#000000",
        line="#FFFFFF",
        bar="#000000",
        bar_text="#FFFFFF",
    ),
}

# (foreground, background) attribute names a user has to read.
TEXT_PAIRS = (
    ("text", "window"),
    ("text", "base"),
    ("text", "alt_base"),
    ("muted", "window"),
    ("muted", "base"),
    ("button_text", "button"),
    ("highlight_text", "highlight"),
    ("link", "window"),
    ("link", "base"),
    ("danger_text", "window"),
    ("danger_text", "base"),
    ("danger_text", "button"),
    ("warning_text", "window"),
    ("warning_text", "base"),
    ("ok_text", "window"),
    ("ok_text", "base"),
    ("badge_text", "badge_danger"),
    ("badge_text", "badge_warning"),
    ("badge_text", "badge_ok"),
    ("bar_text", "bar"),
    ("link", "alt_base"),
)


def _luminance(color: str) -> float:
    c = QColor(color)
    channels = []
    for v in (c.redF(), c.greenF(), c.blueF()):
        channels.append(v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4)
    r, g, b = channels
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(fg: str, bg: str) -> float:
    """WCAG contrast ratio of two colours (1 to 21)."""
    a, b = sorted((_luminance(fg), _luminance(bg)), reverse=True)
    return (a + 0.05) / (b + 0.05)


def system_wants_high_contrast() -> bool:
    hints = QGuiApplication.styleHints()
    accessibility = getattr(hints, "accessibility", None)
    if accessibility is None:
        return False
    try:
        pref = accessibility().contrastPreference()
    except (AttributeError, RuntimeError):
        return False
    return pref == pref.HighContrast


def resolve(name: str) -> str:
    """The palette to use for the theme ``name`` (system preferences first)."""
    if system_wants_high_contrast():
        return "high_contrast"
    if name in PALETTES:
        return name
    scheme = QGuiApplication.styleHints().colorScheme()
    return "light" if scheme == Qt.ColorScheme.Light else "dark"


CURRENT: dict[str, object] = {"palette": PALETTES["dark"]}


def current() -> Palette:
    return CURRENT["palette"]  # type: ignore[return-value]


def mix(a: str, b: str, amount: float) -> str:
    """``a`` with ``amount`` (0 to 1) of ``b`` blended in (hover and header tints)."""
    ca, cb = QColor(a), QColor(b)
    parts = (
        round(x + (y - x) * amount)
        for x, y in ((ca.red(), cb.red()), (ca.green(), cb.green()), (ca.blue(), cb.blue()))
    )
    return "#{:02X}{:02X}{:02X}".format(*parts)


# (colour, background) of controls and focus indicators: WCAG 1.4.11 asks 3:1.
UI_PAIRS = (
    ("border", "window"),
    ("border", "base"),
    ("focus", "window"),
    ("focus", "base"),
    ("highlight", "window"),
    ("highlight", "base"),
)
WCAG_UI = 3.0


ASSETS = Path(__file__).resolve().parent.parent / "assets" / "ui"


def _arrow(direction: str, name: str) -> str:
    """Path of a small arrow picture for the style sheet (made by tools/make_ui_assets.py)."""
    return (ASSETS / f"{direction}-{name}.png").as_posix()


def stylesheet(p: Palette) -> str:
    """The style of every widget. No font sizes here: they follow the text size
    setting through :class:`FontSizes` (setting a stylesheet again restyles every
    widget, seconds on a full window)."""
    hc = p is PALETTES.get("high_contrast")
    name = next((n for n, pal in PALETTES.items() if pal is p), "light")

    hover = p.button if hc else mix(p.base, p.highlight, 0.08)
    soft = p.base if hc else mix(p.base, p.highlight, 0.13)  # chosen, without shouting
    header = p.alt_base
    pressed = p.button if hc else mix(p.button, p.highlight, 0.18)
    bar_field = p.base if hc else mix(p.bar, p.bar_text, 0.14)
    bar_hover = p.base if hc else mix(p.bar, p.bar_text, 0.22)
    bar_ink = p.text if hc else p.bar_text
    bar_hint = p.muted if hc else mix(p.bar_text, p.bar, 0.25)
    down, up = _arrow("down", name), _arrow("up", name)
    bar_down = _arrow("down", "high_contrast" if hc else "dark")
    return f"""
QWidget {{ color: {p.text}; }}
QToolTip {{ color: {p.text}; background: {p.base}; border: 1px solid {p.border};
    border-radius: 6px; padding: 5px 8px; }}
QPushButton, QToolButton {{
    background: {p.button}; color: {p.button_text}; border: 1px solid {p.border};
    border-radius: 7px; padding: 6px 14px; min-height: 18px;
}}
QToolButton {{ padding: 6px 24px 6px 12px; }}
QToolButton::menu-indicator {{ image: url({down}); width: 10px; height: 10px;
    subcontrol-position: right center; right: 8px; }}
QPushButton:hover, QToolButton:hover {{ border-color: {p.highlight}; background: {hover}; }}
QPushButton:pressed, QToolButton:pressed {{ background: {pressed}; }}
QPushButton:disabled, QToolButton:disabled {{ color: {p.muted}; background: {p.window};
    border-color: {p.line}; }}
QPushButton[role="primary"] {{ background: {p.highlight}; color: {p.highlight_text};
    border: 1px solid {p.highlight}; font-weight: bold; }}
QPushButton[role="primary"]:hover {{ border: 2px solid {p.text}; }}
QPushButton[role="primary"]:disabled {{ background: {p.window}; color: {p.muted};
    border: 1px solid {p.line}; font-weight: normal; }}
QPushButton[role="link"] {{ background: transparent; border: 1px solid transparent;
    color: {p.link}; text-align: left; padding: 3px 6px; min-height: 16px; }}
QPushButton[role="link"]:hover {{ background: {hover}; border-color: transparent;
    text-decoration: underline; }}
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QDateEdit {{ padding: 5px 8px; }}
QLineEdit, QPlainTextEdit, QTextEdit, QComboBox, QSpinBox, QDoubleSpinBox, QDateEdit {{
    background: {p.base}; border: 1px solid {p.border}; border-radius: 7px;
    selection-background-color: {p.highlight}; selection-color: {p.highlight_text};
}}
QListWidget, QTreeWidget, QTreeView, QTableWidget {{
    background: {p.base}; border: 1px solid {p.line}; border-radius: 9px;
    selection-background-color: {p.highlight}; selection-color: {p.highlight_text};
}}
QLineEdit:hover, QComboBox:hover, QSpinBox:hover, QDateEdit:hover {{ border-color: {p.highlight}; }}
QComboBox::drop-down, QDateEdit::drop-down {{ border: none; width: 26px; }}
QComboBox::down-arrow, QDateEdit::down-arrow {{ image: url({down}); width: 10px; height: 10px; }}
QComboBox QAbstractItemView {{ background: {p.base}; border: 1px solid {p.border};
    selection-background-color: {p.highlight}; selection-color: {p.highlight_text}; }}
QSpinBox::up-button, QDoubleSpinBox::up-button {{ border: none; width: 22px;
    subcontrol-position: top right; }}
QSpinBox::down-button, QDoubleSpinBox::down-button {{ border: none; width: 22px;
    subcontrol-position: bottom right; }}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{ image: url({up}); width: 9px; height: 9px; }}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{ image: url({down}); width: 9px;
    height: 9px; }}
QPushButton:focus, QToolButton:focus, QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus,
QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QDateEdit:focus,
QListWidget:focus, QTreeWidget:focus, QTreeView:focus, QTableWidget:focus, QCheckBox:focus,
QRadioButton:focus, QTabBar::tab:focus {{
    border: 2px solid {p.focus};
}}
QCheckBox:focus, QRadioButton:focus {{ padding: 1px; border-radius: 4px; }}
QCheckBox, QRadioButton {{ spacing: 7px; }}
QTreeWidget::item, QTreeView::item, QListWidget::item {{ padding: 5px 4px; }}
QTreeWidget::item:hover, QTreeView::item:hover, QListWidget::item:hover {{
    background: {hover}; }}
QTreeWidget::item:selected, QTreeView::item:selected, QListWidget::item:selected {{
    background: {p.highlight}; color: {p.highlight_text}; }}
QHeaderView {{ background: transparent; }}
QHeaderView::section {{ background: {header}; color: {p.muted}; font-weight: bold;
    padding: 7px 8px; border: none; border-bottom: 1px solid {p.line}; }}
QTabWidget::pane {{ border: none; border-top: 1px solid {p.line}; top: -1px; }}
QTabBar::tab {{ background: transparent; color: {p.muted}; padding: 8px 14px;
    border: 1px solid transparent; border-bottom: 3px solid transparent;
    margin-right: 2px; }}
QTabBar::tab:hover {{ background: {hover}; border-top-left-radius: 7px;
    border-top-right-radius: 7px; }}
QTabBar::tab:selected {{ color: {p.text}; font-weight: bold;
    border-bottom: 3px solid {p.highlight}; }}
QGroupBox {{ background: {p.base}; border: 1px solid {p.line}; border-radius: 10px;
    margin-top: 16px; padding: 14px 10px 10px 10px; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 12px; padding: 0 4px;
    font-weight: bold; }}
QWidget#panel QGroupBox {{ background: transparent; }}
QSplitter::handle {{ background: transparent; }}
QSplitter::handle:hover {{ background: {hover}; }}
QScrollArea {{ border: none; background: transparent; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QLineEdit QToolButton {{ background: transparent; border: none; padding: 0; }}
QScrollBar:vertical {{ background: transparent; width: 12px; margin: 2px; }}
QScrollBar:horizontal {{ background: transparent; height: 12px; margin: 2px; }}
QScrollBar::handle:vertical, QScrollBar::handle:horizontal {{
    background: {p.border}; border-radius: 4px; min-height: 28px; min-width: 28px; }}
QScrollBar::handle:hover {{ background: {p.highlight}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QMenu {{ background: {p.base}; border: 1px solid {p.border}; border-radius: 8px;
    padding: 5px; }}
QMenu::item {{ padding: 7px 22px 7px 14px; border-radius: 5px; }}
QMenu::item:selected {{ background: {p.highlight}; color: {p.highlight_text}; }}
QMenu::item:disabled {{ color: {p.muted}; }}
QMenu::separator {{ height: 1px; background: {p.line}; margin: 5px 8px; }}
QLabel[role="danger"] {{ color: {p.danger_text}; }}
QPushButton[role="danger"], QToolButton[role="danger"] {{ color: {p.danger_text};
    font-weight: bold; }}
QPushButton[role="danger"]:disabled {{ color: {p.muted}; }}
QLabel[role="warning"] {{ color: {p.warning_text}; }}
QLabel[role="ok"] {{ color: {p.ok_text}; }}
QLabel[role="muted"] {{ color: {p.muted}; }}
QLabel[role="title"], QLabel[role="hero"], QLabel[role="brand"],
QLabel[role="cardtitle"] {{ font-weight: bold; }}
QLabel[role="heading"] {{ font-weight: bold; }}
QLabel[role="profile"] {{ font-weight: bold; padding: 0 4px; }}
QLabel[badge="danger"] {{ background: {p.badge_danger}; color: {p.badge_text};
    border-radius: 9px; padding: 2px 10px; font-weight: bold; }}
QLabel[badge="warning"] {{ background: {p.badge_warning}; color: {p.badge_text};
    border-radius: 9px; padding: 2px 10px; font-weight: bold; }}
QLabel[badge="ok"] {{ background: {p.badge_ok}; color: {p.badge_text};
    border-radius: 9px; padding: 2px 10px; font-weight: bold; }}
QWidget#topBar {{ background: {p.bar}; border-bottom: 1px solid {p.line}; }}
QWidget#topBar QLabel {{ color: {p.bar_text}; }}
QWidget#topBar QLabel[badge] {{ color: {p.badge_text}; border: 1px solid {p.bar_text}; }}
QWidget#topBar QLineEdit {{ border-radius: 17px; padding: 6px 14px; background: {bar_field};
    color: {bar_ink}; border: 1px solid {bar_hint}; placeholder-text-color: {bar_hint}; }}
QWidget#topBar QLineEdit:focus {{ background: {p.base}; color: {p.text};
    border: 2px solid {p.focus}; }}
QWidget#topBar QLineEdit[active="true"] {{ placeholder-text-color: {p.muted}; }}
QWidget#topBar QToolButton {{ background: transparent; color: {p.bar_text};
    border: 1px solid {bar_hint}; }}
QWidget#topBar QToolButton::menu-indicator {{ image: url({bar_down}); }}
QWidget#topBar QToolButton:hover {{ background: {bar_hover}; border-color: {p.bar_text}; }}
QWidget#topBar QToolButton:focus {{ border: 2px solid {p.focus}; }}
QWidget#topBar QToolButton#newButton {{ background: {p.highlight}; color: {p.highlight_text};
    border: 1px solid {p.highlight_text}; font-weight: bold; }}
QWidget#topBar QToolButton#newButton:focus {{ border: 2px solid {p.focus}; }}
QWidget#rail {{ background: {p.base}; border-right: 1px solid {p.line}; }}
QToolButton#railButton {{ background: transparent; border: 1px solid transparent;
    border-radius: 10px; padding: 7px 2px; color: {p.muted}; }}
QToolButton#railButton:hover {{ background: {hover}; }}
QToolButton#railButton:checked {{ background: {p.highlight}; color: {p.highlight_text}; }}
QToolButton#railButton:focus {{ border: 2px solid {p.focus}; }}
QLabel#breadcrumb {{ }}
QTreeWidget#sidebar {{ background: {p.window}; border: none; border-radius: 0;
    border-right: 1px solid {p.line}; }}
QTreeWidget#sidebar::item {{ padding: 7px 8px; border-radius: 7px; margin: 1px 4px; }}
QTreeWidget#sidebar::item:selected {{ background: {soft}; color: {p.text};
    font-weight: bold; }}
QTreeWidget#sidebar::branch {{ background: transparent; }}
QFrame#tile, QWidget#panel {{ background: {p.base}; border: 1px solid {p.line};
    border-radius: 12px; }}
QPushButton#taskCard {{ background: {p.base}; border: 1px solid {p.line};
    border-radius: 12px; padding: 12px 14px; text-align: left; }}
QPushButton#taskCard:hover {{ border-color: {p.highlight}; background: {hover}; }}
QPushButton#taskCard:focus {{ border: 2px solid {p.focus}; }}
QPushButton#taskCard QLabel {{ background: transparent; }}
QToolButton#sectionTab {{ background: transparent; color: {p.text};
    border: 1px solid transparent; border-radius: 13px; padding: 4px 5px; }}
QToolButton#sectionTab:hover {{ background: {hover}; }}
QToolButton#sectionTab:checked {{ background: {soft}; color: {p.link if not hc else p.text};
    border: 1px solid {p.highlight}; font-weight: bold; }}
QToolButton#sectionTab:focus {{ border: 2px solid {p.focus}; }}
QPushButton#sectionSide {{ background: transparent; color: {p.text}; text-align: left;
    border: 1px solid transparent; border-radius: 6px; padding: 5px 10px; min-height: 0; }}
QPushButton#sectionSide:hover {{ background: {hover}; }}
QPushButton#sectionSide:checked {{ background: {soft}; color: {p.link if not hc else p.text};
    border: 1px solid {p.highlight if hc else soft}; font-weight: bold; }}
QPushButton#sectionSide:focus {{ border: 2px solid {p.focus}; }}
QLabel#sectionGroup {{ color: {p.muted}; font-weight: bold; padding: 9px 10px 2px 10px; }}
QScrollArea#sectionList {{ border: none; border-right: 1px solid {p.line}; }}
QListWidget#sidebar {{ background: {p.alt_base}; border: none; }}
QListWidget#sidebar::item {{ padding: 7px 10px; }}
QListWidget#plain {{ border: none; background: transparent; }}
"""


# Fixed sizes (points at 100 %) of some widgets, by ``role`` property or object name.
ROLE_POINTS = {
    "title": 17.0,
    "heading": 12.0,
    "profile": 11.0,
    "brand": 15.0,
    "hero": 20.0,
    "cardtitle": 14.0,
}
NAME_POINTS = {
    "railButton": 8.0,
    "breadcrumb": 9.0,
    "sidebar": 10.5,
    "taskTitle": 11.0,
    "sectionTab": 9.5,
    "sectionSide": 9.5,
    "sectionGroup": 8.5,
}


def _points(widget: QWidget) -> float | None:
    role = widget.property("role")
    if isinstance(role, str) and role in ROLE_POINTS:
        return ROLE_POINTS[role]
    return NAME_POINTS.get(widget.objectName())


def size_font(widget: QWidget, scale: int) -> None:
    points = _points(widget)
    if points is not None:
        font = widget.font()
        size = points * scale / 100
        if font.pointSizeF() != size:
            font.setPointSizeF(size)
            widget.setFont(font)


class FontSizes(QObject):
    """Gives the widgets with a fixed size (titles, sidebar, rail) their size at the
    current text scale when they are first shown; :func:`rescale` updates those
    already shown."""

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.Type.Polish and isinstance(obj, QWidget):
            size_font(obj, int(CURRENT.get("scale", 100)))  # type: ignore[arg-type]
        return False


def rescale(app: QApplication, scale: int) -> None:
    """New text size for the whole application (Ctrl +, Ctrl -, Ctrl 0): fast, the
    stylesheet is not set again."""
    base = float(CURRENT.setdefault("base_font", app.font().pointSizeF() or 10.0))  # type: ignore[arg-type]
    CURRENT["scale"] = scale
    font = app.font()
    font.setPointSizeF(base * scale / 100)
    app.setFont(font)
    for widget in app.allWidgets():
        size_font(widget, scale)


def apply(app: QApplication, name: str, scale: int = 100) -> str:
    """Apply the theme ``name`` to the whole application, with text at ``scale``
    percent of the system size; returns the palette used."""
    resolved = resolve(name)
    p = PALETTES[resolved]
    CURRENT["palette"] = p
    app.setStyle("Fusion")
    pal = QPalette()
    roles = {
        QPalette.ColorRole.Window: p.window,
        QPalette.ColorRole.WindowText: p.text,
        QPalette.ColorRole.Base: p.base,
        QPalette.ColorRole.AlternateBase: p.alt_base,
        QPalette.ColorRole.Text: p.text,
        QPalette.ColorRole.PlaceholderText: p.muted,
        QPalette.ColorRole.Button: p.button,
        QPalette.ColorRole.ButtonText: p.button_text,
        QPalette.ColorRole.Highlight: p.highlight,
        QPalette.ColorRole.HighlightedText: p.highlight_text,
        QPalette.ColorRole.Link: p.link,
        QPalette.ColorRole.ToolTipBase: p.alt_base,
        QPalette.ColorRole.ToolTipText: p.text,
    }
    for role, color in roles.items():
        pal.setColor(role, QColor(color))
    for role in (
        QPalette.ColorRole.Text,
        QPalette.ColorRole.WindowText,
        QPalette.ColorRole.ButtonText,
    ):
        pal.setColor(QPalette.ColorGroup.Disabled, role, QColor(p.muted))
    app.setPalette(pal)
    if "font_sizes" not in CURRENT:
        CURRENT["font_sizes"] = FontSizes(app)
        app.installEventFilter(CURRENT["font_sizes"])  # type: ignore[arg-type]
    app.setStyleSheet(stylesheet(p))
    rescale(app, scale)
    return resolved
