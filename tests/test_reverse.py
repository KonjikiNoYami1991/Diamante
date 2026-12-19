"""Reverse searches from a person: access, send, forward, appear (mocked server)."""

from __future__ import annotations

import json
import threading

import pytest
import responses
from typer.testing import CliRunner

from diamante.cli.main import app
from diamante.core import secrets
from diamante.core.auth import NS_ADMIN
from diamante.core.i18n import t
from diamante.core.profiles import ProfileStore
from diamante.core.soap import SoapClient
from diamante.modules.audit_reports.model import RunControl
from diamante.modules.reverse import api
from tests.conftest import HOST, PASSWORD, auth_ok, envelope, fault

ADMIN_URL = f"https://{HOST}:6071/service/admin/soap"
ALICE = "alice@example.org"
ALIAS = "a.smith@example.org"
BOB = "bob@example.org"
CAROL = "carol@example.org"
STAFF = "staff@example.org"
IT = "it@example.org"
ROOM = "room1@example.org"
runner = CliRunner()


def env(name: str, body: dict) -> dict:
    return envelope(name, body, NS_ADMIN)


def attrs(**values: list[str]) -> list[dict]:
    return [{"n": n, "_content": v} for n, vs in values.items() for v in vs]


def account_reply() -> dict:
    return env(
        "GetAccountResponse",
        {"account": [{"name": ALICE, "id": "1", "a": attrs(zimbraMailAlias=[ALIAS])}]},
    )


def membership_reply() -> dict:
    return env(
        "GetAccountMembershipResponse",
        {"dl": [{"name": STAFF, "id": "s"}, {"name": IT, "id": "i", "via": STAFF}]},
    )


def grants_reply(*items: tuple[str, str, str, str, str, bool]) -> dict:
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


def shares_reply(owner: str, *items: tuple[str, str, str, str]) -> dict:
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


def search_reply(element: str, *items: tuple[str, dict]) -> dict:
    return env(
        "SearchDirectoryResponse",
        {element: [{"name": n, "id": n, "a": attrs(**a)} for n, a in items], "more": False},
    )


@pytest.fixture
def mocked(router):
    router.on("AuthRequest", auth_ok())
    router.on("GetAccountRequest", account_reply())
    router.on("GetAccountMembershipRequest", membership_reply())
    with responses.RequestsMock(assert_all_requests_are_fired=False) as rsps:
        rsps.add_callback(responses.POST, ADMIN_URL, callback=router)
        yield router


@pytest.fixture
def client(admin_profile, mocked):
    c = SoapClient(admin_profile, lambda: PASSWORD, retry_backoff_s=0)
    c.login()
    return c


def directory(body: dict) -> tuple[int, dict]:
    """SearchDirectory: mailboxes of the domain, forwarding and resource contacts."""
    query = body.get("query", "")
    if "zimbraPrefMailForwardingAddress" in query:
        return 200, env(
            "SearchDirectoryResponse",
            {
                "account": [
                    {
                        "name": BOB,
                        "id": "b",
                        "a": attrs(zimbraPrefMailForwardingAddress=[f"x@example.net, {ALIAS}"]),
                    },
                    {
                        # matched by the wildcard, but forwards to someone else
                        "name": CAROL,
                        "id": "c",
                        "a": attrs(zimbraPrefMailForwardingAddress=[f"not{ALICE}"]),
                    },
                ],
                "calresource": [
                    {"name": ROOM, "id": "r", "a": attrs(zimbraMailForwardingAddress=[ALICE])}
                ],
                "more": False,
            },
        )
    if "zimbraCalResContactEmail" in query:
        return 200, search_reply("calresource", (ROOM, {"zimbraCalResContactEmail": [ALICE]}))
    return 200, search_reply("account", (ALICE, {}), (BOB, {}), (CAROL, {}))


def shares_by_owner(body: dict) -> tuple[int, dict]:
    owner = body["owner"]["_content"]
    if owner == BOB:
        return 200, shares_reply(
            BOB,
            ("/Calendar", "r", "usr", ALIAS),  # to an alias of Alice
            ("/Contacts", "rw", "grp", IT),  # to a list Alice is in (nested)
            ("/Notes", "r", "usr", CAROL),  # not for Alice
        )
    return 500, fault("service.PERM_DENIED", "denied")


# --------------------------------------------------------------------------- api
def test_person_has_aliases_and_groups(client):
    me = api.person(client, ALICE)
    assert me.addresses == [ALICE, ALIAS]
    assert me.groups == {STAFF: "", IT: STAFF}
    assert me.is_me("A.Smith@Example.org") and me.domain == "example.org"


def test_grants_access_and_send(client, mocked):
    mocked.on(
        "GetGrantsRequest",
        grants_reply(
            ("account", BOB, "usr", ALICE, "sendAs", False),
            ("dl", STAFF, "grp", STAFF, "sendToDistList", False),
            ("account", CAROL, "usr", ALICE, "sendOnBehalfOf", True),
        ),
    )
    result = api.reverse(client, ALICE, ("access", "send"), walk_shares=False)
    body = mocked.bodies("GetGrantsRequest")[0]
    assert body["grantee"] == {"type": "usr", "by": "name", "all": 1, "_content": ALICE}
    access = result.of("access")
    assert [(x.obj, x.detail, x.via, x.obj_type) for x in access] == [
        (BOB, "sendAs", "", "account"),
        (STAFF, "sendToDistList", STAFF, "dl"),
        (CAROL, "sendOnBehalfOf", "", "account"),
    ]
    send = result.of("send")
    assert [(x.obj, x.deny) for x in send] == [(BOB, False), (CAROL, True)]
    assert not result.walked and "GetShareInfoRequest" not in mocked.names()


def test_send_only_leaves_access_out(client, mocked):
    mocked.on("GetGrantsRequest", grants_reply(("account", BOB, "usr", ALICE, "sendAs", False)))
    result = api.reverse(client, ALICE, ("send",))
    assert [x.search for x in result.links] == ["send"]
    assert "GetShareInfoRequest" not in mocked.names()


def test_shares_walk_domain_mailboxes(client, mocked):
    mocked.on("GetGrantsRequest", grants_reply())
    mocked.on_call("SearchDirectoryRequest", directory)
    mocked.on_call("GetShareInfoRequest", shares_by_owner)
    steps = []
    control = RunControl(progress=lambda d, n, i: steps.append((d, n, i)))
    result = api.reverse(client, ALICE, ("access",), control=control)
    walk = mocked.bodies("SearchDirectoryRequest")[0]
    assert walk["domain"] == "example.org" and walk["types"] == "accounts"
    owners = [b["owner"]["_content"] for b in mocked.bodies("GetShareInfoRequest")]
    assert owners == [BOB, CAROL]  # never Alice herself
    found = [(x.obj, x.where, x.detail, x.via) for x in result.of("access")]
    assert found == [(BOB, "/Calendar", "r", ""), (BOB, "/Contacts", "rw", IT)]
    assert result.walked and result.mailboxes_walked == 2
    assert result.mailboxes_failed == [CAROL]
    assert steps[0] == (0, 2, BOB) and steps[-1] == (2, 2, "")


def test_shares_every_domain_and_everyone(client, mocked):
    mocked.on("GetGrantsRequest", grants_reply())
    mocked.on("SearchDirectoryRequest", search_reply("account", (BOB, {})))
    mocked.on(
        "GetShareInfoRequest",
        shares_reply(
            BOB,
            ("/Public", "r", "pub", ""),
            ("/All", "r", "all", ""),
            ("/Dom", "r", "dom", "example.org"),
            ("/Other", "r", "dom", "example.net"),
        ),
    )
    result = api.reverse(client, ALICE, ("access",), all_domains=True)
    assert "domain" not in mocked.bodies("SearchDirectoryRequest")[0]
    assert [x.where for x in result.of("access")] == ["/Public", "/All", "/Dom"]
    assert result.all_domains


def test_stop_keeps_shares_found(client, mocked):
    mocked.on("GetGrantsRequest", grants_reply(("account", BOB, "usr", ALICE, "sendAs", False)))
    mocked.on_call("SearchDirectoryRequest", directory)
    mocked.on_call("GetShareInfoRequest", shares_by_owner)
    control = RunControl()

    def stop_after_bob(done: int, total: int, item: str) -> None:
        if done == 0:  # Stop pressed while Bob's mailbox is read
            control.cancel_event.set()

    control.progress = stop_after_bob
    result = api.reverse(client, ALICE, ("access",), control=control)
    assert result.stopped and result.mailboxes_walked == 1
    assert [x.kind for x in result.of("access")] == ["grant", "share", "share"]


def test_forwarding_visible_and_hidden(client, mocked):
    mocked.on_call("SearchDirectoryRequest", directory)
    result = api.reverse(client, ALICE, ("forward",))
    body = mocked.bodies("SearchDirectoryRequest")[0]
    assert body["types"] == "accounts,resources"
    assert f"(zimbraPrefMailForwardingAddress=*{ALIAS}*)" in body["query"]
    assert f"(zimbraMailForwardingAddress={ALICE})" in body["query"]
    found = [(x.obj, x.kind, x.detail, x.obj_type) for x in result.links]
    assert found == [
        (BOB, "forward", ALIAS, "account"),
        (ROOM, "forward-hidden", ALICE, "resource"),
    ]


def test_forward_query_escapes_user_text(client, mocked):
    mocked.on(
        "GetAccountRequest",
        env("GetAccountResponse", {"account": [{"name": "o(x)@example.org", "id": "1"}]}),
    )
    mocked.script["GetAccountRequest"] = mocked.script["GetAccountRequest"][1:]
    mocked.on("SearchDirectoryRequest", search_reply("account"))
    api.reverse(client, "o(x)@example.org", ("forward",))
    query = mocked.bodies("SearchDirectoryRequest")[0]["query"]
    assert "o\\28x\\29@example.org" in query


def test_appear_lists_aliases_owner_contact(client, mocked):
    mocked.on(
        "GetAllDistributionListsRequest",
        env(
            "GetAllDistributionListsResponse",
            {
                "dl": [
                    {"name": STAFF, "id": "s", "owners": [{"owner": [{"name": ALIAS}]}]},
                    {"name": IT, "id": "i", "owners": [{"owner": [{"name": BOB}]}]},
                ]
            },
        ),
    )
    mocked.on_call("SearchDirectoryRequest", directory)
    result = api.reverse(client, ALICE, ("appear",))
    found = {(x.kind, x.obj, x.via) for x in result.links}
    assert found == {
        ("member", STAFF, ""),
        ("member", IT, STAFF),
        ("alias", ALIAS, ""),
        ("owner", STAFF, ""),
        ("contact", ROOM, ""),
    }
    body = mocked.bodies("SearchDirectoryRequest")[0]
    assert body["types"] == "resources"
    assert "(zimbraCalResContactEmail=alice@example.org)" in body["query"]


def test_unknown_search_and_bad_address(client):
    with pytest.raises(ValueError):
        api.reverse(client, ALICE, ("mail",))
    with pytest.raises(ValueError):
        api.reverse(client, "not an address", ("appear",))


def test_run_control_from_another_thread(client, mocked):
    """Stop is pressed in the GUI thread while the walk runs in a worker."""
    mocked.on("GetGrantsRequest", grants_reply())
    mocked.on_call("SearchDirectoryRequest", directory)
    mocked.on_call("GetShareInfoRequest", shares_by_owner)
    control = RunControl()
    stopper = threading.Thread(target=control.cancel)
    stopper.start()
    stopper.join()
    result = api.reverse(client, ALICE, ("access",), control=control)
    assert result.stopped and result.mailboxes_walked == 0


# --------------------------------------------------------------------------- CLI
def _save(profile) -> None:
    ProfileStore().add(profile)
    secrets.set_password(profile.id, PASSWORD)


def test_cli_reverse_json_and_text(admin_profile, mocked):
    _save(admin_profile)
    mocked.on("GetGrantsRequest", grants_reply(("account", BOB, "usr", ALICE, "sendAs", False)))
    mocked.on_call("SearchDirectoryRequest", directory)
    mocked.on_call("GetShareInfoRequest", shares_by_owner)
    mocked.on("GetAllDistributionListsRequest", env("GetAllDistributionListsResponse", {}))
    result = runner.invoke(app, ["reverse", "all", ALICE, "-p", admin_profile.name, "--json"])
    assert result.exit_code == 0, result.output
    data = json.loads(result.output)
    assert data["person"]["name"] == ALICE and data["shares_walked"]
    assert {x["search"] for x in data["links"]} == set(api.SEARCHES)
    assert data["mailboxes_failed"] == [CAROL]
    text = runner.invoke(app, ["reverse", "send", ALICE, "-p", admin_profile.name])
    assert text.exit_code == 0, text.output
    assert BOB in text.output and t("account.rights.sendAs") in text.output
    no_walk = runner.invoke(
        app, ["reverse", "access", ALICE, "-p", admin_profile.name, "--no-shares", "--json"]
    )
    assert json.loads(no_walk.output)["shares_walked"] is False


def test_cli_reverse_bad_address(admin_profile, mocked):
    _save(admin_profile)
    result = runner.invoke(app, ["reverse", "appear", "nobody", "-p", admin_profile.name])
    assert result.exit_code == 2


def test_reverse_person_and_add_shares(client, mocked):
    """The account card passes the person it already read, and asks for shares later."""
    mocked.on("GetGrantsRequest", grants_reply(("account", BOB, "usr", ALICE, "sendAs", False)))
    mocked.on_call("SearchDirectoryRequest", directory)
    mocked.on_call("GetShareInfoRequest", shares_by_owner)
    mocked.on("GetAllDistributionListsRequest", env("GetAllDistributionListsResponse", {}))
    me = api.Person(ALICE, [ALIAS], {STAFF: "", IT: STAFF})
    first = api.reverse_person(client, me, walk_shares=False)
    assert "GetAccountRequest" not in mocked.names()  # the person is not read again
    assert not first.walked and all(x.kind != "share" for x in first.links)
    second = api.add_shares(client, first, all_domains=True)
    assert second.walked and second.all_domains and second.mailboxes_failed == [CAROL]
    assert [x.where for x in second.links if x.kind == "share"] == ["/Calendar", "/Contacts"]
    assert len(second.links) == len(first.links) + 2 and not first.walked
    again = api.add_shares(client, second)  # earlier shares are replaced, not doubled
    assert len([x for x in again.links if x.kind == "share"]) == 2
