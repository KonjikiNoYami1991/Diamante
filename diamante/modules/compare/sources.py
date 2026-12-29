"""Read the objects to compare (read-only admin calls) and run a comparison.

Requests verified on the Carbonio SOAP API reference (urn:zimbraAdmin, v4.36.3):
GetAccount (``applyCos`` 1 = values inherited from the COS too, 0 = only those set on
the account; no ``attrs`` = every attribute), GetAccountMembership, GetAllCos, GetCos
(``a@pd``: value suppressed for permission reasons) and GetDistributionList (members
paged with ``limit``/``offset``/``more``, ``owners/owner``, ``a``); GetShareInfo for the
calendars an account shares. Calendar events are read with a session acting as each
owner (``diamante.modules.calendar.api.events``): with an admin profile that is
delegated access, which the caller confirms first and which is audited.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from diamante.core.auth import NS_ADMIN, scalar
from diamante.core.i18n import t, tr
from diamante.core.profiles import Profile
from diamante.core.soap import SoapClient
from diamante.core.values import as_bool, as_list
from diamante.core.writes import PlannedChange
from diamante.modules.accounts.api import account_membership, all_cos
from diamante.modules.audit_reports.api import shares_of
from diamante.modules.calendar import api as cal_api
from diamante.modules.compare import snapshots
from diamante.modules.compare.diff import (
    SECTION_ATTRS,
    Comparison,
    Entity,
    compare,
    digest_key,
    mask_secrets,
)
from diamante.modules.mailbox import access

KINDS = ("account", "cos", "dl", "resource", "domain", "calendar", "events")
DELEGATED_KINDS = frozenset({"events"})
EVENTS_PURPOSE = "mbp.purpose.calendars"  # i18n key
PAGE_SIZE = 500
COS_ATTR = "zimbraCOSId"
SUPPRESSED = "(permission denied)"

# Identity and bookkeeping attributes: different on every object by definition, so they
# are hidden unless asked for (names ending in "Timestamp" are hidden with them).
IDENTITY_ATTRS = frozenset(
    {
        "objectClass",
        "zimbraId",
        "uid",
        "cn",
        "mail",
        "sn",
        "givenName",
        "displayName",
        "initials",
        "zimbraMailDeliveryAddress",
        "zimbraMailAlias",  # shown as its own section
        "zimbraPrefFromAddress",
        "zimbraPrefFromDisplay",
        "zimbraPrefIdentityName",
        "zimbraPrefReplyToAddress",
        "zimbraPrefReplyToDisplay",
        "zimbraPasswordModifiedTime",
        "zimbraAuthTokenValidityValue",
        "zimbraMailCanonicalAddress",
    }
)
HIDDEN_BY_KIND: dict[str, frozenset[str]] = {
    "account": IDENTITY_ATTRS,
    "cos": frozenset({"objectClass", "zimbraId", "cn", "description"}),
    # A list's members come back as zimbraMailForwardingAddress too: shown as "members".
    "dl": IDENTITY_ATTRS | {"zimbraMailForwardingAddress"},
    "resource": IDENTITY_ATTRS,
    # a domain's own name in its three spellings, and what the server writes by itself
    "domain": frozenset({"objectClass", "zimbraId", "zimbraDomainName", "dc", "o"}),
    "calendar": frozenset(),
    "events": frozenset(),
}
GRANTEE_LABEL = {"pub": "public", "all": "all users", "dom": "domain", "guest": "guest"}


@dataclass(frozen=True)
class Target:
    profile: Profile
    name: str


@dataclass(frozen=True)
class Options:
    effective: bool = True  # accounts: include values inherited from the COS
    show_hidden: bool = False
    # events: the range to read (default: today and the next 30 days) and one folder
    start: datetime | None = None
    end: datetime | None = None
    folder: str | None = None

    def event_range(self) -> tuple[datetime, datetime]:
        start = self.start or datetime.now().astimezone().replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        end = self.end or start + timedelta(days=31)
        if end <= start:
            raise ValueError(tr("The end of the range must come after its start."))
        return start, end


def _attrs(node: dict[str, Any]) -> dict[str, list[str]]:
    """``a`` elements -> {name: [values]}; values withheld by the server are marked."""
    result: dict[str, list[str]] = {}
    for a in as_list(node.get("a")):
        if isinstance(a, dict) and a.get("n"):
            value = SUPPRESSED if as_bool(a.get("pd")) else a.get("_content")
            result.setdefault(str(a["n"]), []).append("" if value is None else str(value))
    return mask_secrets(result)


def _node(resp: dict[str, Any], key: str) -> dict[str, Any]:
    return next((x for x in as_list(resp.get(key)) if isinstance(x, dict)), {})


# --------------------------------------------------------------------------- fetchers
def fetch_account(
    client: SoapClient,
    name: str,
    source: str,
    options: Options,
    cos_names: dict[str, str] | None = None,
) -> Entity:
    resp = client.call(
        "GetAccountRequest",
        NS_ADMIN,
        {"applyCos": 1 if options.effective else 0, "account": {"by": "name", "_content": name}},
    )
    node = _node(resp, "account")
    real_name = str(node.get("name") or name)
    attrs = _attrs(node)
    if cos_names and COS_ATTR in attrs:  # IDs differ between servers: compare names
        attrs[COS_ATTR] = [cos_names.get(v, v) for v in attrs[COS_ATTR]]
    aliases = {a: [] for a in attrs.get("zimbraMailAlias", []) if a.lower() != real_name.lower()}
    memberships = {
        m.name: ([] if m.direct else [f"via {m.via}"]) for m in account_membership(client, name)
    }
    return Entity(
        "account",
        real_name,
        source,
        {SECTION_ATTRS: attrs, "aliases": aliases, "memberships": memberships},
    )


def fetch_cos(client: SoapClient, name: str, source: str, options: Options) -> Entity:
    resp = client.call("GetCosRequest", NS_ADMIN, {"cos": {"by": "name", "_content": name}})
    node = _node(resp, "cos")
    return Entity("cos", str(node.get("name") or name), source, {SECTION_ATTRS: _attrs(node)})


def fetch_dl(client: SoapClient, name: str, source: str, options: Options) -> Entity:
    members: list[str] = []
    node: dict[str, Any] = {}
    offset = 0
    while True:
        resp = client.call(
            "GetDistributionListRequest",
            NS_ADMIN,
            {"dl": {"by": "name", "_content": name}, "limit": PAGE_SIZE, "offset": offset},
        )
        page_node = _node(resp, "dl")
        node = node or page_node
        page = [str(scalar(m)) for m in as_list(page_node.get("dlm")) if scalar(m)]
        members += page
        if not as_bool(resp.get("more")) or not page:
            break
        offset += len(page)
    owners: dict[str, list[str]] = {}
    for group in as_list(node.get("owners")):
        for owner in as_list(group.get("owner") if isinstance(group, dict) else None):
            if isinstance(owner, dict) and owner.get("name"):
                owners[str(owner["name"])] = [str(owner.get("type") or "usr")]
    attrs = _attrs(node)
    if as_bool(node.get("dynamic")):
        attrs.setdefault("dynamic", ["TRUE"])
    return Entity(
        "dl",
        str(node.get("name") or name),
        source,
        {SECTION_ATTRS: attrs, "members": {m: [] for m in members}, "owners": owners},
    )


def fetch_resource(client: SoapClient, name: str, source: str, options: Options) -> Entity:
    """A calendar resource (room, equipment): its attributes, GetCalendarResource."""
    resp = client.call(
        "GetCalendarResourceRequest", NS_ADMIN, {"calresource": {"by": "name", "_content": name}}
    )
    node = _node(resp, "calresource")
    if not node:
        raise ValueError(tr("Resource not found: {name}", name=name))
    return Entity("resource", str(node.get("name") or name), source, {SECTION_ATTRS: _attrs(node)})


def fetch_domain(client: SoapClient, name: str, source: str, options: Options) -> Entity:
    """A domain: with ``effective`` the values in effect (``applyConfig`` 1: what is
    not set comes from the global configuration), otherwise only its own."""
    resp = client.call(
        "GetDomainRequest",
        NS_ADMIN,
        {"applyConfig": 1 if options.effective else 0, "domain": {"by": "name", "_content": name}},
    )
    node = _node(resp, "domain")
    if not node:
        raise ValueError(tr("Domain not found: {name}", name=name))
    return Entity("domain", str(node.get("name") or name), source, {SECTION_ATTRS: _attrs(node)})


def fetch_calendar_shares(client: SoapClient, name: str, source: str, options: Options) -> Entity:
    """Calendars an account shares, and with whom (admin ``GetShareInfo``)."""
    shares: dict[str, list[str]] = {}
    for share in shares_of(client, name):
        if share.view != "appointment":
            continue
        grantee = share.grantee_name or GRANTEE_LABEL.get(share.grantee_type, share.grantee_type)
        shares[f"{share.folder_path} → {grantee}"] = [share.rights or "?"]
    return Entity("calendar", name, source, {"shares": shares})


def _event_values(event: cal_api.Event) -> list[str]:
    start = event.start.astimezone()
    minutes = int(event.duration.total_seconds() // 60)
    when = f"{start:%Y-%m-%d}" if event.all_day else f"{start:%Y-%m-%d %H:%M}"
    values = [
        tr("start: {when}", when=when),
        tr("duration: {minutes} min", minutes=minutes),
        tr("subject: {subject}", subject=event.subject),
    ]
    if event.location:
        values.append(tr("location: {location}", location=event.location))
    if event.status:
        values.append(tr("free/busy: {status}", status=event.status))
    return values


def fetch_events(session: SoapClient, name: str, source: str, options: Options) -> Entity:
    start, end = options.event_range()
    found = cal_api.events(session, start, end, folder_path=options.folder)
    return Entity("events", name, source, {"events": {e.key: _event_values(e) for e in found}})


def label_events(entities: list[Entity]) -> list[Entity]:
    """Replace the technical event keys (uid|recurrence) with "date time subject", taken
    from the first object that has the event; clashing labels get a number."""
    labels: dict[str, str] = {}
    used: set[str] = set()
    for entity in entities:
        for key, values in entity.sections.get("events", {}).items():
            if key in labels:
                continue
            fields = dict(v.split(": ", 1) for v in values if ": " in v)
            base = f"{fields.get('start', '')} {fields.get('subject', '')}".strip() or key
            label, n = base, 2
            while label in used:
                label, n = f"{base} #{n}", n + 1
            used.add(label)
            labels[key] = label
    return [
        Entity(
            e.kind,
            e.name,
            e.source,
            {**e.sections, "events": {labels[k]: v for k, v in e.sections["events"].items()}},
        )
        for e in entities
    ]


def events_access_change(targets: list[Target], options: Options) -> PlannedChange:
    """What the user confirms before calendars are opened through delegated access."""
    start, end = options.event_range()
    accounts = [x.name for x in targets if x.profile.use_admin]
    return PlannedChange(
        action="mailbox.delegate",
        target=", ".join(accounts),
        summary=t("mbp.calendars", n=len(accounts), purpose=t(EVENTS_PURPOSE)),
        lines=tuple(
            f"{x.name} ({x.profile.name}): {start:%Y-%m-%d} - {end:%Y-%m-%d}"
            for x in targets
            if x.profile.use_admin
        ),
        details={"purpose": t(EVENTS_PURPOSE)},
    )


# --------------------------------------------------------------------------- run
def hidden_keys(kind: str, options: Options) -> dict[str, frozenset[str]]:
    return {} if options.show_hidden else {SECTION_ATTRS: HIDDEN_BY_KIND[kind]}


def fetch_entities(
    kind: str,
    targets: list[Target],
    password_for: Callable[[Profile], str],
    options: Options | None = None,
    *,
    client_factory: Callable[[Profile, Callable[[], str]], SoapClient] = SoapClient,
) -> list[Entity]:
    """Log in once per profile and read every target. Read-only.

    For ``events`` the caller must have confirmed :func:`events_access_change`: with an
    admin profile each calendar is opened through audited delegated access.
    """
    if kind not in KINDS:
        raise ValueError(tr("Unknown object kind: {kind}", kind=kind))
    options = options or Options()
    digest_key()  # load the secret-digest key before any value is read
    clients: dict[str, SoapClient] = {}
    cos_names: dict[str, dict[str, str]] = {}
    entities = []
    try:
        for target in targets:
            profile = target.profile
            client = clients.get(profile.id)
            if client is None:
                client = client_factory(profile, lambda p=profile: password_for(p))
                clients[profile.id] = client
                client.login()
            if kind == "account":
                if profile.id not in cos_names:
                    cos_names[profile.id] = {c.id: c.name for c in all_cos(client)}
                entity = fetch_account(
                    client, target.name, profile.name, options, cos_names[profile.id]
                )
            elif kind == "cos":
                entity = fetch_cos(client, target.name, profile.name, options)
            elif kind == "dl":
                entity = fetch_dl(client, target.name, profile.name, options)
            elif kind == "resource":
                entity = fetch_resource(client, target.name, profile.name, options)
            elif kind == "domain":
                entity = fetch_domain(client, target.name, profile.name, options)
            elif kind == "calendar":
                entity = fetch_calendar_shares(client, target.name, profile.name, options)
            else:
                session = access.open_mailbox(
                    client, profile, target.name, purpose=t(EVENTS_PURPOSE)
                )
                try:
                    entity = fetch_events(session, target.name, profile.name, options)
                finally:
                    if session is not client:
                        session.close()
            entities.append(entity)
    finally:
        for client in clients.values():
            client.close()
    return label_events(entities) if kind == "events" else entities


def run_comparison(
    kind: str,
    targets: list[Target],
    password_for: Callable[[Profile], str],
    options: Options | None = None,
    *,
    client_factory: Callable[[Profile, Callable[[], str]], SoapClient] = SoapClient,
) -> Comparison:
    """Read every target (see :func:`fetch_entities`) and compare them."""
    if len(targets) < 2:
        raise ValueError(tr("At least two objects are needed for a comparison."))
    options = options or Options()
    entities = fetch_entities(kind, targets, password_for, options, client_factory=client_factory)
    return compare(entities, hidden=hidden_keys(kind, options))


def compare_with_snapshot(
    kind: str,
    target: Target,
    snapshot: Path,
    password_for: Callable[[Profile], str],
    options: Options | None = None,
    *,
    label: str = "snapshot",
    client_factory: Callable[[Profile, Callable[[], str]], SoapClient] = SoapClient,
) -> Comparison:
    """A saved snapshot of an object next to its live state ("what changed since")."""
    options = options or Options()
    old = snapshots.load(snapshot, label=label)
    if old.kind != kind:
        raise ValueError(
            tr("The snapshot is of a {kind}, not of a {kind2}.", kind=old.kind, kind2=kind)
        )
    (live,) = fetch_entities(kind, [target], password_for, options, client_factory=client_factory)
    return compare([old, live], hidden=hidden_keys(kind, options))
