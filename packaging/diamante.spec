# PyInstaller spec for Diamante (build-time only). Run through tools/build.py:
#   python tools/build.py --mode onefile|onedir|both
#
# * onefile: dist/onefile/Diamante.exe (GUI, no console) and diamante-cli.exe (console).
# * onedir:  dist/onedir/Diamante/ with both executables sharing one _internal folder
#            (nothing is unpacked to %TEMP% at start-up: preferred where an EDR runs).
# UPX is never used. Version resources come from diamante.__version__.
# ruff: noqa
import os
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

ROOT = Path(SPECPATH).resolve().parent
sys.path.insert(0, str(ROOT))
from tools.version_info import write as write_version  # noqa: E402

MODE = os.environ.get("DIAMANTE_BUILD_MODE", "onefile")
if MODE not in ("onefile", "onedir"):
    raise SystemExit(f"DIAMANTE_BUILD_MODE must be onefile or onedir, not {MODE!r}")

ICON = str(ROOT / "diamante" / "assets" / "diamante.ico")
DATAS = [
    (str(ROOT / "diamante" / "locales"), "diamante/locales"),
    (str(ROOT / "diamante" / "assets"), "diamante/assets"),
    (str(ROOT / "diamante" / "gui" / "themes"), "diamante/gui/themes"),
]
# Qt interface (M16, being ported): not shipped until it replaces the classic one.
QT = ["PySide6", "shiboken6", "diamante.qt"]
GUI_ONLY = [
    "tkinter",
    "_tkinter",
    "customtkinter",
    "darkdetect",
    "diamante.gui",
    *QT,
    *(f"diamante.modules.{m}.gui" for m in
      ("accounts", "audit_reports", "bulk", "calendar", "compare", "doctor", "finder", "health",
       "history", "mailbox", "queue", "signatures", "watcher", "whohas")),
]
COMMON_EXCLUDES = ["pytest", "responses", "ruff", "IPython", "matplotlib", "numpy"]

version_gui = write_version(Path(workpath) / "version_gui.txt", "Diamante.exe", "graphical interface")
version_cli = write_version(Path(workpath) / "version_cli.txt", "diamante-cli.exe", "command line")


def analysis(script, datas, excludes):
    return Analysis(
        [str(ROOT / "packaging" / script)],
        pathex=[str(ROOT)],
        datas=datas,
        # dnspython loads its record-type modules by name: ship them all (build time only)
        hiddenimports=collect_submodules("dns.rdtypes"),
        excludes=[*COMMON_EXCLUDES, *excludes],
        noarchive=False,
    )


gui_a = analysis("gui_entry.py", DATAS + collect_data_files("customtkinter"), QT)
cli_a = analysis("cli_entry.py", [DATAS[0]], GUI_ONLY)
gui_pyz = PYZ(gui_a.pure)
cli_pyz = PYZ(cli_a.pure)

common = dict(debug=False, strip=False, upx=False, icon=ICON)

if MODE == "onefile":
    EXE(gui_pyz, gui_a.scripts, gui_a.binaries, gui_a.datas, name="Diamante",
        console=False, version=str(version_gui), **common)
    EXE(cli_pyz, cli_a.scripts, cli_a.binaries, cli_a.datas, name="diamante-cli",
        console=True, version=str(version_cli), **common)
else:
    gui_exe = EXE(gui_pyz, gui_a.scripts, exclude_binaries=True, name="Diamante",
                  console=False, version=str(version_gui), **common)
    cli_exe = EXE(cli_pyz, cli_a.scripts, exclude_binaries=True, name="diamante-cli",
                  console=True, version=str(version_cli), **common)
    COLLECT(gui_exe, gui_a.binaries, gui_a.datas, cli_exe, cli_a.binaries, cli_a.datas,
            strip=False, upx=False, name="Diamante")
