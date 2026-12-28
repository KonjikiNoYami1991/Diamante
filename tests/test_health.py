"""Health module: request shapes, parsing, thresholds, Nagios output, CLI exit codes."""

from __future__ import annotations

import json

import pytest
import responses
from typer.testing import CliRunner

from diamante.cli.main import app
from diamante.core import secrets
from diamante.core.auth import NS_ADMIN
from diamante.core.profiles import ProfileStore, Thresholds
from diamante.core.soap import SoapClient
from diamante.modules import all_modules, enabled_for, load_builtin_modules
from diamante.modules.health import api
from diamante.modules.health.checks import (
    Perf,
    Status,
    eval_quota,
    run_check,
    run_dashboard,
    thresholds_for,
)
from tests.conftest import HOST, PASSWORD, auth_ok, envelope, fault

ADMIN_URL = f"https://{HOST}:6071/service/admin/soap"
MTA1 = "mta1.example.org"
MTA2 = "mta2.example.org"
GB = 1024**3
MB = 1_000_000  # exact percentages in thresholds tests
runner = CliRunner()


def env(name: str, body: dict) -> dict:
    return envelope(name, body, NS_ADMIN)


def services_env(*items: tuple[str, str, object]) -> dict:
    return env(
        "GetServiceStatusResponse",
        {
            "timezone": [{"id": "Europe/Rome", "displayName": "CET"}],
            "status": [
                {"server": s, "service": n, "t": 1764835200, "_content": v} for s, n, v in items
            ],
        },
    )


def servers_env(*names: str) -> dict:
    return env(
        "GetAllServersResponse", {"server": [{"name": n, "id": f"id-{n}", "a": []} for n in names]}
    )


def queue_handler(counts: dict[str, dict[str, int] | None]):
    def handler(body: dict) -> tuple[int, dict]:
        name = body["server"]["name"]
        queues = counts[name]
        if queues is None:
            return 500, fault("service.FAILURE", "cannot count queue")
        return 200, env(
            "GetMailQueueInfoResponse",
            {
                "server": [
                    {"name": name, "queue": [{"name": q, "n": str(n)} for q, n in queues.items()]}
                ]
            },
        )

    return handler


def quota_env(accounts: list[tuple[str, int, int]], more: bool = False, total: int | None = None):
    return env(
        "GetQuotaUsageResponse",
        {
            "more": more,
            "searchTotal": total if total is not None else len(accounts),
            "account": [
                {"name": n, "id": f"id-{n}", "used": u, "limit": lim} for n, u, lim in accounts
            ],
        },
    )


@pytest.fixture
def mocked(router):
    router.on("AuthRequest", auth_ok())
    with responses.RequestsMock(assert_all_requests_are_fired=False) as rsps:
        rsps.add_callback(responses.POST, ADMIN_URL, callback=router)
        yield router


def client(profile) -> SoapClient:
    return SoapClient(profile, lambda: PASSWORD, retry_backoff_s=0)


# --------------------------------------------------------------------------- api
def test_service_status_parsing(admin_profile, mocked):
    mocked.on(
        "GetServiceStatusRequest",
        services_env((MTA1, "mta", 1), (MTA1, "antivirus", "0"), (MTA2, "proxy", True)),
    )
    statuses = api.service_status(client(admin_profile))
    assert [(s.service, s.running) for s in statuses] == [
        ("mta", True),
        ("antivirus", False),
        ("proxy", True),
    ]
    assert statuses[0].t == 1764835200
    assert mocked.bodies("GetServiceStatusRequest") == [{"_jsns": NS_ADMIN}]


def test_queue_requests_go_to_every_mta_in_parallel(admin_profile, mocked):
    mocked.on("GetAllServersRequest", servers_env(MTA2, MTA1))
    mocked.on_call(
        "GetMailQueueInfoRequest",
        queue_handler({MTA1: {"deferred": 3, "active": 1}, MTA2: {"deferred": 0}}),
    )
    c = client(admin_profile)
    infos = api.mail_queues_parallel(c, api.server_names(c, "mta"))
    assert {i.server: i.total for i in infos} == {MTA1: 4, MTA2: 0}
    assert mocked.bodies("GetAllServersRequest") == [{"_jsns": NS_ADMIN, "service": "mta"}]
    assert sorted(b["server"]["name"] for b in mocked.bodies("GetMailQueueInfoRequest")) == [
        MTA1,
        MTA2,
    ]
    assert mocked.names().count("AuthRequest") == 1  # forks reuse the token


def test_quota_request_shape_and_paging_stops_below_threshold(admin_profile, mocked):
    mocked.on(
        "GetQuotaUsageRequest",
        quota_env(
            [("a@example.org", 96 * GB // 100, GB), ("b@example.org", 90 * GB // 100, GB)],
            more=True,
            total=500,
        ),
    )
    mocked.on(
        "GetQuotaUsageRequest",
        quota_env(
            [("c@example.org", 86 * GB // 100, GB), ("d@example.org", GB // 10, GB)],
            more=True,
            total=500,
        ),
    )
    found = list(api.quota_above(client(admin_profile), "example.org", 85))
    assert [e.name for e in found] == ["a@example.org", "b@example.org", "c@example.org"]
    bodies = mocked.bodies("GetQuotaUsageRequest")
    assert len(bodies) == 2  # third page never requested
    assert bodies[0] == {
        "_jsns": NS_ADMIN,
        "domain": "example.org",
        "allServers": 1,
        "limit": 100,
        "offset": 0,
        "sortBy": "percentUsed",
        "sortAscending": 0,
    }
    assert bodies[1]["offset"] == 2


def test_unlimited_quota_ignored(admin_profile, mocked):
    mocked.on("GetQuotaUsageRequest", quota_env([("u@example.org", 50 * GB, 0)]))
    assert list(api.quota_above(client(admin_profile), "example.org", 0)) == []


# --------------------------------------------------------------------------- checks
def test_health_check(admin_profile, mocked):
    mocked.on("CheckHealthRequest", env("CheckHealthResponse", {"healthy": True}))
    assert run_check("health", admin_profile, lambda: PASSWORD).status is Status.OK
    mocked.script["CheckHealthRequest"] = [(200, env("CheckHealthResponse", {"healthy": "0"}))]
    result = run_check("health", admin_profile, lambda: PASSWORD)
    assert result.status is Status.CRITICAL
    assert result.line().startswith("HEALTH CRITICAL - ")


@pytest.mark.parametrize(
    ("values", "expected"),
    [((1, 1, 1), Status.OK), ((1, 0, 1), Status.CRITICAL), ((), Status.UNKNOWN)],
)
def test_services_check(admin_profile, mocked, values, expected):
    mocked.on(
        "GetServiceStatusRequest",
        services_env(*[(MTA1, f"svc{i}", v) for i, v in enumerate(values)]),
    )
    result = run_check("services", admin_profile, lambda: PASSWORD)
    assert result.status is expected
    if expected is Status.CRITICAL:
        assert "svc1@" + MTA1 in result.summary
        assert "down=1;1;1" in result.line()


def test_services_custom_thresholds(admin_profile, mocked):
    mocked.on("GetServiceStatusRequest", services_env((MTA1, "a", 0), (MTA1, "b", 1)))
    result = run_check("services", admin_profile, lambda: PASSWORD, warn=1, crit=2)
    assert result.status is Status.WARNING


@pytest.mark.usefixtures("english")
@pytest.mark.parametrize(
    ("counts", "expected"),
    [
        ({MTA1: {"deferred": 10}, MTA2: {"active": 5}}, Status.OK),
        ({MTA1: {"deferred": 99, "active": 1}, MTA2: {}}, Status.WARNING),
        ({MTA1: {"deferred": 600}, MTA2: None}, Status.CRITICAL),
        ({MTA1: {"deferred": 1}, MTA2: None}, Status.UNKNOWN),
    ],
)
def test_queue_check(admin_profile, mocked, counts, expected):
    mocked.on("GetAllServersRequest", servers_env(MTA1, MTA2))
    mocked.on_call("GetMailQueueInfoRequest", queue_handler(counts))
    result = run_check("queue", admin_profile, lambda: PASSWORD)  # profile: 100 / 500
    assert result.status is expected, result.line()
    if expected is Status.UNKNOWN:
        assert "not readable" in result.summary and MTA2 in result.summary


def test_queue_without_mta_is_unknown(admin_profile, mocked):
    mocked.on("GetAllServersRequest", servers_env())
    assert run_check("queue", admin_profile, lambda: PASSWORD).status is Status.UNKNOWN


@pytest.mark.parametrize(
    ("pct", "expected"), [(50, Status.OK), (85, Status.WARNING), (95, Status.CRITICAL)]
)
def test_quota_check(admin_profile, mocked, pct, expected):
    mocked.on(
        "GetAllDomainsRequest",
        env("GetAllDomainsResponse", {"domain": [{"name": "example.org", "id": "d1"}]}),
    )
    mocked.on("GetQuotaUsageRequest", quota_env([("a@example.org", pct * MB, 100 * MB)]))
    result = run_check("quota", admin_profile, lambda: PASSWORD)
    assert result.status is expected, result.line()
    assert f"max_pct={pct}%;85;95" in result.line()


@pytest.mark.usefixtures("english")
def test_quota_check_says_when_no_account_has_a_limit(admin_profile, mocked):
    mocked.on(
        "GetAllDomainsRequest",
        env("GetAllDomainsResponse", {"domain": [{"name": "example.org", "id": "d1"}]}),
    )
    mocked.on(
        "GetQuotaUsageRequest",
        quota_env([("u@example.org", 50 * GB, 0), ("v@example.org", GB, 0)], total=2),
    )
    result = run_check("quota", admin_profile, lambda: PASSWORD)
    assert result.status is Status.OK and result.details["unlimited"] is True
    assert "no quota limit from GetQuotaUsage in 1 domain(s), 2 account(s)" in result.summary
    assert "unified quota of Carbonio 26.06+" in result.summary  # open point 30
    assert "max 0.0%" not in result.summary and "max_pct=0%;85;95" in result.line()
    mocked.script["GetQuotaUsageRequest"] = [
        (200, quota_env([("a@example.org", 10 * MB, 100 * MB), ("u@example.org", GB, 0)]))
    ]
    limited = run_check("quota", admin_profile, lambda: PASSWORD)
    assert limited.details["unlimited"] is False and "max 10.0%" in limited.summary
    assert limited.details["largest"] == []


def test_dashboard_lists_the_largest_when_no_limit(admin_profile, mocked):
    mocked.on(
        "GetAllDomainsRequest",
        env("GetAllDomainsResponse", {"domain": [{"name": "example.org", "id": "d1"}]}),
    )
    unlimited = quota_env([("v@example.org", GB, 0), ("u@example.org", 50 * GB, 0)], total=2)
    mocked.on("GetQuotaUsageRequest", unlimited)
    result = eval_quota(client(admin_profile), 85, 95, top=10)
    assert result.details["unlimited"] is True
    assert [a["name"] for a in result.details["largest"]] == ["u@example.org", "v@example.org"]
    sorts = [b["sortBy"] for b in mocked.bodies("GetQuotaUsageRequest")]
    assert sorts[-1] == "totalUsed"  # largest by space used, as documented
    plain = run_check("quota", admin_profile, lambda: PASSWORD)
    assert plain.details["largest"] == []  # the monitoring check makes no extra call


def test_quota_top_for_dashboard(admin_profile, mocked):
    mocked.on(
        "GetQuotaUsageRequest",
        quota_env([("a@example.org", GB // 2, GB), ("b@example.org", GB // 4, GB)]),
    )
    mocked.on(
        "GetAllDomainsRequest",
        env("GetAllDomainsResponse", {"domain": [{"name": "example.org", "id": "d1"}]}),
    )
    result = eval_quota(client(admin_profile), 85, 95, top=10)
    assert result.status is Status.OK
    assert [a["name"] for a in result.details["accounts"]] == ["a@example.org", "b@example.org"]


@pytest.mark.usefixtures("english")
def test_quota_request_failing_is_unknown_never_ok(admin_profile, mocked):
    # Carbonio 26.09 removed "the legacy V1 quota APIs" without naming them (open point
    # 30): if GetQuotaUsage stops answering, the check must not report "OK".
    mocked.on(
        "GetAllDomainsRequest",
        env("GetAllDomainsResponse", {"domain": [{"name": "example.org", "id": "d1"}]}),
    )
    mocked.on("GetQuotaUsageRequest", fault("service.UNKNOWN_DOCUMENT", "unknown request"), 500)
    result = run_check("quota", admin_profile, lambda: PASSWORD)
    assert result.status is Status.UNKNOWN, result.line()
    assert "1 domain(s) not readable" in result.summary


@pytest.mark.usefixtures("english")
def test_permission_denied_is_unknown(admin_profile, mocked):
    mocked.on("GetAllDomainsRequest", fault("service.PERM_DENIED", "permission denied"), 500)
    result = run_check("quota", admin_profile, lambda: PASSWORD)
    assert result.status is Status.UNKNOWN
    assert "insufficient rights" in result.summary


@pytest.mark.usefixtures("english")
def test_warn_above_crit_is_unknown(admin_profile):
    result = run_check("quota", admin_profile, lambda: PASSWORD, warn=99, crit=90)
    assert result.status is Status.UNKNOWN
    assert "greater than critical" in result.summary


def test_user_profile_is_unknown(user_profile):
    assert run_check("health", user_profile, lambda: PASSWORD).status is Status.UNKNOWN


def test_dashboard_logs_in_once_even_when_auth_fails(admin_profile, router):
    router.on("AuthRequest", fault("account.AUTH_FAILED", "authentication failed"), 500)
    with responses.RequestsMock() as rsps:
        rsps.add_callback(responses.POST, ADMIN_URL, callback=router)
        results = run_dashboard(admin_profile, lambda: PASSWORD)
    assert {r.status for r in results.values()} == {Status.UNKNOWN}
    assert router.names() == ["AuthRequest"]


def test_thresholds_precedence(admin_profile):
    p = admin_profile.model_copy(
        update={"thresholds": Thresholds(quota_warn_pct=70, quota_crit_pct=80)}
    )
    assert thresholds_for("quota", p, None, None) == (70, 80)
    assert thresholds_for("quota", p, 60, None) == (60, 80)
    assert thresholds_for("queue", p, None, None) == (100.0, 500.0)
    assert thresholds_for("services", p, None, None) == (1.0, 1.0)


def test_perfdata_rendering():
    assert Perf("down", 2, 1, 1).render() == "down=2;1;1"
    assert Perf("max_pct", 91.256, 85, 95, "%").render() == "max_pct=91.26%;85;95"
    assert Perf("mta1.example.org", 4).render() == "'mta1.example.org'=4;;"


# --------------------------------------------------------------------------- registry
def test_health_module_registered_for_admins_only():
    load_builtin_modules()
    load_builtin_modules()  # idempotent
    assert [m.id for m in all_modules()].count("health") == 1
    assert [m.id for m in enabled_for(["health"], is_admin=True)] == ["health"]
    assert enabled_for(["health"], is_admin=False) == []


# --------------------------------------------------------------------------- CLI
def _save(profile) -> None:
    ProfileStore().add(profile)
    secrets.set_password(profile.id, PASSWORD)


@pytest.mark.parametrize(("pct", "code"), [(10, 0), (90, 1), (99, 2)])
def test_cli_quota_exit_codes(admin_profile, mocked, pct, code):
    _save(admin_profile)
    mocked.on(
        "GetAllDomainsRequest",
        env("GetAllDomainsResponse", {"domain": [{"name": "example.org", "id": "d1"}]}),
    )
    mocked.on("GetQuotaUsageRequest", quota_env([("a@example.org", pct * MB, 100 * MB)]))
    result = runner.invoke(app, ["check", "quota", "--profile", admin_profile.name])
    assert result.exit_code == code, result.output
    assert result.output.count("\n") == 1
    assert result.output.startswith("QUOTA ")


def test_cli_json_output(admin_profile, mocked):
    _save(admin_profile)
    mocked.on("CheckHealthRequest", env("CheckHealthResponse", {"healthy": 1}))
    result = runner.invoke(app, ["check", "health", "-p", admin_profile.name, "--json"])
    assert result.exit_code == 0
    data = json.loads(result.output)
    assert data["status"] == "OK" and data["exit_code"] == 0 and data["check"] == "health"


def test_cli_unknown_cases(admin_profile):
    result = runner.invoke(app, ["check", "health"])
    assert result.exit_code == 3 and "missing --profile" in result.output
    result = runner.invoke(app, ["check", "queue", "-p", "nope"])
    assert result.exit_code == 3 and result.output.startswith("QUEUE UNKNOWN")
    ProfileStore().add(admin_profile)  # no password stored
    result = runner.invoke(app, ["check", "health", "-p", admin_profile.name])
    assert result.exit_code == 3


@responses.activate
def test_cli_unreachable_is_unknown(admin_profile):
    import requests

    _save(admin_profile)
    responses.add(responses.POST, ADMIN_URL, body=requests.exceptions.ConnectionError("down"))
    result = runner.invoke(app, ["check", "services", "-p", admin_profile.name])
    assert result.exit_code == 3
    assert PASSWORD not in result.output


# --------------------------------------------------------------------------- domain scope
def test_delegated_admin_sees_only_its_domains(admin_profile, mocked):
    """A delegated admin's domain lists keep to its domains (core.scope), said in the CLI."""
    delegated = admin_profile.with_role("delegated", ["Example.org"])
    _save(delegated)
    domains = [{"name": "example.org", "id": "d1"}, {"name": "other.example.net", "id": "d2"}]
    for _ in range(3):
        mocked.on("GetAllDomainsRequest", env("GetAllDomainsResponse", {"domain": domains}))
    with SoapClient(delegated, lambda: PASSWORD, retry_backoff_s=0) as c:
        assert api.domain_names(c) == ["example.org"]
        assert api.domain_names(c, scoped=False) == ["example.org", "other.example.net"]
    mocked.on("GetQuotaUsageRequest", quota_env([("a@example.org", 10 * MB, 100 * MB)]))
    result = runner.invoke(app, ["check", "quota", "--profile", delegated.name])
    assert result.exit_code == 0, result.output
    lines = result.output.splitlines()
    assert lines[0].startswith("QUOTA OK") and "example.org" in lines[1]  # Nagios long output
    quota_bodies = mocked.bodies("GetQuotaUsageRequest")
    assert {b["domain"] for b in quota_bodies} == {"example.org"}  # the other is not read
    mocked.on("GetAllDomainsRequest", env("GetAllDomainsResponse", {"domain": domains}))
    mocked.on("GetQuotaUsageRequest", quota_env([("a@example.org", 10 * MB, 100 * MB)]))
    data = json.loads(runner.invoke(app, ["check", "quota", "-p", delegated.name, "--json"]).output)
    assert data["scope"] == {"limited": True, "domains": ["example.org"], "unknown": False}


def test_global_admin_check_has_no_scope_line(admin_profile, mocked):
    _save(admin_profile.with_role("global"))
    mocked.on(
        "GetAllDomainsRequest",
        env("GetAllDomainsResponse", {"domain": [{"name": "example.org", "id": "d1"}]}),
    )
    mocked.on("GetQuotaUsageRequest", quota_env([("a@example.org", 10 * MB, 100 * MB)]))
    result = runner.invoke(app, ["check", "quota", "--profile", admin_profile.name])
    assert result.output.count("\n") == 1
