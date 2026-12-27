"""docs/SOURCES.md lists exactly the SOAP requests and catalogue sizes of the code."""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCES = (ROOT / "docs" / "SOURCES.md").read_text(encoding="utf-8")
LINK = re.compile(
    r"\| \[(\w+)\]\(https://docs\.zextras\.com/apidoc/api-reference/(\w+)/(\w+)\.html\)"
)


def test_every_request_used_is_linked():
    used: set[str] = set()
    for path in (ROOT / "diamante").rglob("*.py"):
        used |= set(re.findall(r'"([A-Z][A-Za-z]+)Request"', path.read_text(encoding="utf-8")))
    links = LINK.findall(SOURCES)
    assert all(label == page for label, _service, page in links)
    assert {page for _label, _service, page in links} == used


def test_italian_page_has_the_same_requests():
    italian = (ROOT / "docs" / "SOURCES.it.md").read_text(encoding="utf-8")
    assert LINK.findall(italian) == LINK.findall(SOURCES)


def test_catalogue_sizes():
    for name in ("accounts/features.json", "servers/config.json", "domains/domain.json"):
        data = json.loads((ROOT / "diamante" / "modules" / name).read_text(encoding="utf-8"))
        row = re.search(rf"`diamante/modules/{re.escape(name)}` \| (\d+) \|", SOURCES)
        assert row and int(row[1]) == len(data)
