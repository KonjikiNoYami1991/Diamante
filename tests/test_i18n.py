from __future__ import annotations

import re
import string
from pathlib import Path

import pytest

from diamante.core.i18n import AVAILABLE_LANGUAGES, Translator, load_catalog

PKG = Path(__file__).resolve().parent.parent / "diamante"


def _fields(text: str) -> set[str]:
    return {name for _, name, _, _ in string.Formatter().parse(text) if name}


def test_catalogs_have_same_keys_and_placeholders():
    it, en = load_catalog("it"), load_catalog("en")
    assert set(it) == set(en)
    for key in it:
        assert _fields(it[key]) == _fields(en[key]), key


def test_every_literal_key_used_in_code_exists():
    pattern = re.compile(r"""\bt\(\s*["']([a-z0-9_.]+)["']\s*[,)]""")
    used = set()
    for path in PKG.rglob("*.py"):
        used |= set(pattern.findall(path.read_text(encoding="utf-8")))
    catalog = load_catalog("en")
    missing = sorted(k for k in used if k not in catalog)
    assert not missing, missing


def test_dynamic_key_families_complete():
    catalog = load_catalog("it")
    for kind in ("auth", "tls", "network", "permission", "2fa", "config", "server"):
        assert f"conn.err.{kind}" in catalog
    for mode in ("verify", "ca_bundle", "insecure"):
        assert f"tls.{mode}" in catalog
    for theme in ("light", "dark", "high_contrast"):
        assert f"theme.{theme}" in catalog
    for lang in AVAILABLE_LANGUAGES:
        assert f"lang.{lang}" in catalog


def test_translator_fallbacks():
    tr = Translator("en")
    assert tr.t("dialog.save") == "Save"
    assert tr.t("does.not.exist") == "does.not.exist"
    assert "lab" in tr.t("cli.profile_saved", name="lab")
    assert Translator("xx").language == "it"
    with pytest.raises(ValueError):
        tr.set_language("xx")
