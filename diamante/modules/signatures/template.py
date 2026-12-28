"""Signature templates: ``{{attribute}}`` placeholders filled from directory attributes.

* Only the placeholders in :data:`PLACEHOLDERS` are allowed (account attributes listed in
  the official attribute table, plus ``name`` = the account address). Anything else is
  rejected when the template is loaded.
* HTML templates get HTML-escaped values; text templates get the plain values.
* A template line whose placeholders are *all* empty for an account is dropped, so
  ``Tel. {{telephoneNumber}}`` disappears for accounts without a phone number.
* Pure string substitution: no expressions, no code (nothing is evaluated).
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass, field

from diamante.core.i18n import tr

PLACEHOLDERS: tuple[str, ...] = (
    "name",
    "displayName",
    "givenName",
    "sn",
    "initials",
    "title",
    "ou",
    "company",
    "physicalDeliveryOfficeName",
    "telephoneNumber",
    "mobile",
    "facsimileTelephoneNumber",
    "pager",
    "street",
    "l",
    "postalCode",
    "st",
    "co",
)
# Directory attributes to read (``name`` is the account name itself).
DIRECTORY_ATTRS: tuple[str, ...] = tuple(p for p in PLACEHOLDERS if p != "name")

_TOKEN = re.compile(r"\{\{\s*([A-Za-z][A-Za-z0-9]*)\s*\}\}")
MAX_TEMPLATE_CHARS = 64 * 1024


class TemplateError(ValueError):
    """The template uses an unknown placeholder or is too large."""


@dataclass(frozen=True)
class Template:
    name: str  # signature name in the mailbox
    html: str | None = None
    text: str | None = None

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise TemplateError(tr("The signature needs a name."))
        if not (self.html or self.text):
            raise TemplateError(tr("Give an HTML and/or a text template."))
        for body in (self.html, self.text):
            if body is None:
                continue
            if len(body) > MAX_TEMPLATE_CHARS:
                raise TemplateError(
                    tr(
                        "Template larger than {max_template_chars} characters.",
                        max_template_chars=MAX_TEMPLATE_CHARS,
                    )
                )
            unknown = sorted(set(placeholders(body)) - set(PLACEHOLDERS))
            if unknown:
                raise TemplateError(
                    tr(
                        "Unknown placeholders: {unknown}. Allowed: {value}",
                        unknown=", ".join(unknown),
                        value=", ".join(PLACEHOLDERS),
                    )
                )


@dataclass(frozen=True)
class Rendered:
    html: str | None
    text: str | None
    missing: tuple[str, ...] = field(default_factory=tuple)  # placeholders left empty

    def contents(self) -> dict[str, str]:
        """Content type -> content, as stored in a signature."""
        out = {}
        if self.text is not None:
            out["text/plain"] = self.text
        if self.html is not None:
            out["text/html"] = self.html
        return out


def placeholders(body: str) -> list[str]:
    return _TOKEN.findall(body)


def _render_body(body: str, values: dict[str, str], escape: bool, missing: set[str]) -> str:
    lines = []
    for line in body.splitlines(keepends=True):
        names = placeholders(line)
        if names and all(not values.get(n) for n in names):
            missing.update(names)
            continue  # nothing to show on this line

        def fill(m: re.Match[str]) -> str:
            value = values.get(m.group(1), "")
            if not value:
                missing.add(m.group(1))
            return html.escape(value, quote=True) if escape else value

        lines.append(_TOKEN.sub(fill, line))
    return "".join(lines)


def render(template: Template, account: str, attrs: dict[str, list[str]]) -> Rendered:
    values = {k: (v[0] if v else "") for k, v in attrs.items()}
    values["name"] = account
    missing: set[str] = set()
    html_out = _render_body(template.html, values, True, missing) if template.html else None
    text_out = _render_body(template.text, values, False, missing) if template.text else None
    return Rendered(html=html_out, text=text_out, missing=tuple(sorted(missing)))
