"""Who has access (grants, shares, owners, members, group expansion) and snapshots."""

from __future__ import annotations

import json
from datetime import UTC, datetime

import pytest
import responses
from typer.testing import CliRunner

from diamante.cli.main import app
from diamante.core import secrets
from diamante.core.auth import NS_ADMIN
from diamante.core.i18n import t
from diamante.core.profiles import ProfileStore
from diamante.core.soap import SoapClient
from diamante.modules.compare import diff, snapshots
from diamante.modules.compare.diff import DIFFERENT, Entity
from diamante.modules.compare.sources import Options, Target, compare_with_snapshot
from diamante.modules.whohas import api
from tests.conftest import HOST, PASSWORD, auth_ok, envelope

ADMIN_URL = f"https://{HOST}:6071/service/admin/soap"
ALICE = "alice@example.org"
BOB = "bob@example.org"
STAFF = "staff@example.org"
IT = "it@example.org"
runner = CliRunner()


def env(name: str, body: dict) -> dict:
    return envelope(name, body, NS_ADMIN)


def grants(*items: tuple[str, str, str, str, str, bool]) -> dict:
    return env(
        "GetGrantsResponse",
        {
            "grant": [
                {
                    "target": [{"type": tt, "id": "t", "name": tn}],
                    "grantee": [{"type": gt, "id": "g", "name": gn}],
                    "right": [{"_content": right, **({"deny": 1} if deny else {})}],
                }
                for tt, tn, gt, gn, right, deny in items
            ]
        },
    )


def shares(owner: str, *items: tuple[str, str, str, str]) -> dict:
    return env(
        "GetShareInfoResponse",
        {
            "share": [
                {
                    "ownerEmail": owner,
                    "folderPath": p,
                    "view": "appointment",
                    "rights": r,
                    "granteeType": gt,
                    "granteeName": gn,
                }
                for p, r, gt, gn in items
            ]
        },
    )


def dl(name: str, members: list[str], owners: tuple[str, ...] = ()) -> dict:
    return env(
        "GetDistributionListResponse",
        {
            "more": False,
            "dl": [
                {
                    "name": name,
                    "id": f"id-{name}",
                    "dlm": [{"_content": m} for m in members],
                    "owners": [{"owner": [{"name": o, "id": "o", "type": "usr"} for o in owners]}],
                }
            ],
        },
    )


@pytest.fixture
def mocked(router):
    router.on("AuthRequest", auth_ok())
    with responses.RequestsMock(assert_all_requests_are_fired=False) as rsps:
        rsps.add_callback(responses.POST, ADMIN_URL, callback=router)
        yield router


@pytest.fixture
def client(admin_profile, mocked):
    c = SoapClient(admin_profile, lambda: PASSWORD, retry_backoff_s=0)
    c.login()
    return c


# --------------------------------------------------------------------------- lookups
def test_account_access_grants_domain_and_shares(client, mocked):
    mocked.on("GetGrantsRequest", grants(("account", ALICE, "usr", BOB, "sendAs", False)))
    mocked.on(
        "GetGrantsRequest",
        grants(("domain", "example.org", "grp", STAFF, "domainAdminRights", False)),
    )
    mocked.on("GetShareInfoRequest", shares(ALICE, ("/Calendar", "r", "usr", BOB)))
    entries = api.lookup(client, "account", ALICE)
    targets = [b["target"] for b in mocked.bodies("GetGrantsRequest")]
    assert targets == [
        {"type": "account", "by": "name", "_content": ALICE},
        {"type": "domain", "by": "name", "_content": "example.org"},
    ]
    by_kind = {e.kind: e for e in entries}
    assert by_kind["grant"].who == BOB and by_kind["grant"].permission == "sendAs"
    assert by_kind["domain-grant"].who_type == "grp"
    assert by_kind["share"].what == "/Calendar" and by_kind["share"].permission == "r"


def test_folder_access_includes_subfolders_only(client, mocked):
    mocked.on(
        "GetShareInfoRequest",
        shares(
            ALICE,
            ("/Calendar", "r", "usr", BOB),
            ("/Calendar/Team", "rw", "grp", STAFF),
            ("/Calendario", "r", "all", ""),
        ),
    )
    entries = api.lookup(client, "folder", ALICE, folder="/Calendar/")
    assert [(e.what, e.who) for e in entries] == [("/Calendar", BOB), ("/Calendar/Team", STAFF)]
    with pytest.raises(ValueError):
        api.lookup(client, "folder", ALICE)


def test_dl_access_owners_members_and_deny(client, mocked):
    mocked.on("GetGrantsRequest", grants(("dl", STAFF, "all", "", "sendToDistList", True)))
    mocked.on("GetDistributionListRequest", dl(STAFF, [ALICE, BOB], owners=(IT,)))
    entries = api.lookup(client, "dl", STAFF)
    kinds = [(e.kind, e.who) for e in entries]
    assert ("owner", IT) in kinds and ("member", ALICE) in kinds
    denied = next(e for e in entries if e.kind == "grant")
    assert denied.deny and denied.who == "all"
    mocked.script["GetGrantsRequest"] = []
    mocked.on("GetGrantsRequest", grants())
    no_members = api.lookup(client, "dl", STAFF, include_members=False)
    assert all(e.kind != "member" for e in no_members)


def test_expand_groups_nested_with_cycle(client, mocked):
    mocked.on(
        "GetAllDistributionListsRequest",
        env(
            "GetAllDistributionListsResponse",
            {"dl": [{"name": STAFF, "id": "1"}, {"name": IT, "id": "2"}]},
        ),
    )

    def members(body):
        name = body["dl"]["_content"]
        return 200, dl(name, {STAFF: [ALICE, IT], IT: [BOB, STAFF]}[name])

    mocked.on_call("GetDistributionListRequest", members)
    entry = api.AccessEntry(STAFF, "grp", "share", "/Calendar", "r")
    out = api.expand_groups(client, [entry])
    people = {(e.who, e.via) for e in out[1:]}
    assert people == {(ALICE, STAFF), (IT, STAFF), (BOB, f"{STAFF} → {IT}")}
    assert mocked.names().count("GetAllDistributionListsRequest") == 1
    assert all(e.permission == "r" and e.what == "/Calendar" for e in out)


def test_expand_groups_respects_cap(client, mocked):
    mocked.on("GetAllDistributionListsRequest", env("GetAllDistributionListsResponse", {}))
    mocked.on("GetDistributionListRequest", dl(STAFF, [f"u{i}@example.org" for i in range(10)]))
    out = api.expand_groups(
        client, [api.AccessEntry(STAFF, "grp", "grant", ALICE, "sendAs")], max_entries=4
    )
    assert len(out) == 4


# --------------------------------------------------------------------------- snapshots
def entity(quota: str, hashed: str = "{SSHA}x") -> Entity:
    attrs = diff.mask_secrets({"zimbraMailQuota": [quota], "userPassword": [hashed]})
    return Entity(
        "account", ALICE, "lab-admin", {"attrs": attrs, "aliases": {"al@example.org": []}}
    )


def test_snapshot_save_list_load_without_secrets(admin_profile):
    first = snapshots.save(entity("1"), admin_profile, now=datetime(2026, 12, 1, tzinfo=UTC))
    second = snapshots.save(entity("2"), admin_profile, now=datetime(2026, 12, 2, tzinfo=UTC))
    text = first.read_text("utf-8")
    assert "{SSHA}x" not in text and PASSWORD not in text
    found = snapshots.list_snapshots(admin_profile, "account", ALICE)
    assert [i.path for i in found] == [second, first]  # newest first
    assert snapshots.find(admin_profile, "account", ALICE) == second
    assert snapshots.find(admin_profile, "account", ALICE, first.name[:8]) == first
    loaded = snapshots.load(first, label="snap")
    assert loaded.sections["attrs"]["zimbraMailQuota"] == ["1"]
    assert loaded.source.startswith("snap ")
    (first.parent / "broken.json").write_text("{", "utf-8")
    assert len(snapshots.list_snapshots(admin_profile)) == 2  # unreadable files skipped


def test_snapshot_refuses_events_and_missing(admin_profile):
    with pytest.raises(snapshots.SnapshotError):
        snapshots.save(Entity("events", ALICE, "p", {}), admin_profile)
    with pytest.raises(snapshots.SnapshotError):
        snapshots.find(admin_profile, "account", BOB)


def test_digest_key_lives_in_keyring_and_is_stable(memory_keyring):
    diff._digest_key = None
    first = diff.mask_secrets({"userPassword": ["h"]})["userPassword"]
    diff._digest_key = None  # a new run: the key is read back from the keyring
    assert diff.mask_secrets({"userPassword": ["h"]})["userPassword"] == first
    assert any(user == "local:secret-digest" for _, user in memory_keyring.store)


def test_compare_with_snapshot_shows_changes(admin_profile, mocked):
    path = snapshots.save(entity("1"), admin_profile)
    mocked.on("GetAllCosRequest", env("GetAllCosResponse", {}))
    mocked.on("GetAccountMembershipRequest", env("GetAccountMembershipResponse", {}))
    mocked.on(
        "GetAccountRequest",
        env(
            "GetAccountResponse",
            {
                "account": [
                    {
                        "name": ALICE,
                        "id": "1",
                        "a": [
                            {"n": "zimbraMailQuota", "_content": "2"},
                            {"n": "userPassword", "_content": "{SSHA}x"},
                            {"n": "zimbraMailAlias", "_content": "al@example.org"},
                        ],
                    }
                ]
            },
        ),
    )
    result = compare_with_snapshot(
        "account",
        Target(admin_profile, ALICE),
        path,
        lambda p: PASSWORD,
        Options(),
        client_factory=lambda p, pw: SoapClient(p, pw, retry_backoff_s=0),
    )
    rows = {r.key: r for r in result.sections[0].rows}
    assert rows["zimbraMailQuota"].status == DIFFERENT
    assert not rows["userPassword"].differs  # same hash, same digest across runs
    assert result.differences == 1
    with pytest.raises(ValueError):
        compare_with_snapshot("cos", Target(admin_profile, ALICE), path, lambda p: PASSWORD)


# --------------------------------------------------------------------------- CLI
def _save(profile) -> None:
    ProfileStore().add(profile)
    secrets.set_password(profile.id, PASSWORD)


def test_cli_access_account_json(admin_profile, mocked):
    _save(admin_profile)

    def by_target(body):
        if body["target"]["type"] == "account":
            return 200, grants(("account", ALICE, "usr", BOB, "sendAs", False))
        return 200, grants()

    mocked.on_call("GetGrantsRequest", by_target)
    mocked.on("GetShareInfoRequest", shares(ALICE))
    result = runner.invoke(app, ["access", "account", ALICE, "-p", admin_profile.name, "--json"])
    assert result.exit_code == 0, result.output
    assert json.loads(result.output)[0]["who"] == BOB
    text = runner.invoke(app, ["access", "account", ALICE, "-p", admin_profile.name])
    assert t("account.rights.sendAs") in text.output


def test_cli_snapshot_save_list_diff(admin_profile, mocked):
    _save(admin_profile)
    mocked.on(
        "GetCosRequest",
        env(
            "GetCosResponse",
            {"cos": [{"id": "1", "name": "vip", "a": [{"n": "zimbraMailQuota", "_content": "5"}]}]},
        ),
    )
    saved = runner.invoke(app, ["snapshot", "save", "cos", "vip", "-p", admin_profile.name])
    assert saved.exit_code == 0, saved.output
    listed = runner.invoke(app, ["snapshot", "list", "-p", admin_profile.name])
    assert "vip" in listed.output
    same = runner.invoke(app, ["snapshot", "diff", "cos", "vip", "-p", admin_profile.name])
    assert same.exit_code == 0, same.output
    mocked.script["GetCosRequest"] = []
    mocked.on(
        "GetCosRequest",
        env(
            "GetCosResponse",
            {"cos": [{"id": "1", "name": "vip", "a": [{"n": "zimbraMailQuota", "_content": "9"}]}]},
        ),
    )
    changed = runner.invoke(app, ["snapshot", "diff", "cos", "vip", "-p", admin_profile.name])
    assert changed.exit_code == 1 and "zimbraMailQuota" in changed.output
    bad = runner.invoke(app, ["snapshot", "save", "events", ALICE, "-p", admin_profile.name])
    assert bad.exit_code == 2
