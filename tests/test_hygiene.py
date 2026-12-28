"""Repository hygiene: branding rules from CLAUDE.md."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

import diamante

ROOT = Path(__file__).resolve().parent.parent


def test_project_name_has_no_trademarks():
    meta = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    for value in (meta["name"], *meta.get("scripts", {}), *meta.get("gui-scripts", {})):
        assert not re.search(r"carbonio|zextras", value, re.IGNORECASE)


def test_license_and_notice():
    assert "Diamante contributors" in (ROOT / "LICENSE").read_text(encoding="utf-8")
    assert "Not affiliated" in diamante.TRADEMARK_NOTICE
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert diamante.TRADEMARK_NOTICE in readme
    assert diamante.TAGLINE in readme
    assert diamante.TRADEMARK_NOTICE in (ROOT / "README.it.md").read_text(encoding="utf-8")


def test_fixtures_only_use_example_domains():
    host_re = re.compile(r"\b[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:org|com|net|it|loc|local)\b", re.I)
    allowed = re.compile(r"(^|\.)example\.(org|com|net)$", re.I)
    for path in (ROOT / "tests").glob("*.py"):
        # "NAME.it.md" is an Italian document of the repository, not a host
        text = re.sub(r"\.it\.md\b", ".md", path.read_text(encoding="utf-8"))
        for host in host_re.findall(text):
            assert allowed.search(host), f"{path.name}: {host}"
