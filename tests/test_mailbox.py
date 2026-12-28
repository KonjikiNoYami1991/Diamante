"""Mailbox module: request shapes, REST download, p7m, MIME, export, access rules, CLI."""

from __future__ import annotations

import base64
from email.message import EmailMessage
from pathlib import Path

import pytest
import responses
from typer.testing import CliRunner

from diamante.cli.main import app
from diamante.core import secrets
from diamante.core.audit import AuditLog
from diamante.core.auth import NS_ACCOUNT, NS_ADMIN
from diamante.core.errors import TransportError
from diamante.core.profiles import ProfileStore
from diamante.core.soap import DelegatedClient, SoapClient
from diamante.core.writes import WriteModeDisabled
from diamante.modules import all_modules, load_builtin_modules
from diamante.modules.mailbox import access, api, export, mime, p7m
from tests.conftest import HOST, PASSWORD, TOKEN, USER, auth_ok, envelope

ADMIN_URL = f"https://{HOST}:6071/service/admin/soap"
USER_URL = f"https://{HOST}/service/soap"
OWNER = "mario.rossi@example.org"
DELEGATED = "0_delegated-token"
runner = CliRunner()


def mail(name: str, body: dict) -> dict:
    return envelope(name, body, api.NS_MAIL)


# --------------------------------------------------------------------------- fixtures
def tlv(tag: int, body: bytes) -> bytes:
    n = len(body)
    if n < 0x80:
        size = bytes([n])
    else:
        raw = n.to_bytes((n.bit_length() + 7) // 8, "big")
        size = bytes([0x80 | len(raw)]) + raw
    return bytes([tag]) + size + body


DATA_OID = tlv(0x06, bytes.fromhex("2a864886f70d010701"))


def cms(content: bytes | None) -> bytes:
    """A structurally valid CMS SignedData (fake, unsigned) around ``content`` (DER)."""
    encap = DATA_OID + (tlv(0xA0, tlv(0x04, content)) if content is not None else b"")
    signed = tlv(0x30, tlv(0x02, b"\x01") + tlv(0x31, b"") + tlv(0x30, encap) + tlv(0x31, b""))
    return tlv(0x30, tlv(0x06, p7m.SIGNED_DATA_OID) + tlv(0xA0, signed))


def cms_ber(content: bytes, chunk: int = 4) -> bytes:
    """The same with indefinite lengths and a chunked (constructed) OCTET STRING."""
    eoc = b"\x00\x00"
    chunks = b"".join(tlv(0x04, content[i : i + chunk]) for i in range(0, len(content), chunk))
    octets = b"\x24\x80" + chunks + eoc
    encap = b"\x30\x80" + DATA_OID + b"\xa0\x80" + octets + eoc + eoc
    signed = b"\x30\x80" + tlv(0x02, b"\x01") + tlv(0x31, b"") + encap + tlv(0x31, b"") + eoc
    return b"\x30\x80" + tlv(0x06, p7m.SIGNED_DATA_OID) + b"\xa0\x80" + signed + eoc + eoc


def message(**kw) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = "Mario Rossi <mario.rossi@example.org>"
    msg["To"] = "ufficio@example.org"
    msg["Subject"] = kw.pop("subject", "Contratto firmato")
    msg["Date"] = "Thu, 03 Dec 2026 10:00:00 +0100"
    msg["Message-ID"] = "<abc@example.org>"
    msg.set_content(kw.pop("text", "Ciao,\nin allegato il contratto."))
    return msg


@pytest.fixture
def mocked(router):
    router.on("AuthRequest", auth_ok())
    router.on(
        "DelegateAuthRequest",
        envelope(
            "DelegateAuthResponse",
            {"authToken": [{"_content": DELEGATED}], "lifetime": 1},
            NS_ADMIN,
        ),
    )
    with responses.RequestsMock(assert_all_requests_are_fired=False) as rsps:
        rsps.add_callback(responses.POST, ADMIN_URL, callback=router)
        rsps.add_callback(responses.POST, USER_URL, callback=router)
        yield router, rsps


@pytest.fixture
def writable(admin_profile):
    return admin_profile.model_copy(update={"write_mode_enabled": True})


def client(profile) -> SoapClient:
    return SoapClient(profile, lambda: PASSWORD, retry_backoff_s=0)


def user_client(user_profile, router) -> SoapClient:
    router.script["AuthRequest"] = [(200, auth_ok(ns=NS_ACCOUNT))]
    return client(user_profile)


# --------------------------------------------------------------------------- api
def test_get_folders_walks_the_tree(user_profile, mocked):
    router, _ = mocked
    router.on(
        "GetFolderRequest",
        mail(
            "GetFolderResponse",
            {
                "folder": [
                    {
                        "id": "1",
                        "name": "USER_ROOT",
                        "folder": [
                            {
                                "id": "2",
                                "name": "Inbox",
                                "absFolderPath": "/Inbox",
                                "view": "message",
                                "n": 12,
                                "u": 3,
                                "l": "1",
                                "folder": [
                                    {
                                        "id": "300",
                                        "name": "Fatture",
                                        "absFolderPath": "/Inbox/Fatture",
                                        "l": "2",
                                        "n": 4,
                                    }
                                ],
                            },
                            {
                                "id": "10",
                                "name": "Calendar",
                                "absFolderPath": "/Calendar",
                                "view": "appointment",
                            },
                        ],
                        "link": [{"id": "400", "name": "Shared"}],
                    }
                ]
            },
        ),
    )
    folders = api.get_folders(user_client(user_profile, router))
    assert [(f.id, f.path, f.depth) for f in folders] == [
        ("2", "/Inbox", 0),
        ("300", "/Inbox/Fatture", 1),
        ("10", "/Calendar", 0),
    ]
    assert folders[0].count == 12 and folders[0].unread == 3
    assert [f.is_mail for f in folders] == [True, True, False]
    assert router.bodies("GetFolderRequest") == [{"_jsns": api.NS_MAIL}]


def test_search_shape_and_summaries(user_profile, mocked):
    router, _ = mocked
    router.on(
        "SearchRequest",
        mail(
            "SearchResponse",
            {
                "more": True,
                "m": [
                    {
                        "id": "257",
                        "l": "2",
                        "d": 1764752400000,
                        "s": 2048,
                        "f": "ua",
                        "su": "Contratto",
                        "fr": "Ciao",
                        "e": [{"a": "mario.rossi@example.org", "p": "Mario Rossi", "t": "f"}],
                    },
                    {"id": "258", "d": 1764752400, "su": [{"_content": "Secondi"}]},
                ],
            },
        ),
    )
    messages, more = api.search(user_client(user_profile, router), 'in:"Inbox"', limit=5000)
    assert more
    (body,) = router.bodies("SearchRequest")
    assert body["types"] == "message" and body["limit"] == api.MAX_LIMIT
    assert body["query"] == {"_content": 'in:"Inbox"'} and body["offset"] == 0
    first, second = messages
    assert first.sender == "Mario Rossi <mario.rossi@example.org>"
    assert first.has_attachment and first.unread
    assert first.date == second.date  # milliseconds and seconds both accepted
    assert second.subject == "Secondi"
    with pytest.raises(ValueError):
        api.search(user_client(user_profile, router), "x", sort="bogus")


def test_build_query_escapes():
    assert api.build_query("", "/Inbox") == 'in:"Inbox"'
    assert api.build_query("has:attachment", '/A "b"') == 'in:"A \\"b\\"" (has:attachment)'
    assert api.build_query("", None) == "is:anywhere"


def test_get_raw_inline(user_profile, mocked):
    router, _ = mocked
    router.on(
        "GetMsgRequest",
        mail("GetMsgResponse", {"m": [{"id": "257", "content": "Subject: x\r\n\r\nbody"}]}),
    )
    raw = api.get_raw(user_client(user_profile, router), "257")
    assert raw == b"Subject: x\r\n\r\nbody"
    assert router.bodies("GetMsgRequest")[0]["m"] == {"id": "257", "raw": 1}  # never read=1


def test_get_raw_follows_content_url_with_cookie(user_profile, mocked):
    router, rsps = mocked
    url = "/service/content/get?id=257"
    router.on(
        "GetMsgRequest", mail("GetMsgResponse", {"m": [{"id": "257", "content": [{"url": url}]}]})
    )
    rsps.add(
        responses.GET, f"https://{HOST}/service/content/get", body=b"Subject: \xc3\xa8\r\n\r\nok"
    )
    raw = api.get_raw(user_client(user_profile, router), "257")
    assert raw.endswith(b"ok")
    get = next(c.request for c in rsps.calls if c.request.method == "GET")
    assert f"ZM_AUTH_TOKEN={TOKEN}" in get.headers["Cookie"]


def test_fetch_refuses_other_hosts_and_large_items(user_profile, mocked):
    router, rsps = mocked
    c = user_client(user_profile, router)
    for bad in ("https://evil.example.net/x", "http://mail.example.org/x"):
        with pytest.raises(TransportError):
            c.fetch(bad)
    assert not [x for x in rsps.calls if x.request.method == "GET"]
    rsps.add(responses.GET, f"https://{HOST}/big", body=b"x" * 100)
    with pytest.raises(TransportError):
        c.fetch("/big", max_bytes=10)


def test_fetch_reauthenticates_once(user_profile, mocked):
    router, rsps = mocked
    rsps.add(responses.GET, f"https://{HOST}/item", status=401)
    rsps.add(responses.GET, f"https://{HOST}/item", body=b"data")
    c = user_client(user_profile, router)
    assert c.fetch("/item") == b"data"
    assert router.names().count("AuthRequest") == 2


# --------------------------------------------------------------------------- p7m
@pytest.mark.parametrize("encode", [cms, cms_ber, lambda c: base64.encodebytes(cms(c))])
def test_p7m_extract(encode):
    content, layers = p7m.extract(encode(b"%PDF-1.7 contract body"))
    assert content == b"%PDF-1.7 contract body" and layers == 1


def test_p7m_nested_and_names():
    assert p7m.extract(cms(cms(b"x"))) == (b"x", 2)
    assert p7m.inner_name("contratto.pdf.p7m") == "contratto.pdf"
    assert p7m.inner_name("doc.pdf.p7m.p7m", 2) == "doc.pdf"
    assert p7m.inner_name("weird") == "weird.content"


@pytest.mark.parametrize(
    "data",
    [b"", b"not a cms", cms(None), tlv(0x30, tlv(0x06, b"\x2a\x03")), b"\x30\x84\xff\xff\xff\xff"],
)
def test_p7m_rejects_bad_input(data):
    with pytest.raises(p7m.P7mError):
        p7m.extract(data)
    assert not p7m.is_p7m(data)


# --------------------------------------------------------------------------- MIME
@pytest.mark.usefixtures("english")
def test_mime_attachments_and_p7m_content():
    msg = message()
    msg.add_attachment(
        cms(b"%PDF signed"), maintype="application", subtype="pkcs7-mime", filename="c.pdf.p7m"
    )
    msg.add_attachment(b"broken", maintype="application", subtype="octet-stream", filename="x.p7m")
    parsed = mime.parse(msg.as_bytes())
    assert parsed.headers["Subject"] == "Contratto firmato"
    assert parsed.text == "Ciao,\nin allegato il contratto."
    names = [(a.filename, a.extracted_from) for a in parsed.attachments]
    assert names == [("c.pdf.p7m", ""), ("c.pdf", "c.pdf.p7m"), ("x.p7m", "")]
    assert parsed.attachments[1].data == b"%PDF signed"
    assert "not extracted" in parsed.attachments[2].note


def test_mime_html_only_and_attached_message():
    msg = EmailMessage()
    msg["Subject"] = "html"
    msg.set_content(
        "<html><style>p{}</style><p>Ciao <b>Mario</b></p><p>A&amp;B</p></html>", subtype="html"
    )
    inner = message(subject="inner", text="inner body")
    inner.add_attachment(b"secret", maintype="application", subtype="pdf", filename="inner.pdf")
    msg.add_attachment(inner)
    parsed = mime.parse(msg.as_bytes())
    assert parsed.text == "Ciao Mario\n\nA&B"
    assert [a.content_type for a in parsed.attachments] == ["message/rfc822"]  # not descended


def test_mime_smime_signed_message():
    inner = message(text="signed body")
    inner.add_attachment(b"pdf", maintype="application", subtype="pdf", filename="a.pdf")
    outer = EmailMessage()
    outer["Subject"] = "S/MIME"
    outer.set_content(cms(inner.as_bytes()), maintype="application", subtype="pkcs7-mime")
    parsed = mime.parse(outer.as_bytes())
    assert parsed.text == "signed body"
    names = [a.filename for a in parsed.attachments]
    assert names == ["smime.p7m", "smime-content.eml", "a.pdf"]


# --------------------------------------------------------------------------- export
def test_export_layout_is_reproducible_and_contained(tmp_path):
    msg = message(subject="../../escape: what?")
    msg.add_attachment(
        cms(b"%PDF signed"), maintype="application", subtype="pkcs7-mime", filename="c.pdf.p7m"
    )
    msg.add_attachment(b"1", maintype="text", subtype="plain", filename="../../evil.txt")
    msg.add_attachment(b"2", maintype="text", subtype="plain", filename="evil.txt")
    root = tmp_path / "out"
    first = export.export_message(msg.as_bytes(), root, "257", account=OWNER)
    rel = sorted(str(p.relative_to(root.resolve())).replace("\\", "/") for p in first.files)
    base = first.folder.name
    assert base.startswith("2026-12-03_100000_") and base.endswith("_257")
    assert ".." not in base and "/" not in base
    assert rel == sorted(
        f"{base}/{x}"
        for x in (
            "message.eml",
            "message.pdf",
            "attachments/c.pdf.p7m",
            "attachments/c.pdf",
            "attachments/evil.txt",
            "attachments/evil_2.txt",
        )
    )
    assert (first.folder / "message.eml").read_bytes() == msg.as_bytes()
    pdf = (first.folder / "message.pdf").read_bytes()
    assert pdf.startswith(b"%PDF")
    second = export.export_message(msg.as_bytes(), root, "257", account=OWNER)
    assert (second.folder / "message.pdf").read_bytes() == pdf
    assert all(root.resolve() in p.parents for p in first.files)


def test_safe_name_and_inside(tmp_path):
    assert export.safe_name("../../etc/passwd") == "passwd"
    assert export.safe_name("CON.txt") == "_CON.txt"
    assert export.safe_name('a:b?*"<>|.pdf') == "a_b______.pdf"
    assert export.safe_name("...") == "file"
    assert len(export.safe_name("x" * 300 + ".pdf")) <= export.MAX_NAME
    with pytest.raises(ValueError):
        export.inside(tmp_path, tmp_path / ".." / "outside")


# --------------------------------------------------------------------------- access
def test_user_profile_opens_only_its_own_mailbox(user_profile, mocked):
    router, _ = mocked
    c = user_client(user_profile, router)
    assert access.open_mailbox(c, user_profile, None, purpose="x") is c
    assert access.open_mailbox(c, user_profile, USER.upper(), purpose="x") is c
    with pytest.raises(ValueError):
        access.open_mailbox(c, user_profile, OWNER, purpose="x")
    assert list(AuditLog().entries()) == []


def test_admin_delegation_needs_write_mode_and_is_audited(admin_profile, writable, mocked):
    router, _ = mocked
    with pytest.raises(WriteModeDisabled):
        access.open_mailbox(client(admin_profile), admin_profile, OWNER, purpose="x")
    with pytest.raises(ValueError):
        access.open_mailbox(client(writable), writable, None, purpose="x")
    assert "DelegateAuthRequest" not in router.names()
    session = access.open_mailbox(client(writable), writable, OWNER, purpose="export")
    assert isinstance(session, DelegatedClient) and session.authenticated
    (entry,) = AuditLog().entries()
    assert entry["action"] == "mailbox.delegate" and entry["target"] == OWNER
    assert entry["details"]["purpose"] == "export"


def test_module_registered():
    load_builtin_modules()
    info = next(m for m in all_modules() if m.id == "mailbox")
    assert not info.writes and not info.requires_admin


# --------------------------------------------------------------------------- CLI
def _save(profile) -> None:
    ProfileStore().add(profile)
    secrets.set_password(profile.id, PASSWORD)


def test_cli_folders_user_profile(user_profile, mocked):
    router, _ = mocked
    router.script["AuthRequest"] = [(200, auth_ok(ns=NS_ACCOUNT))]
    _save(user_profile)
    router.on(
        "GetFolderRequest",
        mail(
            "GetFolderResponse",
            {
                "folder": [
                    {
                        "id": "1",
                        "folder": [{"id": "2", "name": "Inbox", "absFolderPath": "/Inbox", "n": 7}],
                    }
                ]
            },
        ),
    )
    result = runner.invoke(app, ["mailbox", "folders", "-p", user_profile.name])
    assert result.exit_code == 0, result.output
    assert "/Inbox" in result.output and "DelegateAuthRequest" not in router.names()


def test_cli_export_admin_read_only_refused(admin_profile, mocked, tmp_path):
    router, _ = mocked
    _save(admin_profile)
    args = ["mailbox", "export", "-p", admin_profile.name, "-a", OWNER, "--id", "257"]
    result = runner.invoke(app, [*args, "--out", str(tmp_path), "--yes"])
    assert result.exit_code == 1 and router.seen == []


def test_cli_export_delegated(writable, mocked, tmp_path):
    router, _ = mocked
    _save(writable)
    raw = message().as_bytes().decode()
    router.on("GetMsgRequest", mail("GetMsgResponse", {"m": [{"id": "257", "content": raw}]}))
    out = tmp_path / "exp"
    args = ["mailbox", "export", "-p", writable.name, "-a", OWNER, "--id", "257", "--out", str(out)]
    refused = runner.invoke(app, args, input="n\n")
    assert refused.exit_code == 1 and "DelegateAuthRequest" not in router.names()
    done = runner.invoke(app, args, input="y\n")
    assert done.exit_code == 0, done.output
    (folder,) = [p for p in out.iterdir() if p.is_dir()]
    assert (folder / "message.pdf").exists()
    actions = [e["action"] for e in AuditLog().entries()]
    assert actions == ["mailbox.delegate", "mailbox.export"]
    get_msg = next(e for e in router.seen if "GetMsgRequest" in e["Body"])
    assert get_msg["Header"]["context"]["authToken"] == DELEGATED


def test_cli_export_needs_a_selection(user_profile, tmp_path):
    _save(user_profile)
    result = runner.invoke(
        app, ["mailbox", "export", "-p", user_profile.name, "--out", str(tmp_path)]
    )
    assert result.exit_code == 2


def test_preview_lines_mentions_extraction():
    from diamante.modules.mailbox.qt import preview_lines

    msg = message()
    msg.add_attachment(cms(b"x"), maintype="application", subtype="pkcs7-mime", filename="a.p7m")
    lines = preview_lines(mime.parse(msg.as_bytes()))
    assert any("a.p7m" in line for line in lines) and lines[-1].startswith("Ciao")


def test_paths_are_paths(tmp_path):
    assert isinstance(export.inside(tmp_path, tmp_path / "a"), Path)
