"""Watcher: WaitSet shapes, checkpoint, catch-up, rule isolation, loop, rules, CLI."""

from __future__ import annotations

import csv
import json
from email.message import EmailMessage

import pytest
import requests
import responses
from typer.testing import CliRunner

from diamante.cli.main import app
from diamante.core import secrets
from diamante.core.auth import NS_ACCOUNT
from diamante.core.errors import RequestTimeout
from diamante.core.profiles import ProfileStore
from diamante.core.soap import SoapClient
from diamante.modules import all_modules, load_builtin_modules
from diamante.modules.mailbox import api as mailbox
from diamante.modules.mailbox import mime
from diamante.modules.watcher import api, pec, rules
from diamante.modules.watcher.checkpoint import CheckpointStore, watch_key
from diamante.modules.watcher.engine import Watcher
from diamante.modules.watcher.rules import Incoming, Rule, RuleContext
from tests.conftest import HOST, PASSWORD, USER, auth_ok, envelope, fault

USER_URL = f"https://{HOST}/service/soap"
runner = CliRunner()


def mail(name: str, body: dict) -> dict:
    return envelope(name, body, mailbox.NS_MAIL)


def raw_message(subject: str = "Hello", headers: dict | None = None, **atts: bytes) -> bytes:
    msg = EmailMessage()
    msg["From"] = "Mario Rossi <mario.rossi@example.org>"
    msg["To"] = USER
    msg["Subject"] = subject
    msg["Date"] = "Thu, 03 Dec 2026 10:00:00 +0100"
    for k, v in (headers or {}).items():
        msg[k] = v
    msg.set_content("body")
    for name, data in atts.items():
        filename = name.replace("_", ".")
        msg.add_attachment(data, maintype="application", subtype="octet-stream", filename=filename)
    return msg.as_bytes()


def search_env(*ids: int, more: bool = False) -> dict:
    return mail(
        "SearchResponse",
        {"more": more, "m": [{"id": str(i), "su": f"s{i}", "d": 1764752400000} for i in ids]},
    )


def msg_env(raw: bytes) -> dict:
    return mail("GetMsgResponse", {"m": [{"id": "x", "content": raw.decode()}]})


@pytest.fixture
def mocked(router):
    router.on("AuthRequest", auth_ok(ns=NS_ACCOUNT))
    with responses.RequestsMock(assert_all_requests_are_fired=False) as rsps:
        rsps.add_callback(responses.POST, USER_URL, callback=router)
        yield router, rsps


@pytest.fixture
def session(user_profile, mocked):
    c = SoapClient(user_profile, lambda: PASSWORD, retry_backoff_s=0)
    c.login()
    return c


class Recording(Rule):
    id = "rec"

    def __init__(self) -> None:
        self.seen: list[str] = []

    def handle(self, ctx: RuleContext, msg: Incoming) -> str:
        self.seen.append(msg.id)
        return "ok"


class Broken(Rule):
    id = "broken"

    def handle(self, ctx: RuleContext, msg: Incoming) -> str:
        raise RuntimeError("boom")


def make(session, tmp_path, rule_list, backlog=0, events=None):
    store = CheckpointStore("k", USER, "/Inbox", base=tmp_path / "state")
    folder = mailbox.Folder("2", "Inbox", "/Inbox")
    ctx = RuleContext(USER, "/Inbox", tmp_path / "out")
    return Watcher(
        session,
        folder,
        rule_list,
        ctx,
        store,
        backlog=backlog,
        on_event=(events.append if events is not None else None),
    )


# --------------------------------------------------------------------------- api
def test_waitset_shapes(session, mocked):
    router, _ = mocked
    router.on("CreateWaitSetRequest", mail("CreateWaitSetResponse", {"waitSet": "ws1", "seq": 0}))
    router.on(
        "WaitSetRequest",
        mail("WaitSetResponse", {"waitSet": "ws1", "seq": "5", "a": [{"id": "acc-1"}]}),
    )
    router.on("DestroyWaitSetRequest", mail("DestroyWaitSetResponse", {"waitSet": "ws1"}))
    ws = api.create_waitset(session, USER, "2")
    assert (ws.id, ws.seq) == ("ws1", "0")
    res = api.wait(session, ws)
    assert res.seq == "5" and res.signaled == ["acc-1"] and not res.canceled
    api.destroy_waitset(session, ws)
    assert router.bodies("CreateWaitSetRequest")[0] == {
        "_jsns": mailbox.NS_MAIL,
        "defTypes": "m",
        "add": {"a": [{"name": USER, "folderInterests": "2"}]},
    }
    body = router.bodies("WaitSetRequest")[0]
    assert body["waitSet"] == "ws1" and body["seq"] == "0" and body["block"] == 1
    assert body["timeout"] == api.WAIT_SECONDS
    assert router.bodies("DestroyWaitSetRequest")[0]["waitSet"] == "ws1"


def test_waitset_errors(session, mocked):
    router, _ = mocked
    router.on(
        "CreateWaitSetRequest",
        mail(
            "CreateWaitSetResponse",
            {"waitSet": "w", "seq": 0, "error": [{"id": "x", "type": "NO_SUCH_ACCOUNT"}]},
        ),
    )
    with pytest.raises(ValueError):
        api.create_waitset(session, USER, None)


def test_read_timeout_is_request_timeout(session, mocked):
    _, rsps = mocked
    rsps.replace(responses.POST, USER_URL, body=requests.exceptions.ReadTimeout("slow"))
    with pytest.raises(RequestTimeout):
        api.wait(session, api.WaitSet("w", "1"))


# --------------------------------------------------------------------------- checkpoint
def test_checkpoint_lifecycle(tmp_path):
    store = CheckpointStore("k", USER, "/Inbox", base=tmp_path)
    assert store.state.high_water is None and store.recover() is None
    store.set_baseline(10)
    store.begin(11)
    again = CheckpointStore("k", USER, "/Inbox", base=tmp_path)  # "crash" here
    assert again.state.in_progress == 11
    assert again.recover() == 11
    assert again.state.high_water == 11 and again.state.interrupted == [11]
    again.begin(12)
    again.done(12)
    data = json.loads(again.path.read_text(encoding="utf-8"))
    assert data["high_water"] == 12 and data["in_progress"] is None and data["processed"] == 1
    again.path.write_text("{broken", encoding="utf-8")
    assert CheckpointStore("k", USER, "/Inbox", base=tmp_path).state.high_water is None


def test_watch_key_is_stable_and_private():
    key = watch_key("pid", "User@Example.org", "/Inbox")
    assert key == watch_key("pid", "user@example.org", "/Inbox")
    assert "example" not in key and len(key) == 20


# --------------------------------------------------------------------------- engine
@pytest.mark.usefixtures("english")
def test_first_run_takes_a_baseline(session, mocked, tmp_path):
    router, _ = mocked
    router.on("SearchRequest", search_env(10, 9))
    events: list[str] = []
    w = make(session, tmp_path, [Recording()], events=events)
    w.prepare()
    assert w.store.state.high_water == 10 and "first run" in events[0]
    assert router.bodies("SearchRequest")[0]["sortBy"] == "idDesc"


def test_backlog_baseline(session, mocked, tmp_path):
    router, _ = mocked
    router.on("SearchRequest", search_env(10, 9, 8))
    w = make(session, tmp_path, [Recording()], backlog=2)
    w.prepare()
    assert w.store.state.high_water == 8


def test_catch_up_in_order_and_exactly_once(session, mocked, tmp_path):
    router, _ = mocked
    router.on("SearchRequest", search_env(13, 12, 11, 10, more=True))
    router.on("GetMsgRequest", msg_env(raw_message()))
    rec = Recording()
    w = make(session, tmp_path, [rec])
    w.store.set_baseline(10)
    result = w.catch_up()
    assert rec.seen == ["11", "12", "13"] and result.processed == 3
    assert w.store.state.high_water == 13 and w.store.state.in_progress is None
    assert w.catch_up().processed == 0  # same search result: nothing new
    assert rec.seen == ["11", "12", "13"]
    assert [b["m"]["id"] for b in router.bodies("GetMsgRequest")] == ["11", "12", "13"]


def test_restart_after_crash_does_not_reprocess(session, mocked, tmp_path):
    router, _ = mocked
    router.on("SearchRequest", search_env(13, 12, 11))
    router.on("GetMsgRequest", msg_env(raw_message()))
    rec = Recording()
    w = make(session, tmp_path, [rec])
    w.store.set_baseline(11)
    w.store.begin(12)  # crashed while processing 12
    w2 = make(session, tmp_path, [rec])
    w2.run_once()
    assert rec.seen == ["13"] and w2.store.state.interrupted == [12]


def test_rule_isolation(session, mocked, tmp_path):
    router, _ = mocked
    router.on("SearchRequest", search_env(11))
    router.on("GetMsgRequest", msg_env(raw_message()))
    rec = Recording()
    events: list[str] = []
    w = make(session, tmp_path, [Broken(), rec], events=events)
    w.store.set_baseline(10)
    result = w.catch_up()
    assert rec.seen == ["11"] and result.rule_errors == 1
    assert w.store.state.high_water == 11
    assert any("[broken] error: RuntimeError: boom" in e for e in events)


def test_unreadable_message_is_reported_not_retried(session, mocked, tmp_path):
    router, _ = mocked
    router.on("SearchRequest", search_env(11))
    router.on("GetMsgRequest", fault("mail.NO_SUCH_MSG"), status=500)
    rec = Recording()
    w = make(session, tmp_path, [rec])
    w.store.set_baseline(10)
    result = w.catch_up()
    assert result.message_errors == 1 and rec.seen == [] and w.store.state.high_water == 11


def test_run_loop_signal_reconnect_and_cleanup(session, mocked, tmp_path, monkeypatch):
    router, _ = mocked
    router.on("SearchRequest", search_env(10))
    router.on("SearchRequest", search_env(10))
    router.on("SearchRequest", search_env(11, 10))
    router.on("GetMsgRequest", msg_env(raw_message()))
    router.on("CreateWaitSetRequest", mail("CreateWaitSetResponse", {"waitSet": "ws1", "seq": 0}))
    router.on(
        "WaitSetRequest",
        mail("WaitSetResponse", {"waitSet": "ws1", "seq": "1", "a": [{"id": "a"}]}),
    )
    router.on("WaitSetRequest", fault("service.FAILURE", "no such waitset"), status=500)
    router.on("WaitSetRequest", mail("WaitSetResponse", {"waitSet": "ws1", "seq": "2"}))
    router.on("DestroyWaitSetRequest", mail("DestroyWaitSetResponse", {}))
    rec = Recording()
    w = make(session, tmp_path, [rec])
    waits: list[float] = []
    monkeypatch.setattr(w._stop, "wait", lambda s: waits.append(s))
    w.run(max_rounds=4)
    assert rec.seen == ["11"]
    assert router.names().count("CreateWaitSetRequest") == 2  # recreated after the error
    assert waits == [2.0]  # backoff before reconnecting
    assert router.names()[-1] == "DestroyWaitSetRequest"
    assert router.bodies("WaitSetRequest")[1]["seq"] == "1"  # highest known seq sent


# --------------------------------------------------------------------------- rules
def _incoming(raw: bytes, msg_id: str = "11") -> Incoming:
    summary = mailbox.MessageSummary(msg_id, date=None)
    return Incoming(summary, raw, mime.parse(raw))


def test_log_rule_csv_is_safe(tmp_path):
    ctx = RuleContext(USER, "/Inbox", tmp_path)
    rules.LogRule().handle(ctx, _incoming(raw_message('=HYPERLINK("x")')))
    rules.LogRule().handle(ctx, _incoming(raw_message("second"), "12"))
    with (tmp_path / "messages.csv").open(encoding="utf-8-sig") as fh:
        rows = list(csv.reader(fh, delimiter=";"))
    assert rows[0] == rules.LogRule.HEADER
    assert rows[1][4] == '\'=HYPERLINK("x")' and rows[2][1] == "12"


@pytest.mark.usefixtures("english")
def test_export_rule(tmp_path):
    ctx = RuleContext(USER, "/Inbox", tmp_path)
    result = rules.ExportRule().handle(ctx, _incoming(raw_message()))
    assert result.startswith("exported to")
    (folder,) = (tmp_path / "messages").iterdir()
    assert (folder / "message.eml").exists() and (folder / "message.pdf").exists()


DATICERT = b"""<?xml version="1.0" encoding="UTF-8"?>
<postacert tipo="avvenuta-consegna" errore="nessuno">
 <intestazione><mittente>a@pec.example.org</mittente>
  <destinatari tipo="certificato">b@pec.example.org</destinatari>
  <oggetto>Contratto</oggetto></intestazione>
 <dati><gestore-emittente>Example</gestore-emittente>
  <data zona="+0100"><giorno>03/12/2026</giorno><ora>10:00:00</ora></data>
  <identificativo>opec-123@pec.example.org</identificativo>
  <msgid>&lt;abc@example.org&gt;</msgid><consegna>b@pec.example.org</consegna></dati>
</postacert>"""


def test_pec_classify():
    receipt = raw_message(
        headers={"X-Ricevuta": "avvenuta-consegna", "X-Riferimento-Message-ID": "<abc@example.org>"}
    )
    info = pec.classify(receipt)
    assert (
        info and info.kind == "receipt:avvenuta-consegna" and info.reference == "<abc@example.org>"
    )
    assert (
        pec.classify(raw_message(headers={"X-Trasporto": "posta-certificata"})).kind == "envelope"
    )
    assert pec.classify(raw_message(headers={"X-Trasporto": "errore"})).kind == "transport-error"
    assert pec.classify(raw_message()) is None


@pytest.mark.usefixtures("english")
def test_pec_rule_register_and_files(tmp_path):
    raw = raw_message(
        "CONSEGNA: Contratto",
        headers={"X-Ricevuta": "avvenuta-consegna", "X-Trasporto": "posta-certificata"},
        daticert_xml=DATICERT,
    )
    ctx = RuleContext(USER, "/Inbox", tmp_path)
    assert (
        rules.PecRule().handle(ctx, _incoming(raw)) == "certified mail: receipt:avvenuta-consegna"
    )
    assert (
        rules.PecRule().handle(ctx, _incoming(raw_message(), "12"))
        == "not a certified mail message"
    )
    with (tmp_path / "pec-register.csv").open(encoding="utf-8-sig") as fh:
        header, row = list(csv.reader(fh, delimiter=";"))
    data = dict(zip(header, row, strict=True))
    assert data["sender"] == "a@pec.example.org" and data["pec_id"] == "opec-123@pec.example.org"
    assert data["error"] == "nessuno" and data["subject"] == "Contratto"
    saved = list((tmp_path / "pec").rglob("daticert.xml"))
    assert len(saved) == 1 and saved[0].read_bytes() == DATICERT


def test_daticert_with_dtd_is_not_parsed():
    evil = b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]><postacert tipo="x"/>'
    parsed = mime.parse(raw_message(daticert_xml=evil))
    assert pec.read_daticert(parsed) == {}


def test_build_rules():
    assert [r.id for r in rules.build_rules(["pec", "log", "pec"])] == ["pec", "log"]
    for bad in ([], ["nope"]):
        with pytest.raises(ValueError):
            rules.build_rules(bad)


def test_module_registered():
    load_builtin_modules()
    info = next(m for m in all_modules() if m.id == "watcher")
    assert not info.writes and not info.requires_admin


# --------------------------------------------------------------------------- CLI
def _save(profile) -> None:
    ProfileStore().add(profile)
    secrets.set_password(profile.id, PASSWORD)


def test_cli_rules():
    result = runner.invoke(app, ["watch", "rules"])
    assert result.exit_code == 0 and "pec" in result.output


def test_cli_once_then_status(user_profile, mocked, tmp_path):
    router, _ = mocked
    _save(user_profile)
    router.on(
        "GetFolderRequest",
        mail(
            "GetFolderResponse",
            {
                "folder": [
                    {"id": "1", "folder": [{"id": "2", "name": "Inbox", "absFolderPath": "/Inbox"}]}
                ]
            },
        ),
    )
    router.on("SearchRequest", search_env(12, 11, 10))
    router.on("GetMsgRequest", msg_env(raw_message()))
    out = tmp_path / "out"
    never = runner.invoke(app, ["watch", "status", "-p", user_profile.name])
    text = never.output.lower()
    assert never.exit_code == 0 and ("never" in text or "mai" in text)
    args = ["watch", "run", "-p", user_profile.name, "--rule", "log", "--out", str(out), "--once"]
    first = runner.invoke(app, [*args, "--backlog", "2"])
    assert first.exit_code == 0, first.output
    rows = (out / "messages.csv").read_text(encoding="utf-8-sig").splitlines()
    assert len(rows) == 3  # header + 11 + 12
    second = runner.invoke(app, args)
    assert second.exit_code == 0
    assert len((out / "messages.csv").read_text(encoding="utf-8-sig").splitlines()) == 3
    status = runner.invoke(app, ["watch", "status", "-p", user_profile.name])
    assert "high_water: 12" in status.output
    assert "DelegateAuthRequest" not in router.names()


def test_cli_admin_read_only_refused(admin_profile, tmp_path, router):
    _save(admin_profile)
    with responses.RequestsMock(assert_all_requests_are_fired=False):
        result = runner.invoke(
            app,
            [
                "watch",
                "run",
                "-p",
                admin_profile.name,
                "-a",
                USER,
                "--rule",
                "log",
                "--out",
                str(tmp_path),
                "--yes",
            ],
        )
    assert result.exit_code == 1 and router.seen == []
