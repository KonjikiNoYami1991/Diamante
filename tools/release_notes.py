"""Release notes for a version, taken from CHANGELOG.md.

Usage: ``python tools/release_notes.py 1.1.0 > notes.md``. Prints the version's section
(without its heading) and a short footer. Fails when the section is missing or the text
holds something that must never be published, such as a link to a Claude session.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHANGELOG = ROOT / "CHANGELOG.md"

FOOTER = (
    "Downloads are not code-signed: check them against `SHA256SUMS.txt` and see the README "
    "(Download) for how to open them the first time.\n\n"
    "Not affiliated with or endorsed by Zextras. Carbonio and Zextras are trademarks of "
    "Zextras s.r.l."
)

# Never in published text: links to Claude sessions and their commit trailer.
FORBIDDEN = (
    re.compile(r"claude\.ai/code", re.IGNORECASE),
    re.compile(r"Claude-Session", re.IGNORECASE),
)


def section(text: str, version: str) -> str:
    """The body of ``## [version]`` up to the next ``## [`` heading."""
    head = re.compile(rf"^## \[{re.escape(version)}\][^\n]*\n", re.MULTILINE)
    match = head.search(text)
    if match is None:
        raise ValueError(f"CHANGELOG.md has no section for {version}.")
    rest = text[match.end() :]
    nxt = re.search(r"^## \[", rest, re.MULTILINE)
    body = (rest[: nxt.start()] if nxt else rest).strip()
    if not body:
        raise ValueError(f"The CHANGELOG.md section for {version} is empty.")
    return body


def check_publishable(text: str) -> None:
    for pattern in FORBIDDEN:
        if pattern.search(text):
            raise ValueError(f"Not publishable: the text matches {pattern.pattern!r}.")


def notes(version: str, changelog: str) -> str:
    out = f"{section(changelog, version)}\n\n---\n\n{FOOTER}\n"
    check_publishable(out)
    return out


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("Usage: python tools/release_notes.py <version>", file=sys.stderr)
        return 2
    version = argv[0].removeprefix("v")
    try:
        text = notes(version, CHANGELOG.read_text(encoding="utf-8"))
        # Always UTF-8: a Windows console or redirect may default to a legacy code page.
        sys.stdout.buffer.write(text.encode("utf-8"))
        sys.stdout.flush()
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
