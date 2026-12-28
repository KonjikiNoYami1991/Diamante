"""Every English text in the code has its Italian translation, and nothing is left over."""

from __future__ import annotations

import ast
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

import diamante
from diamante.cli import localize
from diamante.cli.main import app
from diamante.core.i18n import load_source_catalog, set_language, tr
from diamante.modules.accounts.api import ADDRESS_OF
from diamante.modules.compare.diff import OWN_WORDS

ROOT = Path(__file__).resolve().parent.parent


def texts_in_code() -> set[str]:
    out = {
        diamante.TAGLINE,
        diamante.TRADEMARK_NOTICE,
        *localize.TYPER_WORDS,
        *OWN_WORDS,
        *ADDRESS_OF,
    }
    out |= {text for _, text in localize.USAGE_ERRORS}
    command = localize.get_command(app)
    out |= {localize.help_key(text) for _, text in localize.help_texts(command)}
    for path in (ROOT / "diamante").rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            called = isinstance(node, ast.Call) and getattr(node.func, "id", "") == "tr"
            if called and isinstance(node.args[0], ast.Constant):
                out.add(node.args[0].value)
    return out


def test_every_text_is_translated_and_none_is_unused():
    assert texts_in_code() ^ set(load_source_catalog("it")) == set()


def test_translations_keep_the_placeholders():
    def fields(text: str) -> list[str]:
        return sorted(re.findall(r"\{[^{}]*\}", text.replace("{{name}}", "{{nome}}")))

    for english, italian in load_source_catalog("it").items():
        assert fields(english) == fields(italian), english


def test_no_error_is_raised_in_one_language_only():
    """An exception's words always go through ``tr`` or ``t``."""
    for path in (ROOT / "diamante").rglob("*.py"):
        if path.name == "i18n.py" or path.parent.name == "modules":
            continue  # programming errors
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not (isinstance(node, ast.Raise) and isinstance(node.exc, ast.Call)):
                continue
            for arg in node.exc.args:
                parts = arg.values if isinstance(arg, ast.JoinedStr) else [arg]
                words = "".join(str(p.value) for p in parts if isinstance(p, ast.Constant))
                if words == "unreachable":
                    continue
                assert not re.search(r"[a-z]{3}", words), f"{path.name}:{node.lineno} {words}"


@pytest.mark.parametrize(
    ("message", "shown"),
    [
        ("Missing option '--server' / '-s'.", "Manca: opzione '--server' / '-s'."),
        ("No such command 'lst'. Did you mean 'list'?", "Forse intendevi 'list'?"),
        ("No such option: --war (Possible options: --warn)", "(Opzioni possibili: --warn)"),
        ("Invalid value for '--warn': Input should be a valid number, x", "serve un numero."),
        ("something new from typer", "something new from typer"),
    ],
)
def test_usage_errors(message, shown):
    assert shown in localize.usage_error(message)


@pytest.mark.parametrize(
    ("language", "expected"),
    [
        ("it", ("Uso: diamante check", "Opzioni", "Comandi", "Mostra questo messaggio ed esce")),
        ("en", ("Usage: diamante check", "Options", "Commands", "Show this message and exit")),
    ],
)
def test_help_in_both_languages(config_dir, language, expected):
    config_dir.mkdir(parents=True, exist_ok=True)
    (config_dir / "settings.json").write_text(json.dumps({"language": language}), "utf-8")
    done = subprocess.run(
        [sys.executable, "-c", "from diamante.cli.main import run; run()", "check", "--help"],
        capture_output=True,
        encoding="utf-8",
        env={**os.environ, "PYTHONUTF8": "1", "COLUMNS": "120"},
        check=True,
    )
    shown = re.sub(r"\x1b\[[0-9;]*m", "", done.stdout)  # GitHub Actions turns colours on
    for text in expected:
        assert text.replace("diamante", "-c") in shown or text in shown


def test_tr_formats_and_falls_back(english):
    assert tr("Folder not found: {path}", path="/x") == "Folder not found: /x"
    set_language("it")
    assert tr("Folder not found: {path}", path="/x") == "Cartella non trovata: /x"
    assert tr("not in the catalogue {n}", n=1) == "not in the catalogue 1"
