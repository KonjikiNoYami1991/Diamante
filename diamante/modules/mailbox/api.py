"""Mailbox calls (urn:zimbraMail) verified on the Carbonio SOAP API reference (v4.36.3):
GetFolder, Search (types=message), GetMsg (raw=1). They run on a session acting as the
mailbox owner: the user's own login, or a delegated session (see ``access``).

* ``/m@d`` is documented as "seconds since the epoch" but Zimbra-derived servers send
  milliseconds: both are accepted.
* Raw content comes inline in ``/m/content``; when the server returns ``content@url``
  instead (large or non-ASCII messages) it is downloaded with :meth:`SoapClient.fetch`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from diamante.core.errors import ServiceFault
from diamante.core.i18n import tr
from diamante.core.soap import MAX_FETCH_BYTES, SoapClient
from diamante.core.values import as_bool, as_int, as_list

NS_MAIL = "urn:zimbraMail"
MAX_LIMIT = 1000  # documented cap of SearchRequest@limit
SORTS = ("dateDesc", "dateAsc", "subjAsc", "subjDesc", "nameAsc", "nameDesc", "idAsc", "idDesc")
MAIL_VIEWS = ("", "message", "conversation")


@dataclass
class Folder:
    id: str
    name: str
    path: str
    parent: str = ""
    view: str = ""
    count: int = 0
    unread: int = 0
    size: int = 0
    depth: int = 0

    @property
    def is_mail(self) -> bool:
        return self.view in MAIL_VIEWS


@dataclass(frozen=True)
class Address:
    address: str
    name: str = ""
    kind: str = ""  # f, t, c, b, r, s, n, rf

    def __str__(self) -> str:
        return f"{self.name} <{self.address}>" if self.name else self.address


@dataclass
class MessageSummary:
    id: str
    folder: str = ""
    date: datetime | None = None
    subject: str = ""
    fragment: str = ""
    size: int = 0
    flags: str = ""
    addresses: list[Address] = field(default_factory=list)

    @property
    def sender(self) -> str:
        a = next((x for x in self.addresses if x.kind == "f"), None)
        a = a or (self.addresses[0] if self.addresses else None)
        return str(a) if a else ""

    @property
    def has_attachment(self) -> bool:
        return "a" in self.flags

    @property
    def unread(self) -> bool:
        return "u" in self.flags


def parse_date(value: Any) -> datetime | None:
    n = as_int(value, -1)
    if n <= 0:
        return None
    if n > 10**11:  # milliseconds
        n //= 1000
    try:
        return datetime.fromtimestamp(n, UTC)
    except (OverflowError, OSError, ValueError):
        return None


def _text(node: Any) -> str:
    if isinstance(node, list):
        node = node[0] if node else ""
    if isinstance(node, dict):
        node = node.get("_content", "")
    return str(node or "")


# --------------------------------------------------------------------------- folders
def _walk(node: dict[str, Any], depth: int, out: list[Folder]) -> None:
    fid = str(node.get("id", ""))
    path = str(node.get("absFolderPath") or "")
    if fid and fid != "1":  # 1 = the mailbox root ("USER_ROOT"), not a real folder
        out.append(
            Folder(
                id=fid,
                name=str(node.get("name", "")),
                path=path or "/" + str(node.get("name", "")),
                parent=str(node.get("l", "")),
                view=str(node.get("view", "")),
                count=as_int(node.get("n")),
                unread=as_int(node.get("u")),
                size=as_int(node.get("s")),
                depth=depth,
            )
        )
        depth += 1
    for child in as_list(node.get("folder")):  # mountpoints (link) and search folders skipped
        if isinstance(child, dict):
            _walk(child, depth, out)


def get_folders(client: SoapClient) -> list[Folder]:
    """Every regular folder of the mailbox, depth-first, with message counts."""
    resp = client.call("GetFolderRequest", NS_MAIL, {})
    out: list[Folder] = []
    for root in as_list(resp.get("folder")):
        if isinstance(root, dict):
            _walk(root, 0, out)
    return out


# --------------------------------------------------------------------------- search
def folder_query(path: str) -> str:
    """``in:"<path>"`` for a folder path (quotes and backslashes escaped)."""
    clean = path.strip().lstrip("/").replace("\\", "\\\\").replace('"', '\\"')
    return f'in:"{clean}"'


def build_query(text: str = "", folder_path: str | None = None) -> str:
    parts = [folder_query(folder_path)] if folder_path else []
    if text.strip():
        parts.append(f"({text.strip()})" if folder_path else text.strip())
    return " ".join(parts) or "is:anywhere"


def _summary(m: dict[str, Any]) -> MessageSummary:
    addresses = [
        Address(str(e.get("a", "")), str(e.get("p") or ""), str(e.get("t") or ""))
        for e in as_list(m.get("e"))
        if isinstance(e, dict) and e.get("a")
    ]
    return MessageSummary(
        id=str(m.get("id", "")),
        folder=str(m.get("l", "")),
        date=parse_date(m.get("d")),
        subject=_text(m.get("su")),
        fragment=_text(m.get("fr")),
        size=as_int(m.get("s")),
        flags=str(m.get("f") or ""),
        addresses=addresses,
    )


def search(
    client: SoapClient,
    query: str,
    *,
    limit: int = 100,
    offset: int = 0,
    sort: str = "dateDesc",
) -> tuple[list[MessageSummary], bool]:
    """One page of messages matching ``query``; returns (messages, more)."""
    if sort not in SORTS:
        raise ValueError(
            tr("Unknown sort {sort!r}. Valid: {value}", sort=sort, value=", ".join(SORTS))
        )
    limit = max(1, min(int(limit), MAX_LIMIT))
    resp = client.call(
        "SearchRequest",
        NS_MAIL,
        {
            "types": "message",
            "sortBy": sort,
            "limit": limit,
            "offset": max(0, int(offset)),
            "recip": 2,  # senders and recipients of sent messages
            "query": {"_content": query},
        },
    )
    messages = [_summary(m) for m in as_list(resp.get("m")) if isinstance(m, dict)]
    return messages, as_bool(resp.get("more"))


def search_all(
    client: SoapClient, query: str, *, max_results: int, sort: str = "dateDesc"
) -> list[MessageSummary]:
    """Every match up to ``max_results`` (paged)."""
    out: list[MessageSummary] = []
    while len(out) < max_results:
        page, more = search(
            client, query, limit=min(MAX_LIMIT, max_results - len(out)), offset=len(out), sort=sort
        )
        out += page
        if not more or not page:
            break
    return out[:max_results]


# --------------------------------------------------------------------------- raw message
def get_raw(client: SoapClient, msg_id: str, *, max_bytes: int = MAX_FETCH_BYTES) -> bytes:
    """The original RFC 822 message (never marks it as read)."""
    resp = client.call("GetMsgRequest", NS_MAIL, {"m": {"id": msg_id, "raw": 1}})
    m = next((x for x in as_list(resp.get("m")) if isinstance(x, dict)), None)
    content = next((x for x in as_list((m or {}).get("content"))), None)
    if isinstance(content, dict) and content.get("url"):
        return client.fetch(str(content["url"]), max_bytes=max_bytes)
    body = _text(content) if content is not None else ""
    if not body:
        raise ServiceFault("", tr("No raw content for message {msg_id}", msg_id=msg_id), 200)
    data = body.encode("utf-8", errors="surrogateescape")
    if len(data) > max_bytes:
        raise ServiceFault(
            "",
            tr(
                "Message {msg_id} larger than {max_bytes} bytes", msg_id=msg_id, max_bytes=max_bytes
            ),
            200,
        )
    return data
