"""Parse an original RFC 822 message with the standard library (no external tools).

Body: the first text/plain part, else text/html converted to text. Attachments: every
part with a filename or an attachment disposition, nested ``message/rfc822`` included.
Signed ``.p7m`` attachments (and S/MIME ``smime.p7m`` bodies) are kept and their content
is extracted (see :mod:`p7m`); the signature is **not** verified.
"""

from __future__ import annotations

import email
import email.policy
import hashlib
from dataclasses import dataclass, field
from email.message import EmailMessage
from html.parser import HTMLParser

from diamante.core.i18n import tr
from diamante.modules.mailbox import p7m

HEADERS = ("From", "To", "Cc", "Date", "Subject", "Message-ID")
P7M_TYPES = ("application/pkcs7-mime", "application/x-pkcs7-mime")


@dataclass
class Attachment:
    filename: str
    content_type: str
    data: bytes
    extracted_from: str = ""  # name of the .p7m this file came out of
    note: str = ""  # e.g. why a .p7m could not be opened

    @property
    def size(self) -> int:
        return len(self.data)

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.data).hexdigest()


@dataclass
class ParsedMessage:
    headers: dict[str, str]
    text: str
    attachments: list[Attachment] = field(default_factory=list)


class _HtmlText(HTMLParser):
    BLOCKS = frozenset({"p", "div", "br", "tr", "li", "h1", "h2", "h3", "h4", "table", "hr"})
    SKIP = frozenset({"script", "style", "head", "title"})

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in self.SKIP:
            self._skip += 1
        elif tag in self.BLOCKS:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in self.SKIP:
            self._skip = max(0, self._skip - 1)
        elif tag in self.BLOCKS:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self.parts.append(data)


def html_to_text(html: str) -> str:
    parser = _HtmlText()
    parser.feed(html)
    parser.close()
    lines = [" ".join(line.split()) for line in "".join(parser.parts).splitlines()]
    out: list[str] = []
    for line in lines:
        if line or (out and out[-1]):
            out.append(line)
    return "\n".join(out).strip()


def _decoded_text(part: EmailMessage) -> str:
    try:
        return str(part.get_content())
    except (LookupError, ValueError, AssertionError):
        payload = part.get_payload(decode=True) or b""
        return payload.decode("utf-8", errors="replace") if isinstance(payload, bytes) else ""


def _payload(part: EmailMessage) -> bytes:
    if part.get_content_maintype() == "message":
        inner = part.get_payload()
        if isinstance(inner, list) and inner:
            inner = inner[0]
        if isinstance(inner, EmailMessage):
            return inner.as_bytes(policy=email.policy.SMTP)
    data = part.get_payload(decode=True)
    return data if isinstance(data, bytes) else b""


def _p7m_children(att: Attachment, depth: int) -> list[Attachment]:
    try:
        content, layers = p7m.extract(att.data)
    except p7m.P7mError as exc:
        att.note = tr("signed content not extracted: {exc}", exc=exc)
        return []
    name = p7m.inner_name(att.filename, layers)
    if att.filename.lower() == "smime.p7m" and depth < 3:
        # S/MIME signed message: the content is a MIME entity (the real body + files).
        inner = parse(content, _depth=depth + 1)
        out = [Attachment("smime-content.eml", "message/rfc822", content, att.filename)]
        for a in inner.attachments:
            a.extracted_from = a.extracted_from or att.filename
            out.append(a)
        return out
    return [Attachment(name, "application/octet-stream", content, att.filename)]


def _leaves(part: EmailMessage) -> list[EmailMessage]:
    """Leaf parts in order; an attached message is one leaf (not descended into)."""
    if part.get_content_type() == "message/rfc822" or not part.is_multipart():
        return [part]
    out: list[EmailMessage] = []
    for child in part.iter_parts():
        out += _leaves(child)  # type: ignore[arg-type]
    return out


def parse(raw: bytes, *, _depth: int = 0) -> ParsedMessage:
    msg = email.message_from_bytes(raw, policy=email.policy.default)
    assert isinstance(msg, EmailMessage)
    headers = {h: str(msg.get(h, "")) for h in HEADERS}
    plain: str | None = None
    html: str | None = None
    attachments: list[Attachment] = []
    leaves = _leaves(msg) if msg.is_multipart() else [msg]
    for part in leaves:
        ctype = part.get_content_type()
        filename = part.get_filename()
        disposition = part.get_content_disposition()
        if ctype in P7M_TYPES and not filename:
            filename = "smime.p7m"
        if filename or disposition == "attachment" or part.get_content_maintype() == "message":
            name = filename or ("message.eml" if ctype == "message/rfc822" else "attachment.bin")
            att = Attachment(name, ctype, _payload(part))
            attachments.append(att)
            if name.lower().endswith(".p7m") or ctype in P7M_TYPES:
                attachments += _p7m_children(att, _depth)
            continue
        if ctype == "text/plain" and plain is None:
            plain = _decoded_text(part)
        elif ctype == "text/html" and html is None:
            html = _decoded_text(part)
    text = plain if plain is not None else html_to_text(html or "")
    if not text.strip():  # S/MIME signed message: the body is inside smime.p7m
        inner = next((a for a in attachments if a.filename == "smime-content.eml"), None)
        if inner is not None and _depth < 3:
            text = parse(inner.data, _depth=_depth + 1).text
    return ParsedMessage(headers, text.replace("\r\n", "\n").strip(), attachments)
