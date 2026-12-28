"""Role detection (diamante.core.role): responses shaped from the SOAP API reference
4.36.3 pages of AuthRequest, GetAccountRequest and GetAllEffectiveRightsRequest."""

from __future__ import annotations

import json

import pytest
import responses
from typer.testing import CliRunner

from diamante.core import secrets
from diamante.core.connection import check_connection
from diamante.core.profiles import ProfileStore
from diamante.core.role import Role, detect_role, parse_effective_rights, role_summary
from tests.conftest import ADMIN_USER, HOST, PASSWORD, SoapRouter, auth_ok, envelope, fault

ADMIN_URL = f"https://{HOST}:6071/service/admin/soap"
USER_URL = f"https://{HOST}/service/soap"
NS = "urn:zimbraAdmin"


def account(is_admin: str | None, delegated: str | None):
    attrs = []
    if is_admin is not None:
        attrs.append({"n": "zimbraIsAdminAccount", "_content": is_admin})
    if delegated is not None:
        attrs.append({"n": "zimbraIsDelegatedAdminAccount", "_content": delegated})
    return envelope(
        "GetAccountResponse",
        {"account": [{"name": ADMIN_USER, "id": "a-1", "a": attrs}]},
        NS,
    )


RIGHTS = envelope(
    "GetAllEffectiveRightsResponse",
    {
        "grantee": {"type": "usr", "id": "a-1", "name": ADMIN_USER},
        "target": [
            {
                "type": "account",
                "inDomains": [
                    {
                        "domain": [{"name": "Sales.example.org"}, {"name": "hr.example.org"}],
                        "rights": {
                            "right": [{"n": "getAccount"}, {"n": "setAccountPassword"}],
                            "setAttrs": {"all": "1"},
                            "getAttrs": {"all": "1"},
                        },
                    }
                ],
            },
            {
                "type": "dl",
                "entries": [
                    {
                        "entry": [{"name": "staff@example.org"}],
                        "rights": {"right": [{"n": "addDistributionListMember"}]},
                    }
                ],
            },
            {
                "type": "domain",
                "entries": [
                    {
                        "entry": [{"name": "sales.example.org"}],
                        "rights": {"right": [{"n": "listDomain"}]},
                    }
                ],
            },
            {
                "type": "server",
                "all": {"right": [], "setAttrs": {}, "getAttrs": {}},
            },
        ],
    },
    NS,
)


def mount(admin: SoapRouter, user: SoapRouter | None = None) -> None:
    responses.add_callback(responses.POST, ADMIN_URL, callback=admin)
    if user is not None:
        responses.add_callback(responses.POST, USER_URL, callback=user)


@responses.activate
def test_global_admin(admin_profile):
    admin = SoapRouter().on("AuthRequest", auth_ok()).on("GetAccountRequest", account("TRUE", None))
    mount(admin)
    found = detect_role(admin_profile, lambda: PASSWORD)
    assert found.ok and found.role is Role.GLOBAL
    assert admin.names() == ["AuthRequest", "GetAccountRequest"]
    body = admin.bodies("GetAccountRequest")[0]
    assert body["account"] == {"by": "name", "_content": ADMIN_USER}
    assert body["attrs"] == "zimbraIsAdminAccount,zimbraIsDelegatedAdminAccount"


@responses.activate
def test_delegated_admin_reads_its_rights(admin_profile):
    admin = (
        SoapRouter()
        .on("AuthRequest", auth_ok())
        .on("GetAccountRequest", account("FALSE", "TRUE"))
        .on("GetAllEffectiveRightsRequest", RIGHTS)
    )
    mount(admin)
    found = detect_role(admin_profile, lambda: PASSWORD)
    assert found.ok and found.role is Role.DELEGATED and found.rights_known
    assert admin.bodies("GetAllEffectiveRightsRequest")[0]["grantee"] == {
        "type": "usr",
        "by": "name",
        "_content": ADMIN_USER,
    }
    assert found.domains == ("hr.example.org", "sales.example.org")
    assert found.global_targets == ()  # an empty "all" grants nothing
    data = found.to_dict()
    assert data["role"] == "delegated" and json.dumps(data)
    assert PASSWORD not in json.dumps(data)


@responses.activate
def test_delegated_admin_that_cannot_read_itself(admin_profile):
    admin = (
        SoapRouter()
        .on("AuthRequest", auth_ok())
        .on("GetAccountRequest", fault("service.PERM_DENIED", "permission denied"), status=500)
        .on("GetAllEffectiveRightsRequest", fault("service.PERM_DENIED", "no"), status=500)
    )
    mount(admin)
    found = detect_role(admin_profile, lambda: PASSWORD)
    assert found.ok and found.role is Role.DELEGATED
    assert not found.rights_known and found.rights_error
    assert any("GetAccount" in note for note in found.notes)


@pytest.mark.usefixtures("english")
@responses.activate
def test_plain_user_falls_back_to_the_user_login(admin_profile):
    admin = SoapRouter().on(
        "AuthRequest", fault("service.PERM_DENIED", "not an admin account"), status=500
    )
    user = SoapRouter().on("AuthRequest", auth_ok(ns="urn:zimbraAccount"))
    mount(admin, user)
    found = detect_role(admin_profile, lambda: PASSWORD)
    assert found.ok and found.role is Role.USER and not found.role.is_admin
    assert user.bodies("AuthRequest")[0]["_jsns"] == "urn:zimbraAccount"
    assert found.notes[0] == "admin login: not an admin account"


@responses.activate
def test_wrong_password_is_reported(admin_profile):
    admin = SoapRouter().on("AuthRequest", fault("account.AUTH_FAILED", "bad"), status=500)
    user = SoapRouter().on("AuthRequest", fault("account.AUTH_FAILED", "bad"), status=500)
    mount(admin, user)
    found = detect_role(admin_profile, lambda: PASSWORD)
    assert not found.ok and found.role is None and found.error_kind == "auth"


@responses.activate
def test_two_factor_stops_at_the_admin_login(admin_profile):
    admin = SoapRouter().on("AuthRequest", fault("account.TWO_FACTOR_AUTH_REQUIRED"), status=500)
    user = SoapRouter()
    mount(admin, user)
    found = detect_role(admin_profile, lambda: PASSWORD)
    assert found.error_kind == "2fa" and user.seen == []


def test_parse_rights_keeps_only_targets_with_rights():
    targets = parse_effective_rights(RIGHTS["Body"]["GetAllEffectiveRightsResponse"])
    assert [t.type for t in targets] == ["account", "dl", "domain"]
    account_t = targets[0]
    assert account_t.rights == 2 and account_t.domains == ("hr.example.org", "sales.example.org")
    assert targets[1].entries == ("staff@example.org",)
    every = parse_effective_rights(
        {"target": {"type": "server", "all": {"right": [{"n": "getServer"}]}}}
    )
    assert every[0].on_all == 1 and every[0].rights == 1
    assert parse_effective_rights({}) == ()


@responses.activate
def test_connection_with_role_uses_the_user_login_for_a_user(admin_profile):
    admin = SoapRouter().on("AuthRequest", fault("service.PERM_DENIED", "no"), status=500)
    user = (
        SoapRouter()
        .on("AuthRequest", auth_ok(ns="urn:zimbraAccount"))
        .on(
            "GetVersionInfoRequest",
            envelope(
                "GetVersionInfoResponse", {"info": [{"version": "26.9.0"}]}, "urn:zimbraAccount"
            ),
        )
    )
    mount(admin, user)
    report = check_connection(admin_profile, lambda: PASSWORD, with_role=True)
    assert report.ok and report.mode == "user" and report.version == "26.9.0"
    assert report.role is not None and report.role.role is Role.USER


def test_profile_follows_the_role(admin_profile):
    user = admin_profile.with_role("user", ["x.example.org"])
    assert not user.use_admin and user.detected_role == "user" and user.role_domains == []
    assert user.role_checked_at
    delegated = admin_profile.with_role("delegated", ["B.example.org", "a.example.org"])
    assert delegated.use_admin and delegated.role_domains == ["a.example.org", "b.example.org"]
    assert "a.example.org" in role_summary("delegated", None, delegated.role_domains)


@responses.activate
def test_cli_whoami_saves_the_role(config_dir, admin_profile):
    from diamante.cli.main import app

    ProfileStore().add(admin_profile)
    secrets.set_password(admin_profile.id, PASSWORD)
    admin = (
        SoapRouter()
        .on("AuthRequest", auth_ok())
        .on("GetAccountRequest", account("FALSE", "TRUE"))
        .on("GetAllEffectiveRightsRequest", RIGHTS)
    )
    mount(admin)
    result = CliRunner().invoke(app, ["whoami", "--profile", admin_profile.name, "--json"])
    assert result.exit_code == 0, result.output
    data = json.loads(result.output)
    assert data["role"] == "delegated" and "sales.example.org" in data["domains"]
    assert PASSWORD not in result.output
    saved = ProfileStore().get(admin_profile.name)
    assert saved.detected_role == "delegated" and saved.role_domains
    text = CliRunner().invoke(app, ["whoami", "--profile", admin_profile.name])
    assert text.exit_code == 0 and "account:" in text.output
