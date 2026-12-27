# PyInstaller spec for Diamante (build-time only). Run through tools/build.py:
#   python tools/build.py --mode onefile|onedir|both
#
# * onefile: dist/onefile/Diamante.exe (GUI, no console) and diamante-cli.exe (console).
# * onedir:  dist/onedir/Diamante/ with both executables sharing one _internal folder
#            (nothing is unpacked to %TEMP% at start-up: preferred where an EDR runs).
#            Linux: the same folder becomes the AppImage (tools/build.py).
#            macOS: dist/onedir/Diamante.app, both executables in Contents/MacOS.
# UPX is never used. Version resources (Windows) and the bundle version (macOS) come
# from diamante.__version__.
# ruff: noqa
import os
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH).resolve().parent
sys.path.insert(0, str(ROOT))
from tools.version_info import write as write_version  # noqa: E402

MODE = os.environ.get("DIAMANTE_BUILD_MODE", "onefile")
if MODE not in ("onefile", "onedir"):
    raise SystemExit(f"DIAMANTE_BUILD_MODE must be onefile or onedir, not {MODE!r}")

IS_WIN = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"
if IS_MAC and MODE != "onedir":
    raise SystemExit("macOS builds the app bundle only: DIAMANTE_BUILD_MODE=onedir")
ASSETS = ROOT / "diamante" / "assets"
# Windows: .ico in the executables; macOS: .icns of the app bundle; Linux: none (the
# AppImage carries diamante.png).
ICON = str(ASSETS / "diamante.ico") if IS_WIN else str(ASSETS / "diamante.icns") if IS_MAC else None
# Reverse-DNS name macOS needs for a bundle (Keychain items, preferences). "local." claims
# no Internet domain.
BUNDLE_ID = "local.diamante.Diamante"
DATAS = [
    (str(ROOT / "diamante" / "locales"), "diamante/locales"),
    (str(ROOT / "diamante" / "assets"), "diamante/assets"),
    (str(ROOT / "diamante" / "modules" / "accounts" / "features.json"), "diamante/modules/accounts"),
    (str(ROOT / "diamante" / "modules" / "servers" / "config.json"), "diamante/modules/servers"),
    (str(ROOT / "diamante" / "modules" / "domains" / "domain.json"), "diamante/modules/domains"),
]
# The GUI is Qt (PySide6-Essentials, M16); Tk is never shipped.
NOT_SHIPPED = ["tkinter", "_tkinter"]
GUI_ONLY = [
    "PySide6",
    "shiboken6",
    "diamante.qt",
    *(f"diamante.modules.{m}.qt" for m in
      ("accounts", "admins", "audit_reports", "bulk", "calendar", "compare", "doctor", "domains", "finder",
       "health", "history", "lists", "logins", "mailbox", "onboarding", "queue", "resources", "reverse", "servers", "signatures", "watcher", "whohas")),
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


gui_a = analysis("gui_entry.py", DATAS, NOT_SHIPPED)
cli_a = analysis("cli_entry.py", [DATAS[0]], [*NOT_SHIPPED, *GUI_ONLY])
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
    coll = COLLECT(gui_exe, gui_a.binaries, gui_a.datas, cli_exe, cli_a.binaries, cli_a.datas,
                   strip=False, upx=False, name="Diamante")
    if IS_MAC:
        from diamante import __version__

        # The first executable collected (the GUI) is the bundle's main program.
        BUNDLE(
            coll,
            name="Diamante.app",
            icon=ICON,
            bundle_identifier=BUNDLE_ID,
            version=__version__,
            info_plist={
                "CFBundleName": "Diamante",
                "CFBundleDisplayName": "Diamante",
                "CFBundleVersion": __version__,
                # The bundle inherits console=True from the CLI collected with it, which
                # would hide the GUI from the Dock and menu bar.
                "LSBackgroundOnly": False,
                "NSHighResolutionCapable": True,
                "NSHumanReadableCopyright": (
                    "Diamante contributors. Not affiliated with or endorsed by Zextras. "
                    "Carbonio and Zextras are trademarks of Zextras s.r.l."
                ),
            },
        )
