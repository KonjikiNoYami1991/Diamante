"""Automatic reply, forwarding and send rights (M17d): requests shaped as in the SOAP
reference 4.36.3 (mocked), plans, dry run and write mode."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
import responses

from diamante.core.audit import AuditLog
from diamante.core.auth import NS_ADMIN
from diamante.core.i18n import t
from diamante.core.soap import SoapClient
from diamante.core.writes import WriteModeDisabled
from diamante.modules.accounts import api, plans
from diamante.modules.accounts.plans import plan_succeeded, run_plan
from tests.conftest import HOST, PASSWORD, auth_ok, envelope

ADMIN_URL = f"https://{HOST}:6071/service/admin/soap"
NAME = "user@example.org"


def env(name: str, body: dict) -> dict:
    return envelope(name, body, NS_ADMIN)


@pytest.fixture
def mocked(router):
    router.on("AuthRequest", auth_ok())
    with responses.RequestsMock(assert_all_requests_are_fired=False) as rsps:
        rsps.add_callback(responses.POST, ADMIN_URL, callback=router)
        yield router


@pytest.fixture
def writable(admin_profile):
    return admin_profile.model_copy(update={"write_mode_enabled": True})


def client(profile) -> SoapClient:
    return SoapClient(profile, lambda: PASSWORD, retry_backoff_s=0)


def account(**attrs: list[str]) -> api.Account:
    return api.Account(NAME, "acc-1", {"zimbraMailAlias": ["u@example.org"], **attrs})


def grant(grantee: str, right: str, gtype: str = "usr", deny: int | None = None) -> dict:
    right_node: dict = {"_content": right}
    if deny is not None:
        right_node["deny"] = deny
    return {
        "target": [{"type": "account", "id": "acc-1", "name": NAME}],
        "grantee": [{"type": gtype, "id": "g", "name": grantee}],
        "right": [right_node],
    }


# --------------------------------------------------------------------------- send rights api
def test_send_grants_keeps_only_send_rights(admin_profile, mocked):
    mocked.on(
        "GetGrantsRequest",
        env(
            "GetGrantsResponse",
            {
                "grant": [
                    grant("b@example.org", "sendOnBehalfOf"),
                    grant("a@example.org", "sendAs"),
                    grant("team@example.org", "sendAs", "grp", deny=1),
                    grant("a@example.org", "viewFreeBusy"),
                ]
            },
        ),
    )
    with client(admin_profile) as c:
        grants = api.send_grants(c, NAME)
    assert grants == [
        api.SendGrant("a@example.org", "usr", "sendAs"),
        api.SendGrant("b@example.org", "usr", "sendOnBehalfOf"),
        api.SendGrant("team@example.org", "grp", "sendAs", deny=True),
    ]
    (body,) = mocked.bodies("GetGrantsRequest")
    assert body["target"] == {"type": "account", "by": "name", "_content": NAME}
    assert "grantee" not in body


def test_grant_and_revoke_request_shapes(writable, mocked):
    mocked.on("GrantRightRequest", env("GrantRightResponse", {}))
    mocked.on("RevokeRightRequest", env("RevokeRightResponse", {}))
    with client(writable) as c:
        api.grant_send_right(c, NAME, "a@example.org", "sendAs")
        api.revoke_send_right(c, NAME, "team@example.org", "sendAs", "grp", deny=True)
    (granted,) = mocked.bodies("GrantRightRequest")
    assert granted == {
        "_jsns": NS_ADMIN,
        "target": {"type": "account", "by": "name", "_content": NAME},
        "grantee": {"type": "usr", "by": "name", "_content": "a@example.org"},
        "right": {"_content": "sendAs"},
    }
    (revoked,) = mocked.bodies("RevokeRightRequest")
    assert revoked["grantee"]["type"] == "grp"
    assert revoked["right"] == {"_content": "sendAs", "deny": 1}
    with pytest.raises(ValueError):
        api.grant_send_right(client(writable), NAME, "a@example.org", "adminConsoleRights")


# --------------------------------------------------------------------------- out of office
def test_out_of_office_plan_sends_only_changes_with_utc_dates():
    start = datetime(2026, 12, 20, 8, 0, tzinfo=UTC)
    plan = plans.plan_out_of_office(
        account(),
        plans.OutOfOffice(enabled=True, reply="Away until January.", start=start),
    )
    (step,) = plan.steps
    attrs = step.change.details["attrs"]
    assert attrs == {
        "zimbraPrefOutOfOfficeReplyEnabled": "TRUE",
        "zimbraPrefOutOfOfficeReply": "Away until January.",
        "zimbraPrefOutOfOfficeFromDate": "20261220080000Z",
    }
    assert step.change.action == "account.out_of_office"


def test_out_of_office_plan_turns_off_and_clears_dates():
    current = account(
        zimbraPrefOutOfOfficeReplyEnabled=["TRUE"],
        zimbraPrefOutOfOfficeReply=["Away"],
        zimbraPrefOutOfOfficeUntilDate=["20261231230000Z"],
    )
    plan = plans.plan_out_of_office(current, plans.OutOfOffice(enabled=False, reply="Away"))
    assert plan.steps[0].change.details["attrs"] == {
        "zimbraPrefOutOfOfficeReplyEnabled": "FALSE",
        "zimbraPrefOutOfOfficeUntilDate": "",
    }
    unchanged = plans.plan_out_of_office(account(), plans.OutOfOffice(enabled=False))
    assert not unchanged.steps and unchanged.notes


@pytest.mark.parametrize(
    "ooo",
    [
        plans.OutOfOffice(enabled=True, reply=" "),
        plans.OutOfOffice(enabled=False, external_enabled=True),
        plans.OutOfOffice(
            enabled=True,
            reply="x",
            start=datetime(2026, 12, 2, tzinfo=UTC),
            end=datetime(2026, 12, 1, tzinfo=UTC),
        ),
    ],
)
def test_out_of_office_plan_refuses_incomplete_input(ooo):
    with pytest.raises(ValueError):
        plans.plan_out_of_office(account(), ooo)


def test_to_gentime_converts_local_time_to_utc():
    local = datetime(2026, 7, 1, 12, 0).astimezone()
    assert plans.to_gentime(local) == local.astimezone(UTC).strftime("%Y%m%d%H%M%SZ")


# --------------------------------------------------------------------------- forwarding
def test_forwarding_plan():
    plan = plans.plan_forwarding(
        account(),
        ["a@example.org", "b@example.org"],
        keep_copy=False,
        hidden=["archive@example.org"],
    )
    assert plan.steps[0].change.details["attrs"] == {
        "zimbraPrefMailForwardingAddress": "a@example.org,b@example.org",
        "zimbraPrefMailLocalDeliveryDisabled": "TRUE",
        "zimbraMailForwardingAddress": ["archive@example.org"],
    }
    current = account(zimbraPrefMailForwardingAddress=["a@example.org"])
    off = plans.plan_forwarding(current, [], keep_copy=True, hidden=[])
    assert off.steps[0].change.details["attrs"] == {"zimbraPrefMailForwardingAddress": ""}
    assert not plans.plan_forwarding(account(), [], keep_copy=True, hidden=[]).steps


@pytest.mark.parametrize(
    ("forward", "keep", "hidden"),
    [
        (["u@example.org"], True, []),  # its own alias
        ([], False, []),  # mail would be lost
        (["not an address"], True, []),
        ([], True, ["bad"]),
    ],
)
def test_forwarding_plan_refuses(forward, keep, hidden):
    with pytest.raises(ValueError):
        plans.plan_forwarding(account(), forward, keep_copy=keep, hidden=hidden)


# --------------------------------------------------------------------------- send rights plans
def test_send_rights_plan_grants_only_what_is_missing():
    current = [api.SendGrant("a@example.org", "usr", "sendAs")]
    plan = plans.plan_send_rights(
        account(), current, grant_to="A@example.org", rights=("sendAs", "sendOnBehalfOf")
    )
    (step,) = plan.steps
    assert step.change.action == "account.send_right.grant"
    assert step.change.details["right"] == "sendOnBehalfOf"
    assert (
        t("plan.right.held", grantee="A@example.org", right=t("account.rights.sendAs"))
        in plan.notes
    )


def test_send_rights_plan_revokes_and_refuses_bad_input():
    held = api.SendGrant("team@example.org", "grp", "sendAs", deny=True)
    gone = api.SendGrant("old@example.org", "usr", "sendAs")
    plan = plans.plan_send_rights(account(), [held], revoke=(held, gone))
    (step,) = plan.steps
    assert step.change.details == {
        "grantee": "team@example.org",
        "grantee_type": "grp",
        "right": "sendAs",
        "deny": True,
    }
    assert any("old@example.org" in n for n in plan.notes)
    with pytest.raises(ValueError):
        plans.plan_send_rights(account(), [], grant_to="u@example.org", rights=("sendAs",))
    with pytest.raises(ValueError):
        plans.plan_send_rights(account(), [], grant_to="a@example.org", rights=())


def test_send_rights_plan_dry_run_and_write_mode(admin_profile, writable, mocked, tmp_path):
    plan = plans.plan_send_rights(
        account(), [], grant_to="a@example.org", rights=("sendOnBehalfOf",)
    )
    audit = AuditLog(tmp_path / "a.jsonl")
    (result,) = run_plan(None, writable, plan, dry_run=True, audit=audit)
    assert result.result == "dry-run" and not mocked.bodies("GrantRightRequest")
    (entry,) = audit.entries()
    assert entry["action"] == "account.send_right.grant" and entry["dry_run"]
    with pytest.raises(WriteModeDisabled):
        run_plan(client(admin_profile), admin_profile, plan, dry_run=False)
    mocked.on("GrantRightRequest", env("GrantRightResponse", {}))
    assert plan_succeeded(run_plan(client(writable), writable, plan, dry_run=False, audit=audit))
    assert mocked.bodies("GrantRightRequest")[0]["right"] == {"_content": "sendOnBehalfOf"}
