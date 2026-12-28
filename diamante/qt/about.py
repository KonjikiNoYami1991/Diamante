"""About and Settings dialogs."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from diamante import APP_NAME, COPYRIGHT, TAGLINE, TRADEMARK_NOTICE, __version__
from diamante.core.i18n import AVAILABLE_LANGUAGES, t, tr
from diamante.core.profiles import THEMES
from diamante.qt.dialogs import Dialog
from diamante.qt.widgets import add_row, muted, title_label

DIAMOND_GLYPH = "◆"


class AboutDialog(Dialog):
    def __init__(self, parent: QWidget | None) -> None:
        super().__init__(parent)
        self.setWindowTitle(t("dialog.about_title"))
        layout = QVBoxLayout(self)
        glyph = QLabel(DIAMOND_GLYPH)
        glyph.setStyleSheet("font-size: 48pt;")
        glyph.setAccessibleName(APP_NAME)
        for widget in (
            glyph,
            title_label(APP_NAME),
            QLabel(f"{t('about.version')} {__version__}"),
            QLabel(f"<i>{tr(TAGLINE)}</i>"),
            QLabel(COPYRIGHT),
            *(muted(text) for text in dict.fromkeys((tr(TRADEMARK_NOTICE), TRADEMARK_NOTICE))),
        ):
            widget.setAlignment(Qt.AlignmentFlag.AlignCenter)
            layout.addWidget(widget)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.button(QDialogButtonBox.StandardButton.Close).setText(t("dialog.close"))
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)


class SettingsDialog(Dialog):
    """Language and theme. Applying rebuilds the main window."""

    def __init__(
        self,
        parent: QWidget | None,
        language: str,
        theme: str,
        on_apply: Callable[[str, str], None],
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(t("dialog.settings_title"))
        self.on_apply = on_apply
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.language = QComboBox()
        for code in AVAILABLE_LANGUAGES:
            self.language.addItem(t(f"lang.{code}"), code)
        self.language.setCurrentIndex(max(0, self.language.findData(language)))
        add_row(form, t("form.language"), self.language)
        self.theme = QComboBox()
        for code in THEMES:
            self.theme.addItem(t(f"theme.{code}"), code)
        self.theme.setCurrentIndex(max(0, self.theme.findData(theme)))
        add_row(form, t("form.theme"), self.theme)
        layout.addLayout(form)
        layout.addWidget(muted(t("qt.theme_hint")))
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Save).setText(t("dialog.save"))
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(t("dialog.cancel"))
        buttons.accepted.connect(self._apply)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _apply(self) -> None:
        language, theme = self.language.currentData(), self.theme.currentData()
        self.accept()
        self.on_apply(language, theme)
