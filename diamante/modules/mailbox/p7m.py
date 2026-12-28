"""Extract the signed content of a ``.p7m`` file (CMS / PKCS#7 SignedData), pure Python.

Only the structure is read (BER/DER, definite and indefinite lengths, constructed
OCTET STRINGs as produced by many signing tools). **The signature is not verified**:
the original ``.p7m`` is always kept next to the extracted file.

    ContentInfo ::= SEQUENCE { contentType OID, content [0] EXPLICIT SignedData }
    SignedData  ::= SEQUENCE { version, digestAlgorithms SET,
                               encapContentInfo EncapsulatedContentInfo, ... }
    EncapsulatedContentInfo ::= SEQUENCE { eContentType OID,
                                           eContent [0] EXPLICIT OCTET STRING OPTIONAL }
"""

from __future__ import annotations

import base64
import binascii
import re
from dataclasses import dataclass

from diamante.core.i18n import tr

SIGNED_DATA_OID = bytes.fromhex("2a864886f70d010702")  # 1.2.840.113549.1.7.2
MAX_DEPTH = 32  # nesting of BER elements
MAX_LAYERS = 4  # .p7m.p7m... (countersigned files)

_SEQUENCE, _OID, _OCTET, _OCTET_C, _CTX0 = 0x30, 0x06, 0x04, 0x24, 0xA0


class P7mError(ValueError):
    """Not a CMS SignedData structure, or one without embedded content (detached)."""


@dataclass
class _Node:
    tag: int
    start: int  # first content byte
    end: int  # one past the last content byte
    children: list[_Node] | None  # None for primitive elements


def _length(data: bytes, pos: int) -> tuple[int | None, int]:
    if pos >= len(data):
        raise P7mError(tr("Truncated length"))
    first = data[pos]
    pos += 1
    if first < 0x80:
        return first, pos
    if first == 0x80:
        return None, pos  # indefinite (BER)
    count = first & 0x7F
    if count > 8 or pos + count > len(data):
        raise P7mError(tr("Invalid length"))
    return int.from_bytes(data[pos : pos + count], "big"), pos + count


def _parse(data: bytes, pos: int, depth: int = 0) -> tuple[_Node, int]:
    if depth > MAX_DEPTH:
        raise P7mError(tr("Structure too deep"))
    if pos >= len(data):
        raise P7mError(tr("Truncated element"))
    tag = data[pos]
    pos += 1
    if tag & 0x1F == 0x1F:  # high tag number: skip its continuation bytes
        while pos < len(data) and data[pos] & 0x80:
            pos += 1
        pos += 1
    length, pos = _length(data, pos)
    constructed = bool(tag & 0x20)
    if length is None:
        if not constructed:
            raise P7mError(tr("Indefinite length on a primitive element"))
        children = []
        while True:
            if data[pos : pos + 2] == b"\x00\x00":
                return _Node(tag, pos, pos, children), pos + 2
            child, pos = _parse(data, pos, depth + 1)
            children.append(child)
    end = pos + length
    if end > len(data):
        raise P7mError(tr("Element longer than the file"))
    if not constructed:
        return _Node(tag, pos, end, None), end
    children = []
    cur = pos
    while cur < end:
        child, cur = _parse(data, cur, depth + 1)
        children.append(child)
    return _Node(tag, pos, end, children), end


def _octets(data: bytes, node: _Node) -> bytes:
    """Value of an OCTET STRING, joining the chunks of a constructed one."""
    if node.children is None:
        return data[node.start : node.end]
    return b"".join(_octets(data, c) for c in node.children)


def _der(data: bytes) -> bytes:
    """Raw DER/BER bytes, or the same file Base64-encoded (with or without PEM armour)."""
    if data[:1] == b"\x30":
        return data
    text = re.sub(rb"-----[A-Z0-9 ]+-----", b"", data)
    try:
        decoded = base64.b64decode(b"".join(text.split()), validate=True)
    except (binascii.Error, ValueError) as exc:
        raise P7mError(tr("Not a DER or Base64 CMS file")) from exc
    if decoded[:1] != b"\x30":
        raise P7mError(tr("Not a CMS file"))
    return decoded


def extract_once(data: bytes) -> bytes:
    der = _der(data)
    root, _ = _parse(der, 0)
    kids = root.children or []
    if root.tag != _SEQUENCE or len(kids) < 2 or kids[0].tag != _OID:
        raise P7mError(tr("Not a CMS ContentInfo"))
    if der[kids[0].start : kids[0].end] != SIGNED_DATA_OID:
        raise P7mError(tr("Not CMS SignedData"))
    explicit = kids[1]
    if explicit.tag != _CTX0 or not explicit.children:
        raise P7mError(tr("Missing SignedData"))
    signed = explicit.children[0]
    parts = signed.children or []
    if signed.tag != _SEQUENCE or len(parts) < 3:
        raise P7mError(tr("Malformed SignedData"))
    encap = parts[2]
    eparts = encap.children or []
    if encap.tag != _SEQUENCE or not eparts or eparts[0].tag != _OID:
        raise P7mError(tr("Malformed encapsulated content"))
    if len(eparts) < 2:
        raise P7mError(tr("Detached signature: the signed file is not inside the .p7m"))
    holder = eparts[1]
    if holder.tag != _CTX0 or not holder.children:
        raise P7mError(tr("Malformed encapsulated content"))
    octet = holder.children[0]
    if octet.tag not in (_OCTET, _OCTET_C):
        raise P7mError(tr("Encapsulated content is not an OCTET STRING"))
    return _octets(der, octet)


def is_p7m(data: bytes) -> bool:
    try:
        extract_once(data)
    except P7mError:
        return False
    return True


def extract(data: bytes) -> tuple[bytes, int]:
    """Signed content and the number of signature layers removed (>= 1)."""
    content = extract_once(data)
    layers = 1
    while layers < MAX_LAYERS:
        try:
            content = extract_once(content)
        except P7mError:
            break
        layers += 1
    return content, layers


def inner_name(filename: str, layers: int = 1) -> str:
    """``contract.pdf.p7m`` -> ``contract.pdf`` (``.p7m`` removed once per layer)."""
    name = filename
    for _ in range(layers):
        if name.lower().endswith(".p7m"):
            name = name[:-4]
    return name if name and name != filename else f"{filename}.content"
