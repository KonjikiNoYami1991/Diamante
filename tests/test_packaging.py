"""Packaging helpers: version resource generated from __version__, build files present."""

from __future__ import annotations

import ast
import os
import re
from pathlib import Path

import pytest

from diamante import __version__
from tools import version_info

ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.parametrize(
    ("version", "expected"),
    [
        ("0.8.0", (0, 8, 0, 0)),
        ("1.2", (1, 2, 0, 0)),
        ("v2.0.1rc1", (2, 0, 1, 0)),
        ("1.2.3.4", (1, 2, 3, 4)),
    ],
)
def test_version_tuple(version, expected):
    assert version_info.version_tuple(version) == expected


@pytest.mark.parametrize("bad", ["", "abc", "70000.1"])
def test_version_tuple_rejects(bad):
    with pytest.raises(ValueError):
        version_info.version_tuple(bad)


def test_render_is_a_valid_literal_with_the_package_version(tmp_path):
    text = version_info.render("diamante-cli.exe", "command line")
    tree = ast.parse(text)  # PyInstaller evaluates this file: it must be valid Python
    call = tree.body[0].value
    assert isinstance(call, ast.Call) and call.func.id == "VSVersionInfo"
    assert f"'FileVersion', '{__version__}'" in text
    assert "'CompanyName', 'Diamante contributors'" in text
    assert "'OriginalFilename', 'diamante-cli.exe'" in text
    assert "Zextras s.r.l." in text  # trademark notice
    path = version_info.write(tmp_path / "v.txt", "Diamante.exe", "gui")
    assert path.read_text(encoding="utf-8").startswith("# Generated")


def test_quotes_are_escaped():
    text = version_info.render("x.exe", 'it\'s "quoted"')
    ast.parse(text)


def test_build_files_present():
    spec = (ROOT / "packaging" / "diamante.spec").read_text(encoding="utf-8")
    assert "upx=False" in spec and "diamante-cli" in spec and "COLLECT" in spec
    for entry in ("gui_entry.py", "cli_entry.py"):
        ast.parse((ROOT / "packaging" / entry).read_text(encoding="utf-8"))
    assert (ROOT / "diamante" / "assets" / "diamante.ico").stat().st_size > 0


def test_cli_entry_does_not_import_the_gui():
    import subprocess
    import sys

    code = (
        "import sys, runpy; sys.argv=['x','version']\n"
        "try:\n runpy.run_path(r'%s', run_name='__main__')\n"
        "except SystemExit: pass\n"
        "bad=[m for m in sys.modules if m.startswith(('PySide6','shiboken6','diamante.qt'))"
        " or m.endswith('.qt')]\n"
        "print('GUI:'+','.join(bad))\n"
    ) % (ROOT / "packaging" / "cli_entry.py")
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, timeout=60, check=False
    )
    assert "GUI:\n" in result.stdout or result.stdout.strip().endswith("GUI:"), result.stdout


def test_cli_build_excludes_every_module_page():
    spec = (ROOT / "packaging" / "diamante.spec").read_text(encoding="utf-8")
    pages = sorted((ROOT / "diamante" / "modules").glob("*/qt.py"))
    assert pages
    for page in pages:
        assert f'"{page.parent.name}"' in spec, page.parent.name


def test_assets_present():
    assets = ROOT / "diamante" / "assets"
    assert (assets / "diamante.ico").read_bytes()[:4] == b"\x00\x00\x01\x00"
    assert (assets / "diamante.png").read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


# -- M18: Linux AppImage and macOS app bundle -----------------------------------
def test_icns_holds_png_images_of_every_size():
    import struct

    data = (ROOT / "diamante" / "assets" / "diamante.icns").read_bytes()
    assert data[:4] == b"icns" and struct.unpack(">I", data[4:8])[0] == len(data)
    kinds, pos = {}, 8
    while pos < len(data):
        kind, size = data[pos : pos + 4], struct.unpack(">I", data[pos + 4 : pos + 8])[0]
        assert data[pos + 8 : pos + 16] == b"\x89PNG\r\n\x1a\n"
        kinds[kind] = struct.unpack(">I", data[pos + 24 : pos + 28])[0]  # PNG width
        pos += size
    assert pos == len(data)
    assert kinds[b"icp4"] == 16 and kinds[b"ic08"] == 256 and kinds[b"ic09"] == 512


def test_appdir_layout_and_launcher(tmp_path):
    from tools import build

    program = tmp_path / "onedir" / "Diamante"
    (program / "_internal").mkdir(parents=True)
    (program / "Diamante").write_text("gui", encoding="ascii")
    appdir = build.make_appdir(program, tmp_path / "AppDir")
    assert (appdir / "usr" / "lib" / "diamante" / "Diamante").read_text(encoding="ascii") == "gui"
    assert os.access(appdir / "AppRun", os.X_OK)
    assert (appdir / ".DirIcon").resolve() == (appdir / "diamante.png").resolve()
    desktop = (appdir / "diamante.desktop").read_text(encoding="utf-8")
    assert "Icon=diamante\n" in desktop and "Exec=Diamante\n" in desktop
    assert "Carbonio" in desktop and "Zextras" not in desktop
    launcher = (appdir / "AppRun").read_text(encoding="utf-8")
    assert launcher.startswith("#!/bin/sh\n")
    assert 'diamante-cli*) exec "$BIN/diamante-cli"' in launcher and '"$1" = "--cli"' in launcher


def test_arch_names():
    from tools import build

    assert build.arch_name("AMD64") == "x86_64"
    assert build.arch_name("x86_64") == "x86_64"
    assert build.arch_name("arm64") in ("arm64", "aarch64")


def test_bundle_check(tmp_path, monkeypatch):
    import plistlib

    from tools import build

    app = tmp_path / "Diamante.app"
    (app / "Contents").mkdir(parents=True)
    info = {"CFBundleExecutable": "Diamante", "CFBundleShortVersionString": __version__}
    (app / "Contents" / "Info.plist").write_bytes(plistlib.dumps(info))
    build.check_bundle(app)
    info["LSBackgroundOnly"] = True
    (app / "Contents" / "Info.plist").write_bytes(plistlib.dumps(info))
    with pytest.raises(SystemExit, match="LSBackgroundOnly"):
        build.check_bundle(app)


def test_spec_bundle_settings():
    spec = (ROOT / "packaging" / "diamante.spec").read_text(encoding="utf-8")
    assert "BUNDLE(" in spec and '"LSBackgroundOnly": False' in spec
    assert "Not affiliated with or endorsed by Zextras" in spec


def test_release_workflow_pins_the_appimage_tools():
    import re

    text = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    for name in ("APPIMAGETOOL", "APPIMAGE_RUNTIME"):
        url = re.search(rf"^  {name}_URL: (\S+)$", text, re.M)
        digest = re.search(rf"^  {name}_SHA256: ([0-9a-f]{{64}})$", text, re.M)
        assert url and digest, name
        assert "/continuous/" not in url.group(1)  # a fixed release, never a moving one
        assert f"${name}_SHA256" in text  # checked before use
    assert "workflow_dispatch" in text
    assert "if: startsWith(github.ref, 'refs/tags/v')" in text  # trial runs publish nothing
    for os_name in ("windows-latest", "ubuntu-22.04", "macos-latest"):
        assert os_name in text


# --------------------------------------------------------------------------- release notes
def test_release_notes_from_the_changelog():
    from tools import release_notes

    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    italian = (ROOT / "CHANGELOG.it.md").read_text(encoding="utf-8")
    out = release_notes.notes(__version__, text, italian)
    assert 0 < out.index("# 🇮🇹 Italiano") < out.index("# 🇬🇧 English")
    assert "Not affiliated with or endorsed by Zextras" in out
    assert "Non affiliato a Zextras" in out
    assert not re.search(r"\]\((?!https://|#)", out)  # relative links lead nowhere there
    assert "## [" not in out  # only this version's section
    sample = "## [Unreleased]\n\n## [2.0.0] - x\n\n### Added\n- A.\n\n## [1.0.0]\n- old\n"
    assert release_notes.section(sample, "2.0.0") == "### Added\n- A."
    with pytest.raises(ValueError):
        release_notes.section(sample, "3.0.0")  # no section
    with pytest.raises(ValueError):
        release_notes.section(sample, "Unreleased")  # empty
    leaked = sample.replace("- A.", "- A. https://claude.ai/code/session_x")
    with pytest.raises(ValueError):
        release_notes.notes("2.0.0", leaked, sample)
    with pytest.raises(ValueError):  # an item missing in one language
        release_notes.notes("2.0.0", sample.replace("- A.", "- A.\n- B."), sample)


def test_nothing_published_holds_a_claude_session_link():
    text = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    assert "--generate-notes" not in text and "tools/release_notes.py" in text
    for path in (
        "CHANGELOG.md",
        "README.md",
        "SECURITY.md",
        "CONTRIBUTING.md",
        "CLAUDE.md",
        "CHANGELOG.it.md",
    ):
        content = (ROOT / path).read_text(encoding="utf-8")
        assert "claude.ai/code/session" not in content, path


def test_release_notes_print_utf8_whatever_the_console(tmp_path):
    import subprocess
    import sys

    from tools import release_notes

    env = {**os.environ, "PYTHONIOENCODING": "cp1252"}  # the Windows runner's default
    out = subprocess.run(
        [sys.executable, str(ROOT / "tools" / "release_notes.py"), f"v{__version__}"],
        capture_output=True,
        env=env,
        check=True,
    ).stdout.decode("utf-8")
    expected = release_notes.notes(
        __version__,
        (ROOT / "CHANGELOG.md").read_text("utf-8"),
        (ROOT / "CHANGELOG.it.md").read_text("utf-8"),
    )
    assert any(ord(c) > 255 for c in expected)  # something cp1252 alone could not print
    assert out.strip() == expected.strip()
