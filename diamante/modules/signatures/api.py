"""Signature calls (urn:zimbraAccount, through a delegated session) verified on the Carbonio
SOAP API reference (v4.36.3): GetSignatures, CreateSignature, ModifySignature, GetPrefs,
ModifyPrefs. Preference names from the attribute table: zimbraPrefDefaultSignatureId,
zimbraPrefForwardReplySignatureId.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from diamante.core.auth import NS_ACCOUNT, scalar
from diamante.core.soap import SoapClient
from diamante.core.values import as_list

PREF_DEFAULT = "zimbraPrefDefaultSignatureId"
PREF_REPLY = "zimbraPrefForwardReplySignatureId"


@dataclass(frozen=True)
class Signature:
    id: str
    name: str
    contents: dict[str, str] = field(default_factory=dict)  # content type -> content


def _contents(contents: dict[str, str]) -> list[dict[str, str]]:
    return [{"type": ctype, "_content": body} for ctype, body in contents.items()]


def get_signatures(client: SoapClient) -> list[Signature]:
    resp = client.call("GetSignaturesRequest", NS_ACCOUNT)
    out = []
    for sig in as_list(resp.get("signature")):
        if not isinstance(sig, dict):
            continue
        contents = {}
        for c in as_list(sig.get("content")):
            if isinstance(c, dict):
                contents[str(c.get("type") or "text/plain")] = str(scalar(c) or "")
        out.append(Signature(str(sig.get("id", "")), str(sig.get("name", "")), contents))
    return out


def get_prefs(client: SoapClient, names: tuple[str, ...]) -> dict[str, str]:
    resp = client.call("GetPrefsRequest", NS_ACCOUNT, {"pref": [{"name": n} for n in names]})
    return {
        str(p.get("name")): str(scalar(p) or "")
        for p in as_list(resp.get("pref"))
        if isinstance(p, dict) and p.get("name")
    }


def create_signature(client: SoapClient, name: str, contents: dict[str, str]) -> str:
    resp = client.call(
        "CreateSignatureRequest",
        NS_ACCOUNT,
        {"signature": {"name": name, "content": _contents(contents)}},
        idempotent=False,
    )
    node: Any = next((x for x in as_list(resp.get("signature")) if isinstance(x, dict)), {})
    return str(node.get("id", ""))


def modify_signature(client: SoapClient, sig_id: str, contents: dict[str, str]) -> None:
    client.call(
        "ModifySignatureRequest",
        NS_ACCOUNT,
        {"signature": {"id": sig_id, "content": _contents(contents)}},
        idempotent=False,
    )


def set_default_signature(client: SoapClient, sig_id: str, *, reply_too: bool) -> None:
    prefs = [{"name": PREF_DEFAULT, "_content": sig_id}]
    if reply_too:
        prefs.append({"name": PREF_REPLY, "_content": sig_id})
    client.call("ModifyPrefsRequest", NS_ACCOUNT, {"pref": prefs}, idempotent=False)
