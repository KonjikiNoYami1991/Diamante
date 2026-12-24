"""Release notes for a version, in Italian and English, from CHANGELOG.it.md and CHANGELOG.md.

Usage: ``python tools/release_notes.py 1.1.0 > notes.md``. Prints the version's section
of each language (without its heading) and a short footer. Fails when a section is missing,
when the two languages do not have the same headings and items, or when the text holds
something that must never be published, such as a link to a Claude session.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHANGELOG = ROOT / "CHANGELOG.md"
CHANGELOG_IT = ROOT / "CHANGELOG.it.md"
REPOSITORY = "https://github.com/KonjikiNoYami1991/Diamante"

FOOTER = (
    "Downloads are not code-signed: check them against `SHA256SUMS.txt` and see the README "
    "(Download) for how to open them the first time.\n\n"
    "Not affiliated with or endorsed by Zextras. Carbonio and Zextras are trademarks of "
    "Zextras s.r.l."
)

FOOTER_IT = (
    "I file da scaricare non sono firmati: controllali con `SHA256SUMS.txt` e leggi nel README "
    "(Scaricare) come aprirli la prima volta.\n\n"
    "Non affiliato a Zextras né approvato da Zextras. Carbonio e Zextras sono marchi di "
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
        raise ValueError(f"The changelog has no section for {version}.")
    rest = text[match.end() :]
    nxt = re.search(r"^## \[", rest, re.MULTILINE)
    body = (rest[: nxt.start()] if nxt else rest).strip()
    if not body:
        raise ValueError(f"The changelog section for {version} is empty.")
    return body


def check_publishable(text: str) -> None:
    for pattern in FORBIDDEN:
        if pattern.search(text):
            raise ValueError(f"Not publishable: the text matches {pattern.pattern!r}.")


def outline(body: str) -> list[int]:
    """How many items each ``###`` part of a section has: the same in both languages."""
    return [len(re.findall(r"^- ", part, re.MULTILINE)) for part in re.split(r"(?m)^### ", body)]


def absolute_links(text: str) -> str:
    """Links to files of the repository: on a release page relative ones lead nowhere."""
    return re.sub(r"\]\((?!https?://|#)([^)\s]+)\)", rf"]({REPOSITORY}/blob/main/\1)", text)


def notes(version: str, english: str, italian: str) -> str:
    en, it = section(english, version), section(italian, version)
    if outline(en) != outline(it):
        raise ValueError(
            f"{version}: CHANGELOG.md and CHANGELOG.it.md differ in parts or items "
            f"({outline(en)} / {outline(it)})."
        )
    out = (
        "**🇮🇹 Italiano** qui sotto · **🇬🇧 English** below the Italian text\n\n"
        f"# 🇮🇹 Italiano\n\n{it}\n\n{FOOTER_IT}\n\n---\n\n"
        f"# 🇬🇧 English\n\n{en}\n\n{FOOTER}\n"
    )
    out = absolute_links(out)
    check_publishable(out)
    return out


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("Usage: python tools/release_notes.py <version>", file=sys.stderr)
        return 2
    version = argv[0].removeprefix("v")
    try:
        text = notes(
            version,
            CHANGELOG.read_text(encoding="utf-8"),
            CHANGELOG_IT.read_text(encoding="utf-8"),
        )
        # Always UTF-8: a Windows console or redirect may default to a legacy code page.
        sys.stdout.buffer.write(text.encode("utf-8"))
        sys.stdout.flush()
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
