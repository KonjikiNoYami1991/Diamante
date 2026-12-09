"""Build the Windows executables with PyInstaller (development / release tool).

    python tools/build.py                 # onefile + onedir, then smoke test
    python tools/build.py --mode onedir   # one layout only
    python tools/build.py --no-smoke

Outputs in ``dist/``:

* ``Diamante-<version>-windows.exe`` and ``diamante-cli-<version>-windows.exe`` (onefile);
* ``Diamante-<version>-windows-onedir.zip`` (both executables in one folder);
* ``SHA256SUMS.txt``.

The smoke test runs ``diamante-cli version`` from each layout and checks the version,
then ``Diamante --smoke-test`` (Qt starts offscreen, builds the window and imports every
page, with an empty temporary configuration; no server is contacted).
"""

from __future__ import annotations

import argparse
import hashlib
import os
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
DIST = ROOT / "dist"
WORK = ROOT / "build"
EXE = ".exe" if sys.platform == "win32" else ""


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


def smoke(cli: Path) -> None:
    result = subprocess.run(  # noqa: S603 - our own freshly built executable
        [str(cli), "version"], capture_output=True, text=True, timeout=120, check=False
    )
    if result.returncode != 0 or __version__ not in result.stdout:
        raise SystemExit(f"Smoke test failed for {cli}:\n{result.stdout}\n{result.stderr}")
    print(f"smoke ok: {cli.name} -> {result.stdout.splitlines()[0]}")


def smoke_gui(gui: Path) -> None:
    with tempfile.TemporaryDirectory() as config:
        env = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "DIAMANTE_CONFIG_DIR": config}
        result = subprocess.run(  # noqa: S603 - our own freshly built executable
            [str(gui), "--smoke-test"], env=env, timeout=180, check=False
        )
    if result.returncode != 0:
        raise SystemExit(f"GUI smoke test failed for {gui}: exit code {result.returncode}")
    print(f"smoke ok: {gui.name} --smoke-test")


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
    out = DIST / "SHA256SUMS.txt"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--mode", choices=("onefile", "onedir", "both"), default="both")
    parser.add_argument("--no-smoke", action="store_true")
    args = parser.parse_args()
    modes = ("onefile", "onedir") if args.mode == "both" else (args.mode,)
    release: list[Path] = []
    for mode in modes:
        out = pyinstaller(mode)
        if mode == "onefile":
            cli = out / f"diamante-cli{EXE}"
            if not args.no_smoke:
                smoke(cli)
                smoke_gui(out / f"Diamante{EXE}")
            for name in ("Diamante", "diamante-cli"):
                src = out / f"{name}{EXE}"
                dst = DIST / f"{name}-{__version__}-windows{EXE}"
                shutil.copy2(src, dst)
                release.append(dst)
        else:
            folder = out / "Diamante"
            if not args.no_smoke:
                smoke(folder / f"diamante-cli{EXE}")
                smoke_gui(folder / f"Diamante{EXE}")
            release.append(zip_dir(folder, DIST / f"Diamante-{__version__}-windows-onedir.zip"))
    sums = sha256sums(release)
    for f in [*release, sums]:
        print(f"built: {f.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
