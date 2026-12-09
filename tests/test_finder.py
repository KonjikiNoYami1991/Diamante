"""Search everywhere, address owners, alias conflicts and nested lists."""

from __future__ import annotations

import json

import pytest
import responses
from typer.testing import CliRunner

from diamante.cli.main import app
from diamante.core import secrets
from diamante.core.auth import NS_ADMIN
from diamante.core.profiles import ProfileStore
from diamante.core.soap import SoapClient
from diamante.modules.finder import api
from tests.conftest import HOST, PASSWORD, auth_ok, envelope, fault

ADMIN_URL = f"https://{HOST}:6071/service/admin/soap"
ALICE = "alice@example.org"
BOB = "bob@example.org"
STAFF = "staff@example.org"
IT = "it@example.org"
runner = CliRunner()


def env(name: str, body: dict) -> dict:
    return envelope(name, body, NS_ADMIN)


def attrs(**values: str | list[str]) -> list[dict]:
    out = []
    for n, v in values.items():
        for item in v if isinstance(v, list) else [v]:
            out.append({"n": n, "_content": item})
    return out


def directory(more: bool = False, **elements: list[dict]) -> dict:
    return env("SearchDirectoryResponse", {"more": more, **elements})


def dl(name: str, members: list[str]) -> dict:
    return env(
        "GetDistributionListResponse",
        {
            "more": False,
            "dl": [{"name": name, "id": f"id-{name}", "dlm": [{"_content": m} for m in members]}],
        },
    )


def all_lists(*names: str) -> dict:
    return env(
        "GetAllDistributionListsResponse", {"dl": [{"name": n, "id": f"id-{n}"} for n in names]}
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


# --------------------------------------------------------------------------- filters
def test_ldap_escape_and_text_filter():
    assert api.ldap_escape("a*b(c)\\d\0") == "a\\2ab\\28c\\29\\5cd\\00"
    query = api.text_filter(" ali*(ce) ")
    assert query.startswith("(|(mail=*ali\\2a\\28ce\\29*)")
    assert "(displayName=*ali\\2a\\28ce\\29*)" in query
    assert query.count("(") == query.count(")")
    with pytest.raises(ValueError):
        api.text_filter("  ")


# --------------------------------------------------------------------------- search
def test_search_all_kinds_paged(client, mocked):
    mocked.on(
        "SearchDirectoryRequest",
        directory(
            more=True,
            account=[
                {
                    "name": ALICE,
                    "id": "1",
                    "a": attrs(
                        displayName="Alice",
                        zimbraAccountStatus="active",
                        mail=[ALICE, "ali@example.org"],
                    ),
                }
            ],
            alias=[{"name": "boss@example.org", "id": "2", "targetName": ALICE, "type": "account"}],
        ),
    )
    mocked.on(
        "SearchDirectoryRequest",
        directory(
            dl=[{"name": STAFF, "id": "3", "dynamic": 1}],
            calresource=[{"name": "room@example.org", "id": "4", "a": attrs(displayName="Room")}],
        ),
    )
    found = api.search(client, "ali", domain="example.org")
    assert [(e.kind, e.name) for e in found] == [
        ("account", ALICE),
        ("dl", STAFF),
        ("alias", "boss@example.org"),
        ("resource", "room@example.org"),
    ]
    alice = found[0]
    assert alice.display == "Alice" and alice.status == "active"
    assert alice.addresses == ("ali@example.org", ALICE)
    assert found[1].dynamic and found[2].target == ALICE
    first, second = mocked.bodies("SearchDirectoryRequest")
    assert first["types"] == "accounts,distributionlists,aliases,resources"
    assert first["domain"] == "example.org" and "(uid=*ali*)" in first["query"]
    assert first["offset"] == 0 and second["offset"] == 2


def test_search_cap_and_kinds(client, mocked):
    mocked.on(
        "SearchDirectoryRequest",
        directory(
            more=True, account=[{"name": f"u{i}@example.org", "id": str(i)} for i in range(5)]
        ),
    )
    found = api.search(client, "u", kinds=("account",), max_results=3)
    assert len(found) == 3
    assert mocked.bodies("SearchDirectoryRequest")[0]["types"] == "accounts"
    with pytest.raises(ValueError):
        api.search(client, "u", kinds=("cos",))


# --------------------------------------------------------------------------- owners
def test_owner_of_single_owner(client, mocked):
    mocked.on(
        "SearchDirectoryRequest",
        directory(
            account=[
                {"name": ALICE, "id": "1", "a": attrs(mail=[ALICE, "boss@example.org"])},
                {"name": "boss@other.example.org", "id": "9"},  # same uid, other domain
            ],
            alias=[{"name": "boss@example.org", "id": "2", "targetName": ALICE}],
        ),
    )
    result = api.owner_of(client, "Boss@example.org")
    assert [o.name for o in result.owners] == [ALICE]
    assert not result.conflict and not result.dangling
    query = mocked.bodies("SearchDirectoryRequest")[0]["query"]
    assert "(zimbraMailAlias=boss@example.org)" in query and "(uid=boss)" in query
    with pytest.raises(ValueError):
        api.owner_of(client, "not an address")


def test_owner_of_conflict_and_dangling(client, mocked):
    mocked.on(
        "SearchDirectoryRequest",
        directory(
            account=[{"name": ALICE, "id": "1", "a": attrs(zimbraMailAlias="x@example.org")}],
            dl=[{"name": STAFF, "id": "3", "a": attrs(mail="x@example.org")}],
            alias=[{"name": "x@example.org", "id": "2", "targetName": BOB}],
        ),
    )
    result = api.owner_of(client, "x@example.org")
    assert result.conflict
    assert [a.name for a in result.dangling] == ["x@example.org"]


def test_conflicts_scan(client, mocked):
    mocked.on(
        "SearchDirectoryRequest",
        directory(
            account=[
                {"name": ALICE, "id": "1", "a": attrs(mail=[ALICE, "x@example.org"])},
                {"name": BOB, "id": "2", "a": attrs(zimbraMailAlias="x@example.org")},
            ],
            alias=[
                {"name": "x@example.org", "id": "3", "targetName": ALICE},
                {"name": "old@example.org", "id": "4", "targetName": "gone@example.org"},
                {"name": "lost@example.org", "id": "5", "targetName": ""},
            ],
        ),
    )
    found = api.conflicts(client)
    assert [(c.kind, c.address) for c in found] == [
        ("dangling", "lost@example.org"),
        ("dangling", "old@example.org"),
        ("shared", "x@example.org"),
    ]
    assert found[2].objects == (ALICE, BOB)
    assert "query" not in mocked.bodies("SearchDirectoryRequest")[0]
    # with a domain, a target outside it is not called dangling
    scoped = api.conflicts(client, domain="example.org")
    assert [c.address for c in scoped if c.kind == "dangling"] == ["lost@example.org"]


# --------------------------------------------------------------------------- tree
def test_dl_tree_nested_with_cycle(client, mocked):
    mocked.on("GetAllDistributionListsRequest", all_lists(STAFF, IT))
    tables = {STAFF: [ALICE, IT, BOB], IT: [BOB, STAFF, "carol@example.org"]}
    mocked.on_call(
        "GetDistributionListRequest",
        lambda body: (200, dl(body["dl"]["_content"], tables[body["dl"]["_content"]])),
    )
    tree = api.dl_tree(client, STAFF)
    assert tree.recipients == [ALICE, BOB, "carol@example.org"]
    assert tree.cycles == [f"{STAFF} → {IT} → {STAFF}"]
    assert tree.lists == 2 and not tree.truncated
    lines = [(d, n.name, n.kind) for d, n in tree.root.walk()]
    assert lines[:3] == [(0, STAFF, "list"), (1, ALICE, "member"), (1, IT, "list")]
    assert (2, STAFF, "cycle") in lines
    assert mocked.names().count("GetDistributionListRequest") == 2  # each list read once


def test_dl_tree_limits(client, mocked):
    mocked.on("GetAllDistributionListsRequest", all_lists(STAFF, IT))
    mocked.on_call(
        "GetDistributionListRequest",
        lambda body: (
            200,
            dl(body["dl"]["_content"], [IT if body["dl"]["_content"] == STAFF else ALICE, BOB]),
        ),
    )
    deep = api.dl_tree(client, STAFF, max_depth=1)
    assert deep.truncated and any(n.kind == "deep" for _, n in deep.root.walk())
    small = api.dl_tree(client, STAFF, max_nodes=1)
    assert small.truncated


# --------------------------------------------------------------------------- CLI
def _save(profile) -> None:
    ProfileStore().add(profile)
    secrets.set_password(profile.id, PASSWORD)


def test_cli_find_text_and_owner(admin_profile, mocked):
    _save(admin_profile)
    mocked.on(
        "SearchDirectoryRequest",
        directory(account=[{"name": ALICE, "id": "1", "a": attrs(displayName="Alice")}]),
    )
    out = runner.invoke(app, ["find", "text", "ali", "-p", admin_profile.name])
    assert out.exit_code == 0, out.output
    assert ALICE in out.output and "Alice" in out.output
    as_json = runner.invoke(app, ["find", "text", "ali", "-p", admin_profile.name, "--json"])
    assert json.loads(as_json.output)[0]["name"] == ALICE
    owner = runner.invoke(app, ["find", "owner", ALICE, "-p", admin_profile.name])
    assert owner.exit_code == 0, owner.output
    bad = runner.invoke(app, ["find", "text", "x", "-k", "domain", "-p", admin_profile.name])
    assert bad.exit_code == 2


def test_cli_find_conflicts_and_tree(admin_profile, mocked):
    _save(admin_profile)
    mocked.on(
        "SearchDirectoryRequest",
        directory(alias=[{"name": "old@example.org", "id": "4", "targetName": ""}]),
    )
    conflicts = runner.invoke(app, ["find", "conflicts", "-p", admin_profile.name])
    assert conflicts.exit_code == 1 and "old@example.org" in conflicts.output
    mocked.on("GetAllDistributionListsRequest", all_lists(STAFF))
    mocked.on("GetDistributionListRequest", dl(STAFF, [ALICE, BOB]))
    tree = runner.invoke(app, ["find", "tree", STAFF, "-p", admin_profile.name])
    assert tree.exit_code == 0, tree.output
    assert ALICE in tree.output
    people = runner.invoke(app, ["find", "tree", STAFF, "-p", admin_profile.name, "--recipients"])
    assert people.stdout.split()[:2] == [ALICE, BOB]


# --------------------------------------------------------------------------- quick search
def test_quick_search_one_request_best_first(client, mocked):
    mocked.on(
        "SearchDirectoryRequest",
        directory(
            more=True,
            account=[{"name": "xalice@example.org", "id": "1"}, {"name": ALICE, "id": "2"}],
            domain=[{"name": "alice.example.org", "id": "3"}],
        ),
    )
    found, domains_ok = api.quick_search(client, "alice@example.org")
    assert domains_ok
    assert [(e.kind, e.name) for e in found] == [
        ("account", ALICE),  # exact name first
        ("account", "xalice@example.org"),
        ("domain", "alice.example.org"),
    ]
    (body,) = mocked.bodies("SearchDirectoryRequest")  # one request, no paging
    assert body["types"] == "accounts,distributionlists,aliases,resources,domains"
    assert (
        body["limit"] == api.QUICK_LIMIT
        and "(zimbraDomainName=*alice@example.org*)" in (body["query"])
    )


def test_quick_search_short_text_sends_nothing(client, mocked):
    assert api.quick_search(client, " al ") == ([], True)
    assert mocked.bodies("SearchDirectoryRequest") == []


def test_quick_search_domain_admin_retries_without_domains(client, mocked):
    mocked.on("SearchDirectoryRequest", fault("service.PERM_DENIED", "denied"), status=500)
    mocked.on("SearchDirectoryRequest", directory(account=[{"name": ALICE, "id": "1"}]))
    found, domains_ok = api.quick_search(client, "alice")
    assert not domains_ok and [e.name for e in found] == [ALICE]
    first, second = mocked.bodies("SearchDirectoryRequest")
    assert "domains" in first["types"] and "domains" not in second["types"]
    assert "zimbraDomainName" not in second["query"]
