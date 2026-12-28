"""Onboarding templates: what a new employee gets (class of service, lists, fixed
attributes, address and alias patterns, a signature, access to shared mailboxes).

Templates are kept on this computer, one JSON file per profile in
``<config>/onboarding/<profile id>.json``, and can be exported / imported as JSON to pass
them to colleagues. They never hold secrets: secret attributes are refused, and the
password of a new account is generated when it is created, never stored.

Address patterns use ``{given}``, ``{surname}``, ``{g}`` (first letter of the given name)
and ``{s}`` (first letter of the surname). Names are turned into address parts by
dropping accents, spaces, apostrophes and anything else that is not a letter or a digit
("Nicolò D'Angelo" -> ``nicolo``, ``dangelo``). Pure string substitution: nothing is
evaluated.
"""

from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path
from typing import Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    field_validator,
    model_validator,
)

from diamante.core import paths
from diamante.core.i18n import t, tr
from diamante.core.profiles import atomic_write_json
from diamante.modules.accounts.api import validate_email
from diamante.modules.accounts.shares import normalize_folder
from diamante.modules.bulk.rules import deny_reason
from diamante.modules.signatures.template import Template, TemplateError

FILE_VERSION = 1
PLACEHOLDERS = ("given", "surname", "g", "s")
# Attributes a template may not set: they have their own field, or belong to one person.
OWN_FIELDS = {"zimbracosid": "cos", "zimbrapasswordmustchange": "must_change_password"}
MAX_TEMPLATES = 200
MAX_ITEMS = 100
_TOKEN = re.compile(r"\{([a-z]+)\}")
_PATTERN = re.compile(r"^(?:\{[a-z]+\}|[a-z0-9._-])+$")
_ATTR_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9-]{0,63}$")


class TemplateFileError(ValueError):
    """A template file cannot be read or holds an invalid template."""


def address_part(name: str) -> str:
    """'Nicolò' -> 'nicolo'; "D'Angelo" -> 'dangelo'; 'De Luca' -> 'deluca'."""
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]", "", plain.lower())


def check_pattern(pattern: str) -> str:
    pattern = pattern.strip().lower()
    if not _PATTERN.match(pattern):
        raise ValueError(
            tr(
                "Invalid address pattern {pattern!r}: use letters, digits, . _ - and ",
                pattern=pattern,
            )
            + ", ".join("{" + p + "}" for p in PLACEHOLDERS)
        )
    tokens = _TOKEN.findall(pattern)
    unknown = sorted(set(tokens) - set(PLACEHOLDERS))
    if unknown:
        raise ValueError(
            tr(
                "Unknown placeholders in {pattern!r}: {unknown}",
                pattern=pattern,
                unknown=", ".join(unknown),
            )
        )
    if not tokens:
        raise ValueError(
            tr("The address pattern {pattern!r} needs a placeholder.", pattern=pattern)
        )
    return pattern


def fill_pattern(pattern: str, given: str, surname: str) -> str:
    """The local part for a person: ``{given}.{surname}`` -> ``mario.rossi``."""
    values = {
        "given": address_part(given),
        "surname": address_part(surname),
    }
    values["g"] = values["given"][:1]
    values["s"] = values["surname"][:1]
    used = set(_TOKEN.findall(pattern))
    empty = sorted(p for p in used if not values[p])
    if empty:
        raise ValueError(tr("Give the given name and the surname (letters or digits)."))
    local = _TOKEN.sub(lambda m: values[m.group(1)], check_pattern(pattern))
    local = re.sub(r"([._-])[._-]+", r"\1", local).strip("._-")
    if not local:
        raise ValueError(tr("The pattern {pattern!r} gives an empty address.", pattern=pattern))
    return local


class SignatureSpec(BaseModel):
    """An institutional signature written into the new mailbox (see the Signatures page
    for the placeholders, e.g. ``{{displayName}}``)."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=80)
    html: str | None = None
    text: str | None = None
    set_default: bool = True

    def template(self) -> Template:
        return Template(self.name.strip(), self.html or None, self.text or None)

    @model_validator(mode="after")
    def _valid(self) -> SignatureSpec:
        try:
            self.template()
        except TemplateError as exc:
            raise ValueError(str(exc)) from exc
        return self


class ShareSpec(BaseModel):
    """Access for the new employee to a folder of another mailbox (e.g. office@)."""

    model_config = ConfigDict(extra="forbid")

    mailbox: str
    folder: str = "/"
    level: Literal["read", "edit", "manage"] = "read"

    @field_validator("mailbox")
    @classmethod
    def _mailbox(cls, value: str) -> str:
        return validate_email(value, "mailbox").lower()

    @field_validator("folder")
    @classmethod
    def _folder(cls, value: str) -> str:
        return normalize_folder(value)


class OnboardingTemplate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=80)
    description: str = Field(default="", max_length=500)
    domain: str
    address_pattern: str = "{given}.{surname}"
    alias_patterns: list[str] = Field(default_factory=list, max_length=10)
    cos: str = Field(default="", max_length=256)
    lists: list[str] = Field(default_factory=list, max_length=MAX_ITEMS)
    attrs: dict[str, str] = Field(default_factory=dict, max_length=MAX_ITEMS)
    must_change_password: bool = True
    signature: SignatureSpec | None = None
    shares: list[ShareSpec] = Field(default_factory=list, max_length=MAX_ITEMS)

    @field_validator("name")
    @classmethod
    def _name(cls, value: str) -> str:
        value = value.strip()
        if not value or "\n" in value:
            raise ValueError(tr("The template needs a name on one line."))
        return value

    @field_validator("domain")
    @classmethod
    def _domain(cls, value: str) -> str:
        value = value.strip().lstrip("@").lower()
        validate_email(f"x@{value}", "domain")
        return value

    @field_validator("address_pattern")
    @classmethod
    def _pattern(cls, value: str) -> str:
        return check_pattern(value)

    @field_validator("alias_patterns")
    @classmethod
    def _aliases(cls, values: list[str]) -> list[str]:
        return list(dict.fromkeys(check_pattern(v) for v in values if v.strip()))

    @field_validator("lists")
    @classmethod
    def _lists(cls, values: list[str]) -> list[str]:
        return list(dict.fromkeys(validate_email(v, "list").lower() for v in values if v.strip()))

    @field_validator("attrs")
    @classmethod
    def _attrs(cls, values: dict[str, str]) -> dict[str, str]:
        out: dict[str, str] = {}
        for name, value in values.items():
            name = name.strip()
            if not _ATTR_NAME.match(name):
                raise ValueError(tr("Invalid attribute name {name!r}", name=name))
            if name.lower() in OWN_FIELDS:
                raise ValueError(
                    tr(
                        "{name}: use the template's {name2} field",
                        name=name,
                        name2=OWN_FIELDS[name.lower()],
                    )
                )
            reason = deny_reason(name, copying=True)
            if reason is not None:
                raise ValueError(t("onp.err.template_attr", attr=name, reason=reason))
            if "\n" in value:
                raise ValueError(tr("{name}: one line only", name=name))
            if value.strip():
                out[name] = value.strip()
        return out

    def address(self, given: str, surname: str) -> str:
        return f"{fill_pattern(self.address_pattern, given, surname)}@{self.domain}"

    def aliases(self, given: str, surname: str) -> list[str]:
        main = self.address(given, surname)
        found = (f"{fill_pattern(p, given, surname)}@{self.domain}" for p in self.alias_patterns)
        return [a for a in dict.fromkeys(found) if a != main]


def _problem(exc: ValidationError) -> str:
    err = exc.errors()[0]
    where = ".".join(str(x) for x in err.get("loc", ()))
    message = str(err.get("msg", "invalid")).removeprefix("Value error, ")
    return f"{where}: {message}" if where else message


def parse(data: Any) -> OnboardingTemplate:
    try:
        return OnboardingTemplate.model_validate(data)
    except ValidationError as exc:
        raise TemplateFileError(_problem(exc)) from exc


def parse_file(data: Any) -> list[OnboardingTemplate]:
    """Templates from a file's JSON: ``{"version": 1, "templates": [...]}``."""
    if not isinstance(data, dict) or not isinstance(data.get("templates"), list):
        raise TemplateFileError(tr("Not a Diamante onboarding template file."))
    if data.get("version") != FILE_VERSION:
        raise TemplateFileError(
            tr("Unsupported template file version: {data!r}", data=data.get("version"))
        )
    raw = data["templates"]
    if len(raw) > MAX_TEMPLATES:
        raise TemplateFileError(
            tr("More than {max_templates} templates.", max_templates=MAX_TEMPLATES)
        )
    out: dict[str, OnboardingTemplate] = {}
    for i, item in enumerate(raw, start=1):
        try:
            tpl = parse(item)
        except TemplateFileError as exc:
            raise TemplateFileError(tr("template {i}: {exc}", i=i, exc=exc)) from exc
        out[tpl.name.lower()] = tpl
    return list(out.values())


def to_json(templates: list[OnboardingTemplate]) -> dict[str, Any]:
    return {
        "version": FILE_VERSION,
        "templates": [t.model_dump(exclude_none=True) for t in templates],
    }


def read_file(path: Path) -> list[OnboardingTemplate]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise TemplateFileError(tr("Cannot read {name}: {exc}", name=path.name, exc=exc)) from exc
    return parse_file(data)


def example() -> OnboardingTemplate:
    """A starting point (example.org), also printed by ``diamante onboard example``."""
    return OnboardingTemplate(
        name=tr("Office staff"),
        description=tr("New office employee"),
        domain="example.org",
        address_pattern="{given}.{surname}",
        alias_patterns=["{g}.{surname}"],
        cos="default",
        lists=["staff@example.org"],
        attrs={"company": "Example", "l": "Rome"},
        signature=SignatureSpec(
            name="Institutional",
            html="<p><b>{{displayName}}</b><br>{{title}}<br>{{company}}</p>",
            text="{{displayName}}\n{{title}}\n{{company}}",
        ),
        shares=[ShareSpec(mailbox="office@example.org", folder="/Inbox", level="edit")],
    )


class TemplateStore:
    """The templates of one profile."""

    def __init__(self, profile_id: str, path: Path | None = None) -> None:
        if not re.fullmatch(r"[A-Za-z0-9-]{1,64}", profile_id):
            raise ValueError(tr("Invalid profile id"))
        self.path = path or paths.config_dir() / "onboarding" / f"{profile_id}.json"

    def all(self) -> list[OnboardingTemplate]:
        if not self.path.exists():
            return []
        return sorted(read_file(self.path), key=lambda t: t.name.lower())

    def get(self, name: str) -> OnboardingTemplate:
        for tpl in self.all():
            if tpl.name.lower() == name.strip().lower():
                return tpl
        raise KeyError(name)

    def _write(self, templates: list[OnboardingTemplate]) -> None:
        if len(templates) > MAX_TEMPLATES:
            raise TemplateFileError(
                tr("More than {max_templates} templates.", max_templates=MAX_TEMPLATES)
            )
        atomic_write_json(self.path, to_json(templates))

    def save(self, template: OnboardingTemplate, *, replace: str | None = None) -> None:
        """Add or replace (same name, or the one named ``replace`` when renaming)."""
        drop = {template.name.lower(), (replace or template.name).lower()}
        kept = [t for t in self.all() if t.name.lower() not in drop]
        self._write([*kept, template])

    def remove(self, name: str) -> bool:
        templates = self.all()
        kept = [t for t in templates if t.name.lower() != name.strip().lower()]
        if len(kept) == len(templates):
            return False
        self._write(kept)
        return True

    def export(self, path: Path, names: list[str] | None = None) -> int:
        chosen = self.all()
        if names:
            wanted = {n.strip().lower() for n in names}
            chosen = [t for t in chosen if t.name.lower() in wanted]
        atomic_write_json(path, to_json(chosen))
        return len(chosen)

    def import_file(self, path: Path) -> list[str]:
        """Add the templates of ``path``; a template with the same name is replaced."""
        new = read_file(path)
        names = {t.name.lower() for t in new}
        self._write([*(t for t in self.all() if t.name.lower() not in names), *new])
        return [t.name for t in new]
