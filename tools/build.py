"""Build the Diamante executables with PyInstaller (development / release tool).

    python tools/build.py                 # everything this operating system builds
    python tools/build.py --mode onedir   # Windows: one layout only
    python tools/build.py --no-smoke

Outputs in ``dist/``, by the operating system that runs the build:

* Windows: ``Diamante-<version>-windows.exe`` and ``diamante-cli-<version>-windows.exe``
  (onefile), ``Diamante-<version>-windows-onedir.zip`` (both executables in one folder);
* Linux: ``Diamante-<version>-linux-<arch>.AppImage`` (GUI; the command line through a
  link named ``diamante-cli`` or ``--cli``). Needs appimagetool and its runtime file:
  ``--appimagetool PATH --appimage-runtime PATH`` (or ``APPIMAGETOOL`` /
  ``APPIMAGE_RUNTIME``); the release workflow downloads pinned, checksummed copies;
* macOS: ``Diamante-<version>-macos-<arch>.zip`` holding ``Diamante.app`` (the command
  line is ``Diamante.app/Contents/MacOS/diamante-cli``);
* ``SHA256SUMS-<os>.txt`` for the files above (the release joins them in one
  ``SHA256SUMS.txt``).

Nothing is code-signed (maintainer's decision); macOS gets the ad-hoc signature
PyInstaller always applies, which Apple Silicon needs to run anything.

The smoke test runs ``diamante-cli version`` from each package and checks the version,
then ``Diamante --smoke-test`` (Qt starts offscreen, builds the window and imports every
page, with an empty temporary configuration; no server is contacted).
"""

from __future__ import annotations

import argparse
import hashlib
import os
import platform
import plistlib
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from diamante import __version__  # noqa: E402

SPEC = ROOT / "packaging" / "diamante.spec"
APPIMAGE_FILES = ROOT / "packaging" / "appimage"
ASSETS = ROOT / "diamante" / "assets"
DIST = ROOT / "dist"
WORK = ROOT / "build"
OS_NAME = {"win32": "windows", "darwin": "macos"}.get(sys.platform, "linux")
EXE = ".exe" if OS_NAME == "windows" else ""
DITTO = "/usr/bin/ditto"  # macOS archiver that keeps bundles intact


def arch_name(machine: str | None = None) -> str:
    """Architecture in file names: x86_64, arm64 (macOS) or aarch64 (Linux, as AppImage)."""
    m = (machine or platform.machine()).lower()
    if m in ("amd64", "x86_64", "x64"):
        return "x86_64"
    if m in ("arm64", "aarch64"):
        return "arm64" if OS_NAME == "macos" else "aarch64"
    return m


def pyinstaller(mode: str) -> Path:
    import PyInstaller.__main__  # build dependency: pip install -e ".[build]"

    out = DIST / mode
    shutil.rmtree(out, ignore_errors=True)
    os.environ["DIAMANTE_BUILD_MODE"] = mode
    PyInstaller.__main__.run(
        [
            str(SPEC),
            "--noconfirm",
            "--clean",
            "--distpath",
            str(out),
            "--workpath",
            str(WORK / mode),
        ]
    )
    return out


def smoke(cmd: list[str], env: dict[str, str] | None = None) -> None:
    result = subprocess.run(  # noqa: S603 - our own freshly built executable
        [*cmd, "version"],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
        env={**os.environ, **(env or {})},
    )
    if result.returncode != 0 or __version__ not in result.stdout:
        raise SystemExit(f"Smoke test failed for {cmd}:\n{result.stdout}\n{result.stderr}")
    print(f"smoke ok: {' '.join(Path(c).name for c in cmd)} -> {result.stdout.splitlines()[0]}")


def smoke_gui(cmd: list[str], env: dict[str, str] | None = None) -> None:
    with tempfile.TemporaryDirectory() as config:
        full = {
            **os.environ,
            **(env or {}),
            "QT_QPA_PLATFORM": "offscreen",
            "DIAMANTE_CONFIG_DIR": config,
        }
        result = subprocess.run(  # noqa: S603 - our own freshly built executable
            [*cmd, "--smoke-test"], env=full, timeout=180, check=False
        )
    if result.returncode != 0:
        raise SystemExit(f"GUI smoke test failed for {cmd}: exit code {result.returncode}")
    print(f"smoke ok: {Path(cmd[0]).name} --smoke-test")


def zip_dir(folder: Path, target: Path) -> Path:
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(folder.rglob("*")):
            if path.is_file():
                zf.write(path, Path(folder.name) / path.relative_to(folder))
    return target


def sha256sums(files: list[Path]) -> Path:
    lines = []
    for f in files:
        digest = hashlib.sha256(f.read_bytes()).hexdigest()
        lines.append(f"{digest}  {f.name}")
    out = DIST / f"SHA256SUMS-{OS_NAME}.txt"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


# --------------------------------------------------------------------------- Windows
def build_windows(modes: tuple[str, ...], check: bool) -> list[Path]:
    release: list[Path] = []
    for mode in modes:
        out = pyinstaller(mode)
        if mode == "onefile":
            if check:
                smoke([str(out / f"diamante-cli{EXE}")])
                smoke_gui([str(out / f"Diamante{EXE}")])
            for name in ("Diamante", "diamante-cli"):
                dst = DIST / f"{name}-{__version__}-windows{EXE}"
                shutil.copy2(out / f"{name}{EXE}", dst)
                release.append(dst)
        else:
            folder = out / "Diamante"
            if check:
                smoke([str(folder / f"diamante-cli{EXE}")])
                smoke_gui([str(folder / f"Diamante{EXE}")])
            release.append(zip_dir(folder, DIST / f"Diamante-{__version__}-windows-onedir.zip"))
    return release


# --------------------------------------------------------------------------- Linux
def make_appdir(folder: Path, appdir: Path) -> Path:
    """AppImage layout: AppRun, desktop entry and icon at the top, the program in
    usr/lib/diamante."""
    shutil.rmtree(appdir, ignore_errors=True)
    (appdir / "usr" / "lib").mkdir(parents=True)
    shutil.copytree(folder, appdir / "usr" / "lib" / "diamante", symlinks=True)
    shutil.copy2(APPIMAGE_FILES / "AppRun", appdir / "AppRun")
    (appdir / "AppRun").chmod(0o755)
    shutil.copy2(APPIMAGE_FILES / "diamante.desktop", appdir / "diamante.desktop")
    shutil.copy2(ASSETS / "diamante.png", appdir / "diamante.png")
    (appdir / ".DirIcon").symlink_to("diamante.png")
    return appdir


def build_linux(check: bool, tool: str | None, runtime: str | None) -> list[Path]:
    if not tool or not runtime:
        raise SystemExit(
            "The AppImage needs appimagetool and its runtime file: "
            "--appimagetool PATH --appimage-runtime PATH (see .github/workflows/release.yml)"
        )
    folder = pyinstaller("onedir") / "Diamante"
    if check:
        smoke([str(folder / "diamante-cli")])
        smoke_gui([str(folder / "Diamante")])
    appdir = make_appdir(folder, WORK / "AppDir")
    arch = arch_name()
    target = DIST / f"Diamante-{__version__}-linux-{arch}.AppImage"
    target.unlink(missing_ok=True)
    # The tool is itself an AppImage: extract-and-run needs no FUSE on the build machine.
    env = {**os.environ, "ARCH": arch, "APPIMAGE_EXTRACT_AND_RUN": "1"}
    subprocess.run(  # noqa: S603 - pinned build tool, arguments are our own paths
        [tool, "--no-appstream", "--runtime-file", runtime, str(appdir), str(target)],
        env=env,
        check=True,
    )
    if check:
        run = {"APPIMAGE_EXTRACT_AND_RUN": "1"}
        smoke([str(target), "--cli"], run)
        with tempfile.TemporaryDirectory() as tmp:
            link = Path(tmp) / "diamante-cli"
            link.symlink_to(target)
            smoke([str(link)], run)
        smoke_gui([str(target)], run)
    return [target]


# --------------------------------------------------------------------------- macOS
def check_bundle(app: Path) -> None:
    with (app / "Contents" / "Info.plist").open("rb") as fh:
        info = plistlib.load(fh)
    problems = []
    if info.get("CFBundleExecutable") != "Diamante":
        problems.append(f"CFBundleExecutable is {info.get('CFBundleExecutable')!r}")
    if info.get("LSBackgroundOnly"):
        problems.append("LSBackgroundOnly would hide the window")
    if info.get("CFBundleShortVersionString") != __version__:
        problems.append(f"version {info.get('CFBundleShortVersionString')!r}")
    if problems:
        raise SystemExit(f"Wrong app bundle {app}: {'; '.join(problems)}")
    print(f"bundle ok: {app.name} {__version__}")


def build_macos(check: bool) -> list[Path]:
    app = pyinstaller("onedir") / "Diamante.app"
    check_bundle(app)
    macos = app / "Contents" / "MacOS"
    if check:
        smoke([str(macos / "diamante-cli")])
        smoke_gui([str(macos / "Diamante")])
    target = DIST / f"Diamante-{__version__}-macos-{arch_name()}.zip"
    target.unlink(missing_ok=True)
    # ditto keeps the bundle's symbolic links, permissions and signature (zipfile does not).
    subprocess.run(  # noqa: S603 - system tool, arguments are our own paths
        [DITTO, "-c", "-k", "--sequesterRsrc", "--keepParent", str(app), str(target)],
        check=True,
    )
    if check:
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(  # noqa: S603 - system tool
                [DITTO, "-x", "-k", str(target), tmp], check=True
            )
            smoke([str(Path(tmp) / "Diamante.app" / "Contents" / "MacOS" / "diamante-cli")])
    return [target]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--mode", choices=("onefile", "onedir", "both"), default="both")
    parser.add_argument("--no-smoke", action="store_true")
    parser.add_argument("--appimagetool", default=os.environ.get("APPIMAGETOOL"))
    parser.add_argument("--appimage-runtime", default=os.environ.get("APPIMAGE_RUNTIME"))
    args = parser.parse_args()
    check = not args.no_smoke
    DIST.mkdir(exist_ok=True)
    if OS_NAME == "windows":
        modes = ("onefile", "onedir") if args.mode == "both" else (args.mode,)
        release = build_windows(modes, check)
    else:
        if args.mode == "onefile":
            raise SystemExit(f"--mode onefile is built on Windows only, not on {OS_NAME}")
        if OS_NAME == "macos":
            release = build_macos(check)
        else:
            release = build_linux(check, args.appimagetool, args.appimage_runtime)
    sums = sha256sums(release)
    for f in [*release, sums]:
        print(f"built: {f.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
