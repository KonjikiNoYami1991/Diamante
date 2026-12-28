"""Logins and lockouts (M17g): reads from mocked SearchDirectory / GetAccount /
GetSessions, the unlock plan, ending web sessions through delegated access, the
``check lockouts`` monitoring check and the CLI. Not yet verified on a real server."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

import pytest
import responses
from typer.testing import CliRunner

from diamante.core.auth import NS_ACCOUNT, NS_ADMIN
from diamante.core.i18n import t
from diamante.core.soap import SoapClient
from diamante.core.writes import WriteModeDisabled
from diamante.modules import all_modules, load_builtin_modules
from diamante.modules.accounts import api as acc_api
from diamante.modules.accounts import plans as acc_plans
from diamante.modules.accounts.plans import plan_succeeded, run_plan
from diamante.modules.health.checks import Status
from diamante.modules.logins import api, checks, plans
from tests.conftest import HOST, PASSWORD, auth_ok, envelope

ADMIN_URL = f"https://{HOST}:6071/service/admin/soap"
USER_URL = f"https://{HOST}/service/soap"
NOW = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)


def gt(d: datetime) -> str:
    return d.strftime("%Y%m%d%H%M%SZ")


def env(name: str, body: dict) -> dict:
    return envelope(name, body, NS_ADMIN)


def acc(name: str, **attrs) -> dict:
    return {
        "name": name,
        "id": f"id-{name.split('@')[0]}",
        "a": [
            {"n": k, "_content": v}
            for k, vs in attrs.items()
            for v in ([vs] if isinstance(vs, str) else vs)
        ],
    }


@pytest.fixture
def mocked(router):
    router.on("AuthRequest", auth_ok())
    with responses.RequestsMock(assert_all_requests_are_fired=False) as rsps:
        rsps.add_callback(responses.POST, ADMIN_URL, callback=router)
        rsps.add_callback(responses.POST, USER_URL, callback=router)
        yield router


@pytest.fixture
def writable(admin_profile):
    return admin_profile.model_copy(update={"write_mode_enabled": True})


def client(profile) -> SoapClient:
    return SoapClient(profile, lambda: PASSWORD, retry_backoff_s=0)


POLICY = {
    "zimbraPasswordLockoutEnabled": "TRUE",
    "zimbraPasswordLockoutMaxFailures": "5",
    "zimbraPasswordLockoutDuration": "1h",
}
ACCOUNTS = [
    acc(  # locked 10 minutes ago, lockout of 1 hour: still running
        "locked@example.org",
        zimbraAccountStatus="lockout",
        zimbraPasswordLockoutLockedTime=gt(NOW - timedelta(minutes=10)),
        zimbraPasswordLockoutFailureTime=[
            gt(NOW - timedelta(minutes=12)),
            gt(NOW - timedelta(minutes=10)),
        ],
        **POLICY,
    ),
    acc(  # locked 3 hours ago: lockout over
        "over@example.org",
        zimbraAccountStatus="lockout",
        zimbraPasswordLockoutLockedTime=gt(NOW - timedelta(hours=3)),
        **POLICY,
    ),
    acc(
        "failing@example.org",
        zimbraAccountStatus="active",
        zimbraPasswordLockoutFailureTime=gt(NOW - timedelta(minutes=5)),
        zimbraLastLogonTimestamp=gt(NOW - timedelta(days=1)),
        **POLICY,
    ),
    acc(
        "expired@example.org",
        zimbraAccountStatus="active",
        zimbraPasswordModifiedTime=gt(NOW - timedelta(days=100)),
        zimbraPasswordMaxAge="90",
        zimbraLastLogonTimestamp=gt(NOW - timedelta(days=2)),
    ),
    acc(
        "expiring@example.org",
        zimbraAccountStatus="active",
        zimbraPasswordModifiedTime=gt(NOW - timedelta(days=85)),
        zimbraPasswordMaxAge="90",
        zimbraLastLogonTimestamp=gt(NOW - timedelta(days=2)),
    ),
    acc(
        "never@example.org",
        zimbraAccountStatus="active",
        zimbraCreateTimestamp=gt(NOW - timedelta(days=60)),
    ),
    acc(
        "idle@example.org",
        zimbraAccountStatus="active",
        zimbraCreateTimestamp=gt(NOW - timedelta(days=400)),
        zimbraLastLogonTimestamp=gt(NOW - timedelta(days=120)),
    ),
    acc("closed@example.org", zimbraAccountStatus="closed"),
]


# --------------------------------------------------------------------------- parsing
@pytest.mark.parametrize(
    ("raw", "seconds"),
    [
        ("1h", 3600),
        ("30m", 1800),
        ("45s", 45),
        ("45", 45),
        ("2d", 172800),
        ("0", 0),
        ("500ms", 0.5),
    ],
)
def test_parse_duration(raw, seconds):
    assert api.parse_duration(raw) == timedelta(seconds=seconds)


@pytest.mark.parametrize("raw", [None, "", "1w", "abc", "-1h"])
def test_parse_duration_invalid(raw):
    assert api.parse_duration(raw) is None


def test_login_info_lockout_states():
    info = api.LoginInfo.from_attrs("a@example.org", "1", {k: [v] for k, v in {
        "zimbraAccountStatus": "lockout",
        "zimbraPasswordLockoutLockedTime": gt(NOW - timedelta(minutes=10)),
        "zimbraPasswordLockoutDuration": "1h",
    }.items()})  # fmt: skip
    assert info.locked_until == NOW + timedelta(minutes=50)
    assert info.locked_out(NOW) and not info.lockout_over(NOW)
    assert not info.locked_out(NOW + timedelta(hours=1)) and info.lockout_over(
        NOW + timedelta(hours=1)
    )
    forever = api.LoginInfo("b@example.org", status="lockout", lockout_duration=timedelta(0))
    assert forever.locked_until is None and forever.locked_out(NOW + timedelta(days=999))
    assert not api.LoginInfo("c@example.org", status="active").locked_out(NOW)


def test_collect_groups(admin_profile, mocked):
    mocked.on(
        "SearchDirectoryRequest",
        env("SearchDirectoryResponse", {"account": ACCOUNTS, "more": False}),
    )
    report = api.collect(client(admin_profile), domain="example.org")
    body = mocked.bodies("SearchDirectoryRequest")[0]
    assert body["applyCos"] == 1 and body["domain"] == "example.org"
    assert "zimbraPasswordLockoutLockedTime" in body["attrs"]
    names = lambda xs: [a.name for a in xs]  # noqa: E731
    assert names(report.locked()) == ["locked@example.org", "over@example.org"]
    assert names(report.failing()) == ["failing@example.org"]
    assert names(report.expired(NOW)) == ["expired@example.org"]
    assert names(report.expiring(NOW, 14)) == ["expiring@example.org"]
    assert names(report.never(NOW, 30)) == ["never@example.org"]
    assert names(report.inactive(NOW, 90)) == ["idle@example.org"]
    locked = report.locked()[0]
    assert len(locked.failures) == 2 and locked.max_failures == 5 and locked.lockout_enabled


def test_collect_locked_query(admin_profile, mocked):
    mocked.on("SearchDirectoryRequest", env("SearchDirectoryResponse", {"account": ACCOUNTS[:2]}))
    found = api.collect_locked(client(admin_profile))
    assert len(found) == 2
    assert mocked.bodies("SearchDirectoryRequest")[0]["query"] == "(zimbraAccountStatus=lockout)"


def test_login_info_applies_cos(admin_profile, mocked):
    mocked.on("GetAccountRequest", env("GetAccountResponse", {"account": [ACCOUNTS[0]]}))
    info = api.login_info(client(admin_profile), "locked@example.org")
    body = mocked.bodies("GetAccountRequest")[0]
    assert body["applyCos"] == 1 and body["account"]["_content"] == "locked@example.org"
    assert info.status == "lockout" and info.lockout_duration == timedelta(hours=1)


# --------------------------------------------------------------------------- sessions
def test_get_sessions_paged(admin_profile, mocked):
    ms = int((NOW - timedelta(minutes=3)).timestamp() * 1000)
    s1 = {"zid": "z1", "name": "anna@example.org", "sid": "11", "cd": ms - 60000, "ld": ms}
    s2 = {"zid": "z2", "name": "bruno@example.org", "sid": "12", "cd": ms, "ld": ms}
    mocked.on("GetSessionsRequest", env("GetSessionsResponse", {"more": 1, "total": 2, "s": [s1]}))
    mocked.on("GetSessionsRequest", env("GetSessionsResponse", {"more": 0, "total": 2, "s": [s2]}))
    found = api.get_sessions(client(admin_profile), "soap")
    assert [s.account for s in found] == ["anna@example.org", "bruno@example.org"]
    assert found[0].accessed == NOW - timedelta(minutes=3)
    first, second = mocked.bodies("GetSessionsRequest")
    assert first["type"] == "soap" and first["sortBy"] == "accessedDesc" and first["refresh"] == 1
    assert second["offset"] == 1 and "refresh" not in second
    with pytest.raises(ValueError):
        api.get_sessions(client(admin_profile), "pop3")


def test_all_sessions_reports_refused_types(admin_profile, mocked):
    from tests.conftest import fault

    mocked.on_call(
        "GetSessionsRequest",
        lambda body: (
            (500, fault("service.PERM_DENIED", "denied"))
            if body["type"] == "admin"
            else (
                200,
                env(
                    "GetSessionsResponse",
                    {"s": [{"name": "anna@example.org", "sid": body["type"]}]},
                ),
            )
        ),
    )
    found = api.all_sessions(client(admin_profile))
    assert sorted(s.kind for s in found.sessions) == ["imap", "soap"]
    assert list(found.errors) == ["admin"]
    assert [s.kind for s in found.of("ANNA@example.org")] == ["soap", "imap"]


def test_end_sessions_plan_uses_delegated_access(writable, mocked):
    mocked.on(
        "DelegateAuthRequest",
        env(
            "DelegateAuthResponse", {"authToken": [{"_content": "delegated"}], "lifetime": 3600000}
        ),
    )
    mocked.on("EndSessionRequest", envelope("EndSessionResponse", {}, NS_ACCOUNT))
    plan = plans.plan_end_sessions("anna@example.org")
    assert plan.steps[0].change.action == "account.sessions.end"
    assert any("IMAP" in n for n in plan.notes)
    dry = run_plan(None, writable, plan, dry_run=True)
    assert plan_succeeded(dry) and "EndSessionRequest" not in mocked.names()
    results = run_plan(client(writable), writable, plan, dry_run=False)
    assert plan_succeeded(results)
    assert mocked.bodies("DelegateAuthRequest")[0]["account"]["_content"] == "anna@example.org"
    assert mocked.bodies("EndSessionRequest") == [{"_jsns": NS_ACCOUNT, "all": 1}]


def test_end_sessions_needs_write_mode(admin_profile):
    with pytest.raises(WriteModeDisabled):
        run_plan(None, admin_profile, plans.plan_end_sessions("anna@example.org"), dry_run=False)


# --------------------------------------------------------------------------- unlock
def account(**attrs) -> acc_api.Account:
    return acc_api.Account(
        "locked@example.org",
        "id-1",
        {k: v if isinstance(v, list) else [v] for k, v in attrs.items()},
    )


def test_plan_unlock_clears_lockout():
    a = account(
        zimbraAccountStatus="lockout",
        zimbraPasswordLockoutFailureTime=["20261210115000Z", "20261210115100Z"],
        zimbraPasswordLockoutLockedTime="20261210115100Z",
    )
    plan = acc_plans.plan_unlock(a)
    (step,) = plan.steps
    assert step.change.action == "account.unlock"
    assert step.change.details["attrs"] == {
        "zimbraAccountStatus": "active",
        "zimbraPasswordLockoutFailureTime": "",
        "zimbraPasswordLockoutLockedTime": "",
    }
    assert t("plan.unlock.clear", n=2) in step.change.summary
    assert step.rollback.startswith(t("plan.restore", values=""))


def test_plan_unlock_locked_status_only():
    plan = acc_plans.plan_unlock(account(zimbraAccountStatus="locked"))
    assert plan.steps[0].change.details["attrs"] == {"zimbraAccountStatus": "active"}


def test_plan_unlock_nothing_to_do():
    plan = acc_plans.plan_unlock(account(zimbraAccountStatus="active"))
    assert not plan.steps and plan.notes


def test_plan_unlock_runs_modify_account(writable, mocked):
    mocked.on("ModifyAccountRequest", env("ModifyAccountResponse", {"account": [ACCOUNTS[0]]}))
    a = account(zimbraAccountStatus="lockout", zimbraPasswordLockoutLockedTime="20261210115100Z")
    results = run_plan(client(writable), writable, acc_plans.plan_unlock(a), dry_run=False)
    assert plan_succeeded(results)
    body = mocked.bodies("ModifyAccountRequest")[0]
    assert body["id"] == "id-1"
    assert {(x["n"], x["_content"]) for x in body["a"]} == {
        ("zimbraAccountStatus", "active"),
        ("zimbraPasswordLockoutLockedTime", ""),
    }


# --------------------------------------------------------------------------- check
@pytest.mark.usefixtures("english")
def test_check_lockouts_levels(admin_profile, mocked):
    mocked.on("SearchDirectoryRequest", env("SearchDirectoryResponse", {"account": ACCOUNTS[:2]}))
    c = client(admin_profile)
    result = checks.eval_lockouts(c, 1, 10, now=NOW)
    assert result.status is Status.WARNING
    assert (
        "1 account(s) locked out" in result.summary
        and "1 lockout(s) already over" in result.summary
    )
    assert "locked=1;1;10" in result.line()
    assert checks.eval_lockouts(c, 2, 10, now=NOW).status is Status.OK
    assert checks.eval_lockouts(c, 0, 1, now=NOW).status is Status.CRITICAL


@pytest.mark.usefixtures("english")
def test_check_lockouts_runner(admin_profile, user_profile, mocked):
    mocked.on("SearchDirectoryRequest", env("SearchDirectoryResponse", {"account": []}))
    ok = checks.run_lockouts_check(admin_profile, lambda: PASSWORD)
    assert ok.status is Status.OK and ok.summary == "no account locked out by failed logins"
    bad = checks.run_lockouts_check(admin_profile, lambda: PASSWORD, warn=5, crit=1)
    assert bad.status is Status.UNKNOWN
    assert checks.run_lockouts_check(user_profile, lambda: PASSWORD).status is Status.UNKNOWN


def test_thresholds_validation(admin_profile):
    from pydantic import ValidationError

    from diamante.core.profiles import Thresholds

    assert Thresholds().inactive_days == 90 and Thresholds().lockout_warn == 1
    with pytest.raises(ValidationError):
        Thresholds(lockout_warn=5, lockout_crit=1)


# --------------------------------------------------------------------------- CLI
@pytest.fixture
def cli(admin_profile, monkeypatch):
    from diamante.cli import accounts_cmd, logins_cmd

    monkeypatch.setattr(logins_cmd, "_profile", lambda _name: admin_profile)
    monkeypatch.setattr(logins_cmd, "_client", lambda profile: client(profile))
    monkeypatch.setattr(accounts_cmd, "_client", lambda profile: client(profile))
    return CliRunner()


def test_cli_reads(cli, mocked):
    from diamante.cli.main import app

    mocked.on("SearchDirectoryRequest", env("SearchDirectoryResponse", {"account": ACCOUNTS}))
    locked = cli.invoke(app, ["logins", "locked", "-p", "x", "--json"])
    assert locked.exit_code == 0, locked.output
    assert [r["account"] for r in json.loads(locked.output)] == [
        "locked@example.org",
        "over@example.org",
    ]
    expiring = cli.invoke(app, ["logins", "expiring", "-p", "x", "--days", "3650"])
    assert "expired@example.org" in expiring.output and "expiring@example.org" in expiring.output
    inactive = cli.invoke(app, ["logins", "inactive", "-p", "x"])
    assert "never@example.org" in inactive.output and "idle@example.org" in inactive.output
    assert cli.invoke(app, ["logins", "sessions", "-p", "x", "--type", "pop3"]).exit_code == 2


def test_cli_sessions_and_end_dry_run(cli, mocked):
    from diamante.cli.main import app

    s = {"zid": "z1", "name": "anna@example.org", "sid": "11", "cd": 0, "ld": 0}
    mocked.on("GetSessionsRequest", env("GetSessionsResponse", {"s": [s]}))
    listed = cli.invoke(app, ["logins", "sessions", "-p", "x", "--account", "anna@example.org"])
    assert listed.exit_code == 0 and "anna@example.org\tsoap" in listed.output
    dry = cli.invoke(app, ["logins", "end-sessions", "anna@example.org", "-p", "x", "--dry-run"])
    assert dry.exit_code == 0, dry.output
    assert (
        f"{t('logins.session.soap')} 11" in dry.output and "EndSessionRequest" not in mocked.names()
    )


def test_cli_account_unlock_dry_run(cli, admin_profile, mocked, monkeypatch):
    from diamante.cli import accounts_cmd
    from diamante.cli.main import app

    monkeypatch.setattr(accounts_cmd, "_profile", lambda _name: admin_profile)
    mocked.on("GetAccountRequest", env("GetAccountResponse", {"account": [ACCOUNTS[0]]}))
    result = cli.invoke(app, ["account", "unlock", "locked@example.org", "-p", "x", "--dry-run"])
    assert result.exit_code == 0, result.output
    assert t("account.attr.zimbraPasswordLockoutLockedTime") in result.output
    assert "ModifyAccountRequest" not in mocked.names()


def test_module_registered():
    load_builtin_modules()
    info = {m.id: m for m in all_modules()}["logins"]
    assert info.requires_admin and info.writes and info.title_key == "logins.title"
