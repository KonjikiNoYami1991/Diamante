"""WaitSet calls (urn:zimbraMail) verified on the Carbonio SOAP API reference (v4.36.3):
CreateWaitSet, WaitSet, DestroyWaitSet. They run on a session acting as the mailbox owner.

* ``defTypes="m"`` (messages); ``add/a@name`` = the account, ``folderInterests`` = the
  watched folder ID.
* ``WaitSetRequest@timeout`` is documented as a Long without a unit: seconds are sent
  (maintainer decision, open point 15) and the HTTP timeout is longer, so an expired
  long-poll is just "nothing new".
"""

from __future__ import annotations

from dataclasses import dataclass, field

from diamante.core.i18n import tr
from diamante.core.soap import SoapClient
from diamante.core.values import as_bool, as_list
from diamante.modules.mailbox.api import NS_MAIL

WAIT_SECONDS = 60
HTTP_GRACE_SECONDS = 30


@dataclass
class WaitSet:
    id: str
    seq: str = "0"


@dataclass
class WaitResult:
    seq: str
    signaled: list[str] = field(default_factory=list)  # account IDs with changes
    canceled: bool = False
    errors: list[str] = field(default_factory=list)


def _errors(resp: dict) -> list[str]:
    items = as_list(resp.get("error"))
    return [f"{e.get('id')}: {e.get('type')}" for e in items if isinstance(e, dict)]


def create_waitset(client: SoapClient, account: str, folder_id: str | None) -> WaitSet:
    spec: dict[str, str] = {"name": account}
    if folder_id:
        spec["folderInterests"] = folder_id
    resp = client.call(
        "CreateWaitSetRequest",
        NS_MAIL,
        {"defTypes": "m", "add": {"a": [spec]}},
        idempotent=False,
    )
    errors = [
        f"{e.get('id')}: {e.get('type')}" for e in as_list(resp.get("error")) if isinstance(e, dict)
    ]
    if errors:
        raise ValueError(tr("WaitSet refused: {errors}", errors="; ".join(errors)))
    return WaitSet(str(resp.get("waitSet", "")), str(resp.get("seq", "0")))


def wait(client: SoapClient, ws: WaitSet, timeout_s: int = WAIT_SECONDS) -> WaitResult:
    """Block until the account changes or the server-side timeout expires."""
    resp = client.call(
        "WaitSetRequest",
        NS_MAIL,
        {"waitSet": ws.id, "seq": ws.seq, "block": 1, "timeout": timeout_s},
        idempotent=False,
        timeout=timeout_s + HTTP_GRACE_SECONDS,
    )
    return WaitResult(
        seq=str(resp.get("seq") or ws.seq),
        signaled=[str(a.get("id", "")) for a in as_list(resp.get("a")) if isinstance(a, dict)],
        canceled=as_bool(resp.get("canceled")),
        errors=[
            f"{e.get('id')}: {e.get('type')}"
            for e in as_list(resp.get("error"))
            if isinstance(e, dict)
        ],
    )


def destroy_waitset(client: SoapClient, ws: WaitSet) -> None:
    client.call("DestroyWaitSetRequest", NS_MAIL, {"waitSet": ws.id}, idempotent=False)
