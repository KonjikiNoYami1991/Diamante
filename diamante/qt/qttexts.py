"""Qt's own texts (the menu of a text box, the file window…) in Diamante's language.

The translations come with PySide6 (``qtbase_<language>.qm``); English needs none.
"""

from __future__ import annotations

from PySide6.QtCore import QCoreApplication, QLibraryInfo, QTranslator

_NAME = "diamante-qtbase"


def translate_qt(language: str) -> bool:
    """Install Qt's catalogue for ``language`` in place of the previous one."""
    app = QCoreApplication.instance()
    if app is None:
        return False
    old = app.findChild(QTranslator, _NAME)
    if old is not None:
        app.removeTranslator(old)
        old.setParent(None)
    if language == "en":
        return True
    translator = QTranslator(app)
    translator.setObjectName(_NAME)
    folder = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
    return translator.load(f"qtbase_{language}", folder) and app.installTranslator(translator)
