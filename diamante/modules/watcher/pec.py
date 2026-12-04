"""Recognise Italian certified mail (PEC) messages.

Header names and values come from the PEC technical rules (DM 2 November 2005, annex):
``X-Trasporto`` (``posta-certificata`` envelope or ``errore``), ``X-Ricevuta`` (receipt
type) and ``X-Riferimento-Message-ID`` (the original message). The certification data
are in the ``daticert.xml`` attachment; the original message in ``postacert.eml``.
To be verified against real PEC messages of each provider (open point 16).
"""

from __future__ import annotations

import email
import email.policy
import xml.etree.ElementTree as ET
from dataclasses import dataclass

from diamante.modules.mailbox import mime

RECEIPTS = (
    "accettazione",
    "non-accettazione",
    "presa-in-carico",
    "avvenuta-consegna",
    "errore-consegna",
    "preavviso-errore-consegna",
    "rilevazione-virus",
)
TRANSPORTS = ("posta-certificata", "errore")
KEEP_FILES = ("daticert.xml", "postacert.eml")
MAX_XML = 256 * 1024


@dataclass(frozen=True)
class PecInfo:
    kind: str  # "envelope", "receipt:<type>", "transport-error"
    transport: str
    receipt: str
    reference: str


def classify(raw: bytes) -> PecInfo | None:
    headers = email.message_from_bytes(raw, policy=email.policy.default)
    transport = str(headers.get("X-Trasporto", "")).strip().lower()
    receipt = str(headers.get("X-Ricevuta", "")).strip().lower()
    reference = str(headers.get("X-Riferimento-Message-ID", "")).strip()
    if receipt in RECEIPTS:
        kind = f"receipt:{receipt}"
    elif transport == "posta-certificata":
        kind = "envelope"
    elif transport == "errore":
        kind = "transport-error"
    else:
        return None
    return PecInfo(kind, transport, receipt, reference)


def _text(node: ET.Element | None) -> str:
    return " ".join((node.text or "").split()) if node is not None else ""


def read_daticert(parsed: mime.ParsedMessage) -> dict[str, str]:
    """Main fields of ``daticert.xml`` (empty if missing or not plain XML)."""
    att = next((a for a in parsed.attachments if a.filename.lower() == "daticert.xml"), None)
    if att is None or len(att.data) > MAX_XML or b"<!DOCTYPE" in att.data.upper():
        return {}
    try:
        root = ET.fromstring(att.data)  # noqa: S314 - no DTD (checked above), size capped
    except ET.ParseError:
        return {}
    head, data = root.find("intestazione"), root.find("dati")
    recipients = [] if head is None else [_text(d) for d in head.findall("destinatari")]
    giorno = _text(data.find("data/giorno")) if data is not None else ""
    ora = _text(data.find("data/ora")) if data is not None else ""
    return {
        "tipo": root.get("tipo", ""),
        "errore": root.get("errore", ""),
        "mittente": _text(head.find("mittente")) if head is not None else "",
        "destinatari": ", ".join(r for r in recipients if r),
        "oggetto": _text(head.find("oggetto")) if head is not None else "",
        "identificativo": _text(data.find("identificativo")) if data is not None else "",
        "msgid": _text(data.find("msgid")) if data is not None else "",
        "data": f"{giorno} {ora}".strip(),
        "consegna": _text(data.find("consegna")) if data is not None else "",
    }
