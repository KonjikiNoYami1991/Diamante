"""Servers and global configuration: the catalogue, reads from mocked GetAllConfig /
GetAllServers / GetServer, ModifyConfig / ModifyServer plans and the page.
Not yet verified on a real server."""

from __future__ import annotations

import pytest
import responses

from diamante.core.auth import NS_ADMIN
from diamante.core.i18n import t
from diamante.core.soap import SoapClient
from diamante.modules import all_modules, load_builtin_modules
from diamante.modules.servers import api, plans
from tests.conftest import HOST, PASSWORD, auth_ok, envelope

ADMIN_URL = f"https://{HOST}:6071/service/admin/soap"


def env(name: str, body: dict) -> dict:
    return envelope(name, body, NS_ADMIN)


def attrs(**values) -> list[dict]:
    return [
        {"n": k, "_content": v}
        for k, vs in values.items()
        for v in ([vs] if isinstance(vs, str) else vs)
    ]


@pytest.fixture
def mocked(router):
    router.on("AuthRequest", auth_ok())
    with responses.RequestsMock(assert_all_requests_are_fired=False) as rsps:
        rsps.add_callback(responses.POST, ADMIN_URL, callback=router)
        yield router


def client(profile) -> SoapClient:
    return SoapClient(profile, lambda: PASSWORD, retry_backoff_s=0)


def test_registered():
    load_builtin_modules()
    info = next(m for m in all_modules() if m.id == "servers")
    assert info.writes and info.requires_admin


def test_catalogue_words_and_safety():
    cat = api.catalog()
    names = {a.name for a in cat}
    assert len(cat) > 500 and len(names) == len(cat)
    for secret in ("zimbraAuthTokenKey", "zimbraSSLPrivateKey", "zimbraNetworkLicense"):
        assert secret not in names  # secrets are never shown nor changed
    for a in cat:
        assert a.scope and set(a.scope) <= {"global", "server"}
        assert a.group_label != f"cfg.group.{a.group}"
        if a.group != "advanced":
            assert a.labelled, a.name
            for value in a.values:
                assert t(f"cfg.v.{value}") != f"cfg.v.{value}", (a.name, value)
    # attribute table 5.5.0: new in 26.3 / 26.9, and what those releases deprecate
    assert {"carbonioMemcachedEndpoint", "carbonioPublicFreeBusyAllowed"} <= names
    assert not {"zimbraMemcachedBindPort", "zimbraMailDomainQuota"} & names
    assert not {"zimbraDomainAggregateQuota", "zimbraReverseProxySNIEnabled"} & names
    relay = next(a for a in cat if a.name == "zimbraMtaRelayHost")
    assert relay.group == "mta" and relay.restart  # Postfix needs a restart
    assert "zimbraServiceHostname" in api.names("server")
    assert "zimbraServiceHostname" not in api.names("global")
    with pytest.raises(ValueError):
        api._elements({"zimbraServiceHostname": ["x"]}, api.GLOBAL)


def test_reads(admin_profile, mocked):
    mocked.on(
        "GetAllConfigRequest",
        env("GetAllConfigResponse", {"a": attrs(zimbraSpamKillPercent="75")}),
    )
    mocked.on(
        "GetAllServersRequest",
        env(
            "GetAllServersResponse",
            {
                "server": [
                    {"name": "mta.example.org", "id": "s2"},
                    {"name": "mail.example.org", "id": "s1"},
                ]
            },
        ),
    )
    mocked.on(
        "GetServerRequest",
        env(
            "GetServerResponse",
            {
                "server": [
                    {
                        "name": "mail.example.org",
                        "id": "s1",
                        "a": attrs(
                            zimbraImapBindPort="143", zimbraMtaRelayHost="relay.example.org"
                        ),
                    }
                ]
            },
        ),
    )
    mocked.on(
        "GetServerRequest",
        env(
            "GetServerResponse",
            {
                "server": [
                    {
                        "name": "mail.example.org",
                        "id": "s1",
                        "a": attrs(zimbraMtaRelayHost="relay.example.org"),
                    }
                ]
            },
        ),
    )
    c = client(admin_profile)
    glob = api.read_global(c)
    assert glob.own == glob.effective == {"zimbraSpamKillPercent": ["75"]}
    assert [s.name for s in api.list_servers(c)] == ["mail.example.org", "mta.example.org"]
    values = api.read_server(c, "s1")
    assert values.effective["zimbraImapBindPort"] == ["143"]
    assert "zimbraImapBindPort" not in values.own
    sent = mocked.bodies("GetServerRequest")
    assert [b["applyConfig"] for b in sent] == [1, 0]
    assert sent[0]["server"] == {"by": "id", "_content": "s1"}


def test_plans(admin_profile, mocked):
    server = api.Server("s1", "mail.example.org")
    before = {"zimbraMtaRelayHost": ["relay.example.org"]}
    assert (
        plans.plan_server(server, before, {"zimbraMtaRelayHost": ["relay.example.org"]}).steps == []
    )
    plan = plans.plan_server(
        server, before, {"zimbraMtaRelayHost": [], "zimbraImapServerEnabled": ["FALSE"]}
    )
    lines = "\n".join(plan.steps[0].change.lines)
    assert t("cfg.zimbraImapServerEnabled") in lines and t("report.no") in lines
    assert any("mta" in n for n in plan.notes)  # services to restart
    mocked.on("ModifyServerRequest", env("ModifyServerResponse", {}))
    plan.steps[0].run(client(admin_profile))
    body = mocked.bodies("ModifyServerRequest")[0]
    assert body["id"] == "s1"
    assert {"n": "zimbraMtaRelayHost", "_content": ""} in body["a"]  # removed: global again
    mocked.on("ModifyConfigRequest", env("ModifyConfigResponse", {}))
    glob = plans.plan_global({}, {"zimbraSpamKillPercent": ["80"]})
    assert glob.steps[0].change.action == "config.modify"
    glob.steps[0].run(client(admin_profile))
    assert mocked.bodies("ModifyConfigRequest")[0]["a"] == [
        {"n": "zimbraSpamKillPercent", "_content": "80"}
    ]


# ------------------------------------------------------------------- volumes
def test_storage_volumes(admin_profile, mocked, tmp_path):
    from diamante.core.audit import AuditLog
    from diamante.core.i18n import t
    from diamante.modules.accounts import plans as account_plans
    from diamante.modules.servers import volumes

    nodes = [
        {"id": 2, "name": "index1", "rootpath": "/opt/zextras/index", "type": 10, "isCurrent": 1},
        {"id": 1, "name": "message1", "rootpath": "/opt/zextras/store", "type": 1,
         "compressBlobs": 0, "compressionThreshold": 4096, "isCurrent": 1},
        {"id": 3, "name": "old", "rootpath": "/opt/zextras/store-old", "type": 1},
    ]  # fmt: skip
    mocked.on("GetAllVolumesRequest", env("GetAllVolumesResponse", {"volume": nodes}))
    found = volumes.list_volumes(client(admin_profile))
    assert [v.name for v in found] == ["message1", "old", "index1"]
    message, old, index = found
    assert message.current and message.threshold == 4096 and not old.current
    assert index.type_text == t("vol.type.10")

    for bad in ("relative/path", "/opt/../etc"):
        with pytest.raises(ValueError):
            volumes.plan_create("new", bad, 1, False, 0, found)
    with pytest.raises(ValueError):
        volumes.plan_create("old", "/opt/zextras/store3", 1, False, 0, found)  # name taken
    assert volumes.plan_delete(message).steps == []  # the current volume
    assert volumes.plan_current(message).steps == []
    assert volumes.plan_modify(old, "old", "/opt/zextras/store-old", False, 0).steps == []
    todo = [
        volumes.plan_create("store2", "/opt/zextras/store2", 1, True, 8192, found),
        volumes.plan_modify(old, "archive", "/opt/zextras/store-old", True, 0),
        volumes.plan_current(old),
        volumes.plan_delete(old),
    ]
    writable = admin_profile.model_copy(update={"write_mode_enabled": True})
    for name in ("CreateVolume", "ModifyVolume", "SetCurrentVolume", "DeleteVolume"):
        mocked.on(f"{name}Request", env(f"{name}Response", {}))
    audit = AuditLog(tmp_path / "a.jsonl")
    c = client(writable)
    for p in todo:
        assert account_plans.plan_succeeded(
            account_plans.run_plan(c, writable, p, dry_run=False, audit=audit)
        )
    assert mocked.bodies("CreateVolumeRequest")[0]["volume"] == {
        "name": "store2",
        "rootpath": "/opt/zextras/store2",
        "type": 1,
        "compressBlobs": 1,
        "compressionThreshold": 8192,
    }
    assert mocked.bodies("ModifyVolumeRequest")[0] == {
        "_jsns": NS_ADMIN,
        "id": 3,
        "volume": {"name": "archive", "compressBlobs": 1},
    }
    assert mocked.bodies("SetCurrentVolumeRequest")[0] == {"_jsns": NS_ADMIN, "id": 3, "type": 1}
    assert mocked.bodies("DeleteVolumeRequest")[0] == {"_jsns": NS_ADMIN, "id": 3}
    assert [e["action"] for e in audit.entries()] == [
        "volume.create", "volume.modify", "volume.current", "volume.delete",
    ]  # fmt: skip
