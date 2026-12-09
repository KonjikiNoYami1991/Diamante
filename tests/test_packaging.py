"""Packaging helpers: version resource generated from __version__, build files present."""

from __future__ import annotations

import ast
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
