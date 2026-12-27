"""Administrators: the list from a mocked GetAllAdminAccounts and the plans that give or
take away global administration (ModifyAccount). Not yet verified on a real server."""

from __future__ import annotations

import pytest
import responses

from diamante.core.auth import NS_ADMIN
from diamante.core.soap import SoapClient
from diamante.modules import all_modules, load_builtin_modules
from diamante.modules.admins import api, plans
from tests.conftest import HOST, PASSWORD, auth_ok, envelope

ADMIN_URL = f"https://{HOST}:6071/service/admin/soap"


def env(name: str, body: dict) -> dict:
    return envelope(name, body, NS_ADMIN)


def account(name: str, account_id: str, **attrs: str) -> dict:
    return {
        "name": name,
        "id": account_id,
        "a": [{"n": k, "_content": v} for k, v in attrs.items()],
    }


ADMINS = [
    account(
        "helpdesk@example.org",
        "a3",
        zimbraIsDelegatedAdminAccount="TRUE",
        zimbraAccountStatus="locked",
    ),
    account(
        "root@example.org",
        "a1",
        zimbraIsAdminAccount="TRUE",
        displayName="Root",
        zimbraAccountStatus="active",
        zimbraLastLogonTimestamp="20261220101500Z",
    ),
    account("second@example.org", "a2", zimbraIsAdminAccount="TRUE"),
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
    info = next(m for m in all_modules() if m.id == "admins")
    assert info.writes and info.requires_admin


def test_list_admins(admin_profile, mocked):
    mocked.on("GetAllAdminAccountsRequest", env("GetAllAdminAccountsResponse", {"account": ADMINS}))
    found = api.list_admins(client(admin_profile))
    assert mocked.bodies("GetAllAdminAccountsRequest")[0] == {"_jsns": NS_ADMIN, "applyCos": 0}
    assert [a.name for a in found] == [  # global administrators first
        "root@example.org",
        "second@example.org",
        "helpdesk@example.org",
    ]
    root, _second, helpdesk = found
    assert root.is_global and root.display == "Root" and root.last_logon.year == 2026
    assert helpdesk.is_delegated and not helpdesk.is_global and helpdesk.status == "locked"


def test_grant_and_revoke_plans(admin_profile, mocked, tmp_path):
    from diamante.core.audit import AuditLog
    from diamante.modules.accounts import plans as account_plans

    root = api.Admin("root@example.org", "a1", is_global=True)
    second = api.Admin("second@example.org", "a2", is_global=True)
    helpdesk = api.Admin("helpdesk@example.org", "a3", is_delegated=True)
    everyone = [root, second, helpdesk]
    assert plans.plan_grant(root.name, root.id, everyone).steps == []  # already one
    assert plans.plan_revoke(helpdesk, everyone, "root@example.org").steps == []
    assert plans.plan_revoke(root, everyone, "Root@Example.org").steps == []  # yourself
    assert plans.plan_revoke(second, [second, helpdesk], "x@example.org").steps == []  # the last
    grant = plans.plan_grant("jane@example.org", "a9", everyone)
    revoke = plans.plan_revoke(second, everyone, "root@example.org")
    writable = admin_profile.model_copy(update={"write_mode_enabled": True})
    for _ in range(2):
        mocked.on("ModifyAccountRequest", env("ModifyAccountResponse", {}))
    audit = AuditLog(tmp_path / "a.jsonl")
    c = client(writable)
    for p in (grant, revoke):
        assert account_plans.plan_succeeded(
            account_plans.run_plan(c, writable, p, dry_run=False, audit=audit)
        )
    assert mocked.bodies("ModifyAccountRequest") == [
        {"_jsns": NS_ADMIN, "id": "a9", "a": [{"n": "zimbraIsAdminAccount", "_content": "TRUE"}]},
        {"_jsns": NS_ADMIN, "id": "a2", "a": [{"n": "zimbraIsAdminAccount", "_content": "FALSE"}]},
    ]
    assert [e["action"] for e in audit.entries()] == ["admin.grant", "admin.revoke"]
