"""Calendar resources (urn:zimbraAdmin), checked on the SOAP reference 4.36.3, every
request "domain admin sufficient":

* ``GetAllCalendarResources``: every resource, optionally of one ``domain`` (by name).
* ``GetCalendarResource``: one resource, ``calresource`` by name, with its attributes.
* ``CreateCalendarResource``: ``name`` (uid@domain, the domain must exist), optional
  ``password`` (never sent by Diamante: a resource does not log in), ``a`` elements;
  ``displayName`` and ``zimbraCalResType`` (Location | Equipment) are required.
* ``ModifyCalendarResource``: ``id`` and ``a`` elements; an empty value removes the
  attribute. A domain admin may change only some attributes: every attribute edited here
  is flagged ``domainAdminModifiable`` in the attribute reference.
* ``DeleteCalendarResource``: ``id``.

Who may book a resource has no attribute among these: it is not edited here (open point).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from diamante.core.auth import NS_ADMIN
from diamante.core.i18n import tr
from diamante.core.soap import SoapClient
from diamante.core.values import as_list, attrs_dict, first
from diamante.modules.accounts.api import AttrValue, validate_email

TYPES = ("Location", "Equipment")
TYPE_ATTR = "zimbraCalResType"

# (attribute, kind, tab). Kinds: text, bool, int (>= 0), percent (0-100), email.
PROPERTY_ATTRS: tuple[tuple[str, str, str], ...] = (
    ("displayName", "text", "booking"),
    ("zimbraCalResAutoAcceptDecline", "bool", "booking"),
    ("zimbraCalResAutoDeclineIfBusy", "bool", "booking"),
    ("zimbraCalResAutoDeclineRecurring", "bool", "booking"),
    ("zimbraCalResMaxNumConflictsAllowed", "int", "booking"),
    ("zimbraCalResMaxPercentConflictsAllowed", "percent", "booking"),
    ("zimbraLocale", "text", "booking"),
    ("zimbraCalResCapacity", "int", "place"),
    ("zimbraCalResSite", "text", "place"),
    ("zimbraCalResBuilding", "text", "place"),
    ("zimbraCalResFloor", "text", "place"),
    ("zimbraCalResRoom", "text", "place"),
    ("zimbraCalResLocationDisplayName", "text", "place"),
    ("zimbraCalResContactName", "text", "contact"),
    ("zimbraCalResContactEmail", "email", "contact"),
    ("zimbraCalResContactPhone", "text", "contact"),
)
PROPERTY_KIND = {name: kind for name, kind, _tab in PROPERTY_ATTRS}
# Value of a boolean when it is not set (attribute reference defaults).
BOOL_DEFAULTS = {
    "zimbraCalResAutoAcceptDecline": True,
    "zimbraCalResAutoDeclineIfBusy": True,
    "zimbraCalResAutoDeclineRecurring": False,
}


@dataclass
class Resource:
    name: str
    id: str
    attrs: dict[str, list[str]] = field(default_factory=dict)

    def get(self, name: str) -> str | None:
        return first(self.attrs, name)

    @property
    def type(self) -> str:
        return self.get(TYPE_ATTR) or ""

    def flag(self, name: str) -> bool:
        """A boolean attribute, its default when not set."""
        value = self.get(name)
        return value.upper() == "TRUE" if value else BOOL_DEFAULTS.get(name, False)

    @property
    def place(self) -> str:
        """Site, building, floor, room: what is set, in that order."""
        keys = ("zimbraCalResSite", "zimbraCalResBuilding", "zimbraCalResFloor", "zimbraCalResRoom")
        return " · ".join(v for v in (self.get(k) for k in keys) if v)


def _resources(resp: dict[str, Any]) -> list[Resource]:
    return [
        Resource(str(n.get("name", "")), str(n.get("id", "")), attrs_dict(n))
        for n in as_list(resp.get("calresource"))
        if isinstance(n, dict)
    ]


def check_value(name: str, value: str) -> str:
    """The value as it is sent (trimmed), or ValueError if it does not fit the attribute."""
    kind = PROPERTY_KIND.get(name)
    if kind is None:
        raise ValueError(tr("Not an editable resource property: {name}", name=name))
    value = value.strip()
    if not value:
        return value
    if kind == "bool" and value not in ("TRUE", "FALSE"):
        raise ValueError(tr("{name}: TRUE or FALSE", name=name))
    if kind in ("int", "percent"):
        if not value.isdigit():
            raise ValueError(tr("{name}: a whole number, 0 or more", name=name))
        if kind == "percent" and int(value) > 100:
            raise ValueError(tr("{name}: a percentage from 0 to 100", name=name))
    if kind == "email":
        validate_email(value, name)
    return value


def attr_elements(attrs: dict[str, AttrValue], *, creating: bool = False) -> list[dict[str, str]]:
    """{name: value} -> ``a`` elements; "" removes the attribute. Only the properties above
    (and the type, when creating)."""
    out = []
    for name, value in attrs.items():
        if name == TYPE_ATTR and creating:
            if value not in TYPES:
                raise ValueError(f"{TYPE_ATTR}: {' or '.join(TYPES)}")
        else:
            value = check_value(name, value if isinstance(value, str) else ",".join(value))
        out.append({"n": name, "_content": str(value)})
    return out


def all_resources(client: SoapClient, domain: str | None = None) -> list[Resource]:
    body: dict[str, Any] = {}
    if domain:
        body["domain"] = {"by": "name", "_content": domain.strip()}
    resp = client.call("GetAllCalendarResourcesRequest", NS_ADMIN, body)
    return sorted(_resources(resp), key=lambda r: r.name.lower())


def get_resource(client: SoapClient, name: str) -> Resource:
    name = validate_email(name, "resource")
    resp = client.call(
        "GetCalendarResourceRequest",
        NS_ADMIN,
        {"calresource": {"by": "name", "_content": name}},
    )
    found = _resources(resp)
    if not found:
        raise ValueError(tr("Resource not found: {name}", name=name))
    return found[0]


def create_resource(client: SoapClient, name: str, attrs: dict[str, AttrValue]) -> Resource:
    """No password: the server's own default applies (a resource does not log in)."""
    body = {
        "name": validate_email(name, "resource"),
        "a": attr_elements(attrs, creating=True),
    }
    resp = client.call("CreateCalendarResourceRequest", NS_ADMIN, body, idempotent=False)
    found = _resources(resp)
    return found[0] if found else Resource(name, "", {})


def modify_resource(client: SoapClient, resource_id: str, attrs: dict[str, AttrValue]) -> None:
    if not attrs:
        raise ValueError(tr("Nothing to modify."))
    client.call(
        "ModifyCalendarResourceRequest",
        NS_ADMIN,
        {"id": resource_id, "a": attr_elements(attrs)},
        idempotent=False,
    )


def rename_resource(client: SoapClient, resource_id: str, new_name: str) -> None:
    """RenameCalendarResource: ``id`` and ``newName`` attributes."""
    client.call(
        "RenameCalendarResourceRequest",
        NS_ADMIN,
        {"id": resource_id, "newName": validate_email(new_name, "resource")},
        idempotent=False,
    )


def delete_resource(client: SoapClient, resource_id: str) -> None:
    client.call("DeleteCalendarResourceRequest", NS_ADMIN, {"id": resource_id}, idempotent=False)
