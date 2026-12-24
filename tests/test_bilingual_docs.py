"""The README, guides and changelog say the same in English and Italian (same structure)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
GUIDES = ("CONTRIBUTING", "SECURITY", "docs/SOURCES", "docs/REAL_SERVER_CHECKS")


def shape(text: str) -> dict[str, object]:
    code = re.findall(r"^```.*?^```$", text, re.DOTALL | re.MULTILINE)
    prose = re.sub(r"^```.*?^```$", "", text, flags=re.DOTALL | re.MULTILINE)
    return {
        "headings": [len(h) for h in re.findall(r"^(#+) ", prose, re.MULTILINE)],
        "items": len(re.findall(r"^\s*(?:-|\d+\.) ", prose, re.MULTILINE)),
        "table rows": len(re.findall(r"^\|", prose, re.MULTILINE)),
        "sections to open": prose.count("<details>"),
        "code": [re.sub(r"\s+# .*", "", block) for block in code],
    }


@pytest.mark.parametrize("name", GUIDES)
def test_guides_match(name):
    english = (ROOT / f"{name}.md").read_text(encoding="utf-8")
    italian = (ROOT / f"{name}.it.md").read_text(encoding="utf-8")
    assert shape(english) == shape(italian)
    file = Path(name).name
    assert f"[Italiano]({file}.it.md)" in english and f"[English]({file}.md)" in italian


def part(text: str, start: str, end: str) -> str:
    return text[text.index(start) : text.index(end, text.index(start))]


def test_readme_command_line_and_limits_match():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    pairs = (
        (("\n## Command line", "\n## Carbonio"), ("\n### Riga di comando", "\n### Versioni")),
        (("\n## Carbonio", "\n## Development"), ("\n### Versioni", "\n### Sviluppo")),
        (("\n## Development", "\n---"), ("\n### Sviluppo", "\n---")),
    )
    for english, italian in pairs:
        one, two = shape(part(text, *english)), shape(part(text, *italian))
        one.pop("headings"), two.pop("headings")
        assert one == two


def test_changelogs_match_since_1_3_0():
    from tools.release_notes import outline

    def versions(name: str) -> dict[str, list[int]]:
        text = (ROOT / name).read_text(encoding="utf-8")
        parts = re.split(r"^## \[([^\]]+)\][^\n]*\n", text, flags=re.MULTILINE)
        return {v: outline(body) for v, body in zip(parts[1::2], parts[2::2], strict=True)}

    english, italian = versions("CHANGELOG.md"), versions("CHANGELOG.it.md")
    assert italian and "1.2.0" not in italian
    assert {v: english[v] for v in italian} == italian
    assert list(english)[: len(italian)] == list(italian)
