"""The README, guides and changelog say the same in English and Italian (same structure)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
GUIDES = ("README", "CONTRIBUTING", "SECURITY", "docs/SOURCES", "docs/REAL_SERVER_CHECKS")
NOTES = ("docs/ROADMAP", "TODO")


def shape(text: str) -> dict[str, object]:
    code = re.findall(r"^```.*?^```$", text, re.DOTALL | re.MULTILINE)
    prose = re.sub(r"^```.*?^```$", "", text, flags=re.DOTALL | re.MULTILINE)
    return {
        "headings": [len(h) for h in re.findall(r"^(#+) ", prose, re.MULTILINE)],
        "items": len(re.findall(r"^\s*(?:-|\d+\.) ", prose, re.MULTILINE)),
        "table rows": len(re.findall(r"^\|", prose, re.MULTILINE)),
        "sections to open": prose.count("<details>"),
        "notes": re.findall(r"^> \[!(\w+)\]", prose, re.MULTILINE),
        "pictures": prose.count("<img "),
        # Commands are the same in both pages; a "text" block is output, shown in each language.
        "code": [
            "output" if block.startswith("```text") else re.sub(r"\s+# .*", "", block)
            for block in code
        ],
    }


@pytest.mark.parametrize("name", GUIDES)
def test_guides_match(name):
    english = (ROOT / f"{name}.md").read_text(encoding="utf-8")
    italian = (ROOT / f"{name}.it.md").read_text(encoding="utf-8")
    assert shape(english) == shape(italian)
    file = Path(name).name
    assert f'<a href="{file}.it.md">Italiano</a>' in english
    assert f'<a href="{file}.md">English</a>' in italian


@pytest.mark.parametrize("name", NOTES)
def test_working_notes_match(name):
    english = (ROOT / f"{name}.md").read_text(encoding="utf-8")
    italian = (ROOT / f"{name}.it.md").read_text(encoding="utf-8")
    assert shape(english) == shape(italian)
    file = Path(name).name
    assert f"[Italiano]({file}.it.md)" in english and f"[English]({file}.md)" in italian


@pytest.mark.parametrize("name", (*GUIDES, *NOTES, "CHANGELOG"))
@pytest.mark.parametrize("suffix", (".md", ".it.md"))
def test_local_links_and_pictures_exist(name, suffix):
    path = ROOT / f"{name}{suffix}"
    text = path.read_text(encoding="utf-8")
    found = re.findall(r"\]\(([^)\s]+)\)|(?:href|src|srcset)=\"([^\"]+)\"", text)
    for link in (a or b for a, b in found):
        if not link.startswith(("https://", "#")):
            assert (path.parent / link.split("#")[0]).exists(), link


def test_changelogs_match():
    from tools.release_notes import outline

    def versions(name: str) -> dict[str, list[int]]:
        text = (ROOT / name).read_text(encoding="utf-8")
        parts = re.split(r"^## \[([^\]]+)\][^\n]*\n", text, flags=re.MULTILINE)
        return {v: outline(body) for v, body in zip(parts[1::2], parts[2::2], strict=True)}

    english, italian = versions("CHANGELOG.md"), versions("CHANGELOG.it.md")
    assert "0.1.0" in italian
    assert list(english.items()) == list(italian.items())
