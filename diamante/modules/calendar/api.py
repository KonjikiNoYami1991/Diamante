"""Calendar calls verified on the Carbonio SOAP API reference (v4.36.3).

* ``GetFreeBusyRequest`` (urn:zimbraMail): ``s``/``e`` in milliseconds GMT, ``name`` =
  comma separated e-mails; the response has one ``usr`` per account (``id`` is the e-mail)
  with ``f`` free, ``b`` busy, ``t`` tentative, ``u`` unavailable and ``n`` no-data slots.
  It runs on a user-endpoint session: free/busy is not mailbox content.
* ``SearchRequest`` with ``types=appointment`` and ``calExpandInstStart``/``End``: one
  ``appt`` per calendar item (``uid``, ``name``, ``loc``, ``dur``, ``allDay``) with an
  ``inst`` per occurrence in the range (``s`` start ms, ``ridZ``, ``dur`` and overrides).
  Items with no occurrence in the range are left out by the server. It needs a session
  acting as the owner (own login or delegated access).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from diamante.core.soap import SoapClient
from diamante.core.values import as_bool, as_int, as_list
from diamante.modules.mailbox.api import MAX_LIMIT, NS_MAIL, folder_query, get_folders

SLOT_KINDS = {"f": "free", "b": "busy", "t": "tentative", "u": "unavailable", "n": "nodata"}
MAX_EVENTS = 5000


def to_ms(dt: datetime) -> int:
    return int(dt.astimezone(UTC).timestamp() * 1000)


def from_ms(value: Any) -> datetime:
    return datetime.fromtimestamp(as_int(value) / 1000, tz=UTC)


# --------------------------------------------------------------------------- free/busy
@dataclass(frozen=True)
class Slot:
    start: datetime
    end: datetime
    kind: str  # free | busy | tentative | unavailable | nodata


def free_busy(
    client: SoapClient, accounts: list[str], start: datetime, end: datetime
) -> dict[str, list[Slot]]:
    """Slots per account (keys: the e-mails as asked, matched case-insensitively)."""
    if not accounts:
        return {}
    resp = client.call(
        "GetFreeBusyRequest",
        NS_MAIL,
        {"s": to_ms(start), "e": to_ms(end), "name": ",".join(accounts)},
    )
    by_lower = {a.lower(): a for a in accounts}
    result: dict[str, list[Slot]] = {a: [] for a in accounts}
    for usr in as_list(resp.get("usr")):
        if not isinstance(usr, dict):
            continue
        account = by_lower.get(str(usr.get("id", "")).lower(), str(usr.get("id", "")))
        slots = result.setdefault(account, [])
        for tag, kind in SLOT_KINDS.items():
            for node in as_list(usr.get(tag)):
                if isinstance(node, dict):
                    slots.append(Slot(from_ms(node.get("s")), from_ms(node.get("e")), kind))
        slots.sort(key=lambda s: s.start)
    return result


# --------------------------------------------------------------------------- events
@dataclass(frozen=True)
class Event:
    uid: str
    rid: str  # recurrence id of the occurrence ("" for single events)
    start: datetime
    duration: timedelta
    subject: str
    location: str
    all_day: bool
    status: str  # actual free/busy of the occurrence (fba), e.g. B, T, F

    @property
    def key(self) -> str:
        return f"{self.uid}|{self.rid}" if self.rid else self.uid


def calendar_query(client: SoapClient, folder_path: str | None = None) -> str:
    """Search query for one calendar folder, or for every calendar of the mailbox."""
    if folder_path:
        return folder_query(folder_path)
    paths = [f.path for f in get_folders(client) if f.view == "appointment"]
    if not paths:
        return folder_query("/Calendar")
    return "(" + " OR ".join(folder_query(p) for p in paths) + ")"


def _events(appt: dict[str, Any]) -> list[Event]:
    out = []
    base_dur = as_int(appt.get("dur"))
    for inst in as_list(appt.get("inst")):
        if not isinstance(inst, dict) or inst.get("s") is None:
            continue
        out.append(
            Event(
                uid=str(appt.get("uid", "")),
                rid=str(inst.get("ridZ") or ""),
                start=from_ms(inst.get("s")),
                duration=timedelta(milliseconds=as_int(inst.get("dur"), base_dur)),
                subject=str(inst.get("name") or appt.get("name") or ""),
                location=str(inst.get("loc") or appt.get("loc") or ""),
                all_day=as_bool(inst.get("allDay", appt.get("allDay"))),
                status=str(inst.get("fba") or appt.get("fba") or ""),
            )
        )
    return out


def events(
    client: SoapClient,
    start: datetime,
    end: datetime,
    *,
    folder_path: str | None = None,
    max_events: int = MAX_EVENTS,
) -> list[Event]:
    """Occurrences of calendar items between ``start`` and ``end`` (paged search)."""
    query = calendar_query(client, folder_path)
    out: list[Event] = []
    offset = 0
    while len(out) < max_events:
        resp = client.call(
            "SearchRequest",
            NS_MAIL,
            {
                "types": "appointment",
                "calExpandInstStart": to_ms(start),
                "calExpandInstEnd": to_ms(end),
                "limit": MAX_LIMIT,
                "offset": offset,
                "query": {"_content": query},
            },
        )
        page = [a for a in as_list(resp.get("appt")) if isinstance(a, dict)]
        for appt in page:
            out += _events(appt)
        if not as_bool(resp.get("more")) or not page:
            break
        offset += len(page)
    out.sort(key=lambda e: (e.start, e.subject))
    return out[:max_events]
