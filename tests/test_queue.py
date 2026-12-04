"""Mail queue module: parsing, request shapes, write-mode guard, dry run, audit, CLI."""

from __future__ import annotations

import json
from datetime import UTC, datetime

import pytest
import responses
from typer.testing import CliRunner

from diamante.cli.main import app
from diamante.core import secrets
from diamante.core.audit import AuditLog
from diamante.core.auth import NS_ADMIN
from diamante.core.errors import ServiceFault
from diamante.core.profiles import ProfileStore
from diamante.core.soap import SoapClient
from diamante.core.writes import PlannedChange, WriteModeDisabled, execute
from diamante.modules import all_modules, load_builtin_modules
from diamante.modules.queue import actions, api
from tests.conftest import HOST, PASSWORD, auth_ok, envelope, fault

ADMIN_URL = f"https://{HOST}:6071/service/admin/soap"
MTA = "mta1.example.org"
runner = CliRunner()


def env(name: str, body: dict) -> dict:
    return envelope(name, body, NS_ADMIN)


def queue_env(items: list[dict], *, more: bool = False, scan: int = 0, total: int = 3) -> dict:
    return env(
        "GetMailQueueResponse",
        {
            "server": [
                {
                    "name": MTA,
                    "queue": [
                        {
                            "name": "deferred",
                            "time": 1764835200000,
                            "scan": scan,
                            "total": total,
                            "more": more,
                            "qs": [
                                {
                                    "type": "reason",
                                    "qsi": [
                                        {"n": 1, "t": "connection timed out"},
                                        {"n": 2, "t": "connect to 192.0.2.1 failed"},
                                    ],
                                },
                                {"type": "todomain", "qsi": [{"n": 3, "t": "example.net"}]},
                            ],
                            "qi": items,
                        }
                    ],
                }
            ]
        },
    )


QI = {
    "id": "4F2A1B3C9D",
    "time": "1764835100",
    "fromdomain": "example.org",
    "size": "2048",
    "from": "a@example.org",
    "to": "x@example.net,y@example.net",
    "host": "client.example.org",
    "addr": "192.0.2.10",
    "reason": "connect to 192.0.2.1 failed",
    "filter": "smtp-amavis:[127.0.0.1]:10024",
    "todomain": "example.net",
    "received": "192.0.2.10",
}


@pytest.fixture
def mocked(router):
    router.on("AuthRequest", auth_ok())
    with responses.RequestsMock(assert_all_requests_are_fired=False) as rsps:
        rsps.add_callback(responses.POST, ADMIN_URL, callback=router)
        yield router


def client(profile) -> SoapClient:
    return SoapClient(profile, lambda: PASSWORD, retry_backoff_s=0)


@pytest.fixture
def writable(admin_profile):
    return admin_profile.model_copy(update={"write_mode_enabled": True})


# --------------------------------------------------------------------------- read
def test_get_queue_request_shape_and_parsing(admin_profile, mocked):
    mocked.on("GetMailQueueRequest", queue_env([QI], more=True))
    page = api.get_queue(
        client(admin_profile),
        MTA,
        "deferred",
        offset=50,
        limit=25,
        filters={"todomain": ["example.net"], "from": ["a@example.org", "b@example.org"]},
        scan=True,
        wait_s=5,
    )
    body = mocked.bodies("GetMailQueueRequest")[0]
    assert body["server"] == {
        "name": MTA,
        "queue": {
            "name": "deferred",
            "scan": 1,
            "wait": 5,
            "query": {
                "offset": 50,
                "limit": 25,
                "field": [
                    {"name": "todomain", "match": [{"value": "example.net"}]},
                    {
                        "name": "from",
                        "match": [{"value": "a@example.org"}, {"value": "b@example.org"}],
                    },
                ],
            },
        },
    }
    assert page.total == 3 and page.more and not page.scanning and page.offset == 50
    assert page.scan_time == datetime(2025, 12, 4, 8, 0, tzinfo=UTC)
    item = page.items[0]
    assert item.id == "4F2A1B3C9D" and item.size == 2048
    assert item.sender == "a@example.org" and item.recipients.startswith("x@")
    assert item.time == datetime(2025, 12, 4, 7, 58, 20, tzinfo=UTC)
    assert [s.count for s in page.summaries["reason"]] == [2, 1]  # sorted by count


def test_get_queue_minimal_request_and_scanning(admin_profile, mocked):
    mocked.on("GetMailQueueRequest", queue_env([], scan=1, total=0))
    page = api.get_queue(client(admin_profile), MTA, "hold")
    body = mocked.bodies("GetMailQueueRequest")[0]["server"]["queue"]
    assert body == {"name": "hold", "query": {"offset": 0, "limit": api.DEFAULT_LIMIT}}
    assert page.scanning and page.items == []


def test_bad_inputs_are_rejected_before_sending(admin_profile, mocked):
    c = client(admin_profile)
    with pytest.raises(ValueError):
        api.get_queue(c, MTA, "deferred; rm")
    with pytest.raises(ValueError):
        api.get_queue(c, MTA, "deferred", filters={"subject": ["x"]})
    for ids in ([], ["ALL"], ["4F2A1B3C9D,ABCDEF1234"], ["x"]):
        with pytest.raises(ValueError):
            api.validate_ids(ids)
    with pytest.raises(ValueError):
        api.action_body(MTA, "deferred", "purge", ["4F2A1B3C9D"])
    assert mocked.seen == []


def test_parse_epoch():
    assert api.parse_epoch("1764835200") == datetime(2025, 12, 4, 8, 0, tzinfo=UTC)
    assert api.parse_epoch(1764835200000) == datetime(2025, 12, 4, 8, 0, tzinfo=UTC)
    assert api.parse_epoch("Thu Dec 4") is None
    assert api.parse_epoch(None) is None


# --------------------------------------------------------------------------- write gate
def test_action_and_flush_request_shapes(writable, mocked, tmp_path):
    mocked.on("MailQueueActionRequest", env("MailQueueActionResponse", {}))
    mocked.on("MailQueueFlushRequest", env("MailQueueFlushResponse", {}))
    audit = AuditLog(tmp_path / "audit.jsonl")
    c = client(writable)
    change = actions.plan_action(
        MTA, "deferred", "hold", ["4F2A1B3C9D", "ABCDEF1234", "4F2A1B3C9D"]
    )
    assert actions.run_action(c, writable, change, dry_run=False, audit=audit) == "ok"
    assert actions.run_action(c, writable, actions.plan_flush(MTA), dry_run=False, audit=audit)
    assert mocked.bodies("MailQueueActionRequest")[0]["server"] == {
        "name": MTA,
        "queue": {
            "name": "deferred",
            "action": {"op": "hold", "by": "id", "_content": "4F2A1B3C9D,ABCDEF1234"},
        },
    }
    assert mocked.bodies("MailQueueFlushRequest")[0]["server"] == {"name": MTA}
    entries = list(audit.entries())
    assert [e["action"] for e in entries] == ["queue.hold", "queue.flush"]
    assert entries[0]["result"] == "ok" and entries[0]["dry_run"] is False
    assert entries[0]["details"]["ids"] == ["4F2A1B3C9D", "ABCDEF1234"]
    assert entries[0]["details"]["login"] == writable.username


def test_write_mode_off_sends_nothing_but_dry_run_is_allowed(admin_profile, mocked, tmp_path):
    audit = AuditLog(tmp_path / "audit.jsonl")
    change = actions.plan_action(MTA, "deferred", "delete", ["4F2A1B3C9D"])
    with pytest.raises(WriteModeDisabled):
        actions.run_action(client(admin_profile), admin_profile, change, dry_run=False, audit=audit)
    assert actions.run_action(None, admin_profile, change, dry_run=True, audit=audit) == "dry-run"
    assert mocked.seen == []
    entries = list(audit.entries())
    assert len(entries) == 1 and entries[0]["dry_run"] is True
    assert entries[0]["details"]["objects"] == ["4F2A1B3C9D"]


def test_failed_action_is_audited_and_not_retried(writable, mocked, tmp_path):
    mocked.on("MailQueueActionRequest", fault("service.FAILURE", "postsuper failed"), status=500)
    audit = AuditLog(tmp_path / "audit.jsonl")
    change = actions.plan_action(MTA, "deferred", "requeue", ["4F2A1B3C9D"])
    with pytest.raises(ServiceFault):
        actions.run_action(client(writable), writable, change, dry_run=False, audit=audit)
    assert mocked.names().count("MailQueueActionRequest") == 1
    (entry,) = audit.entries()
    assert entry["result"].startswith("error:") and "postsuper failed" in entry["result"]


def test_execute_redacts_secrets_in_audit(writable, tmp_path):
    audit = AuditLog(tmp_path / "audit.jsonl")
    change = PlannedChange("x.test", "t", "s", details={"password": "s3cret"})
    execute(writable, change, lambda: None, dry_run=False, audit=audit)
    assert "s3cret" not in (tmp_path / "audit.jsonl").read_text(encoding="utf-8")


def test_plan_lines_include_sender_and_recipients():
    item = api._item(QI)
    change = actions.plan_action(MTA, "deferred", "delete", [item.id], {item.id: item})
    assert change.lines == ("4F2A1B3C9D  a@example.org -> x@example.net,y@example.net",)
    long = PlannedChange("a", "t", "s", lines=tuple(str(i) for i in range(60)))
    assert long.describe(max_lines=50)[-1] == "... (+10)"


def test_module_registered_as_writer():
    load_builtin_modules()
    info = {m.id: m for m in all_modules()}["queue"]
    assert info.writes is True and info.requires_admin


# --------------------------------------------------------------------------- CLI
def _save(profile) -> None:
    ProfileStore().add(profile)
    secrets.set_password(profile.id, PASSWORD)


def test_cli_show(admin_profile, mocked):
    _save(admin_profile)
    mocked.on("GetMailQueueRequest", queue_env([QI], more=True))
    result = runner.invoke(
        app,
        ["queue", "show", "-p", admin_profile.name, "-s", MTA, "--filter", "todomain=example.net"],
    )
    assert result.exit_code == 0, result.output
    assert "4F2A1B3C9D" in result.output and "--offset 1" in result.output
    body = mocked.bodies("GetMailQueueRequest")[0]
    assert body["server"]["queue"]["query"]["field"][0]["name"] == "todomain"
    as_json = runner.invoke(app, ["queue", "show", "-p", admin_profile.name, "-s", MTA, "--json"])
    assert json.loads(as_json.output)["items"][0]["id"] == "4F2A1B3C9D"


def test_cli_show_bad_filter(admin_profile):
    _save(admin_profile)
    result = runner.invoke(
        app, ["queue", "show", "-p", admin_profile.name, "-s", MTA, "--filter", "subject=x"]
    )
    assert result.exit_code == 2


def test_cli_list(admin_profile, mocked):
    _save(admin_profile)
    mocked.on(
        "GetAllServersRequest", env("GetAllServersResponse", {"server": [{"name": MTA, "id": "1"}]})
    )
    mocked.on(
        "GetMailQueueInfoRequest",
        env(
            "GetMailQueueInfoResponse",
            {"server": [{"name": MTA, "queue": [{"name": "deferred", "n": "4"}]}]},
        ),
    )
    result = runner.invoke(app, ["queue", "list", "-p", admin_profile.name])
    assert result.exit_code == 0 and f"{MTA}: 4" in result.output


def test_cli_action_read_only_profile(admin_profile, mocked, config_dir):
    _save(admin_profile)
    args = ["queue", "action", "hold", "-p", admin_profile.name, "-s", MTA, "-q", "deferred"]
    result = runner.invoke(app, [*args, "--id", "4F2A1B3C9D", "--yes"])
    assert result.exit_code == 1 and "--dry-run" in result.output
    dry = runner.invoke(app, [*args, "--id", "4F2A1B3C9D", "--dry-run"])
    assert dry.exit_code == 0, dry.output
    assert mocked.seen == []  # dry run: not even a login
    (entry,) = AuditLog().entries()
    assert entry["dry_run"] is True and entry["action"] == "queue.hold"


def test_cli_action_needs_confirmation(writable, mocked):
    _save(writable)
    mocked.on("MailQueueActionRequest", env("MailQueueActionResponse", {}))
    args = ["queue", "action", "delete", "-p", writable.name, "-s", MTA, "-q", "deferred"]
    refused = runner.invoke(app, [*args, "--id", "4F2A1B3C9D"], input="n\n")
    assert refused.exit_code == 1 and "MailQueueActionRequest" not in mocked.names()
    done = runner.invoke(app, [*args, "--id", "4F2A1B3C9D"], input="y\n")
    assert done.exit_code == 0, done.output
    assert mocked.names().count("MailQueueActionRequest") == 1
    bad = runner.invoke(app, [*args, "--id", "ALL", "--yes"])
    assert bad.exit_code == 2


def test_cli_flush(writable, mocked):
    _save(writable)
    mocked.on("MailQueueFlushRequest", env("MailQueueFlushResponse", {}))
    result = runner.invoke(app, ["queue", "flush", "-p", writable.name, "-s", MTA, "--yes"])
    assert result.exit_code == 0, result.output
    assert mocked.bodies("MailQueueFlushRequest")[0]["server"] == {"name": MTA}
