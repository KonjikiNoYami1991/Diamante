"""Locations of configuration and data files.

Resolution order for the data directory:

1. ``DIAMANTE_CONFIG_DIR`` environment variable (tests, advanced users);
2. portable mode: a ``portable.flag`` file next to the program -> ``./diamante-data/``
   beside it. "Next to the program" is the folder of the executable (Windows), of the
   ``.AppImage`` file (Linux: the executable itself runs from a read-only mount), of the
   ``Diamante.app`` bundle (macOS: nothing is written inside the bundle), or of the
   launched script when run from source;
3. ``platformdirs.user_config_dir("Diamante")``.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import platformdirs

APP_DIR_NAME = "Diamante"
PORTABLE_FLAG = "portable.flag"
PORTABLE_DIR = "diamante-data"
ENV_OVERRIDE = "DIAMANTE_CONFIG_DIR"


def _base_dir() -> Path:
    if getattr(sys, "frozen", False):
        exe = Path(sys.executable).resolve()
        appimage, appdir = os.environ.get("APPIMAGE"), os.environ.get("APPDIR")
        # Only the AppImage that is running this executable: a stray APPIMAGE inherited
        # from another AppImage's environment must not move the data folder.
        if appimage and appdir and exe.is_relative_to(Path(appdir).resolve()):
            return Path(appimage).resolve().parent
        macos, contents = exe.parent, exe.parent.parent  # <name>.app/Contents/MacOS/<exe>
        if (macos.name, contents.name, contents.parent.suffix) == ("MacOS", "Contents", ".app"):
            return contents.parent.parent
        return exe.parent
    argv0 = sys.argv[0] if sys.argv and sys.argv[0] else "."
    return Path(argv0).resolve().parent


def is_portable() -> bool:
    return (_base_dir() / PORTABLE_FLAG).is_file()


def config_dir() -> Path:
    override = os.environ.get(ENV_OVERRIDE)
    if override:
        path = Path(override).expanduser()
    elif is_portable():
        path = _base_dir() / PORTABLE_DIR
    else:
        path = Path(platformdirs.user_config_dir(APP_DIR_NAME, appauthor=False))
    path.mkdir(parents=True, exist_ok=True)
    return path


def exports_dir() -> Path:
    """Suggested folder for exports (mailbox messages, tables): Documents/Diamante
    exports. Only a suggestion: the user picks the folder in the save dialog."""
    return Path(platformdirs.user_documents_dir()) / "Diamante exports"


def profiles_file() -> Path:
    return config_dir() / "profiles.json"


def settings_file() -> Path:
    return config_dir() / "settings.json"


def audit_log_file() -> Path:
    return config_dir() / "audit.jsonl"
