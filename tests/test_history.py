"""History: local store, recording, quota forecast, CLI and monitoring check."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

import pytest
import responses
from typer.testing import CliRunner

from diamante.cli.main import app
from diamante.core import secrets
from diamante.core.auth import NS_ADMIN
from diamante.core.profiles import ProfileStore
from diamante.core.soap import SoapClient
from diamante.modules.history import checks, forecast, recorder
from diamante.modules.history.store import HistoryStore, Point
from diamante.modules.history.units import human_bytes, human_count
from tests.conftest import HOST, PASSWORD, auth_ok, envelope

ADMIN_URL = f"https://{HOST}:6071/service/admin/soap"
NOW = datetime(2026, 12, 7, 12, tzinfo=UTC)
GB = 1024**3
ALICE, BOB = "alice@example.org", "bob@example.org"
cli = CliRunner()


def env(name: str, body: dict) -> dict:
    return envelope(name, body, NS_ADMIN)


@pytest.fixture
def store(admin_profile):
    return HistoryStore(admin_profile)


def fill_quota(store: HistoryStore, account: str, start_gb: float, per_day_gb: float, days: int):
    for d in range(days):
        at = NOW - timedelta(days=days - 1 - d)
        store.add(
            [
                ("quota_used", account, (start_gb + per_day_gb * d) * GB),
                ("quota_limit", account, 10 * GB),
            ],
            at=at,
        )


# --------------------------------------------------------------------------- store
def test_store_add_series_daily_and_prune(store):
    assert store.series("queue", "mta") == [] and store.last_recorded() is None
    store.add([("queue", "mta", 5), ("quota_used", ALICE, 1)], at=NOW - timedelta(hours=2))
    store.add([("queue", "mta", 7), ("quota_used", ALICE, 2)], at=NOW)
    assert [p.value for p in store.series("queue", "mta")] == [5, 7]  # every reading
    assert [p.value for p in store.series("quota_used", ALICE)] == [2]  # one per day
    assert store.latest("queue") == {"mta": 7}
    assert store.subjects("quota_used") == [ALICE]
    assert store.last_recorded() == NOW
    assert store.stats() == {"queue": 2, "quota_used": 1}
    assert store.series("queue", "mta", since=NOW - timedelta(hours=1))[0].value == 7
    store.add([("queue", "mta", 1)], at=NOW - timedelta(days=500))
    assert store.prune(400, now=NOW) == 1
    with pytest.raises(ValueError):
        store.add([("bogus", "", 1)])
    assert store.path.name.endswith(".sqlite3") and "history" in str(store.path)


# --------------------------------------------------------------------------- forecast
def test_slope_and_forecast(store):
    pts = [Point(NOW + timedelta(days=d), 100.0 + 10 * d) for d in range(5)]
    assert forecast.slope_per_day(pts) == pytest.approx(10.0)
    assert forecast.slope_per_day(pts[:2]) is None  # too few points
    close = [Point(NOW + timedelta(hours=h), h) for h in range(5)]
    assert forecast.slope_per_day(close) is None  # less than two days of spread
    fill_quota(store, ALICE, 5, 0.5, 6)  # 7.5 GB now, +0.5 GB a day -> 5 days
    fill_quota(store, BOB, 2, 0, 6)  # flat
    fill_quota(store, "carol@example.org", 1, 0.1, 6)
    found = forecast.forecast_all(store, now=NOW)
    assert [f.account for f in found] == [ALICE, "carol@example.org", BOB]
    alice = found[0]
    assert alice.days_left == pytest.approx(5.0) and alice.percent == pytest.approx(75.0)
    assert alice.full_on.date() == (NOW + timedelta(days=5)).date()
    assert found[-1].days_left is None and found[-1].full_on is None
    assert forecast.forecast_account(store, "nobody@example.org", now=NOW) is None


# --------------------------------------------------------------------------- recorder
@pytest.fixture
def mocked(router):
    router.on("AuthRequest", auth_ok())
    router.on(
        "GetServiceStatusRequest",
        env(
            "GetServiceStatusResponse",
            {
                "status": [
                    {"server": "mta", "service": "mta", "t": 1, "_content": "1"},
                    {"server": "mta", "service": "amavis", "t": 1, "_content": "0"},
                ]
            },
        ),
    )
    router.on(
        "GetAllServersRequest",
        env("GetAllServersResponse", {"server": [{"name": "mta.example.org", "id": "s"}]}),
    )
    router.on(
        "GetMailQueueInfoRequest",
        env(
            "GetMailQueueInfoResponse",
            {
                "server": [
                    {
                        "name": "mta.example.org",
                        "queue": [{"name": "deferred", "n": 3}, {"name": "active", "n": 1}],
                    }
                ]
            },
        ),
    )
    router.on(
        "GetAllDomainsRequest",
        env("GetAllDomainsResponse", {"domain": [{"name": "example.org", "id": "d"}]}),
    )

    def quota(body):
        accounts = (
            [
                {"name": "Alice@example.org", "used": 2 * GB, "limit": 10 * GB},
                {"name": "x@example.org", "used": 5, "limit": 0},
            ]
            if body["offset"] == 0
            else [{"name": BOB, "used": GB, "limit": 4 * GB}]
        )
        return 200, env(
            "GetQuotaUsageResponse",
            {"account": accounts, "more": body["offset"] == 0, "searchTotal": 3},
        )

    router.on_call("GetQuotaUsageRequest", quota)
    with responses.RequestsMock(assert_all_requests_are_fired=False) as rsps:
        rsps.add_callback(responses.POST, ADMIN_URL, callback=router)
        yield router


def factory(profile, password):
    return SoapClient(profile, password, retry_backoff_s=0)


def test_record_reads_and_stores(admin_profile, store, mocked):
    result = recorder.record(
        admin_profile, lambda: PASSWORD, store=store, client_factory=factory, now=NOW
    )
    assert not result.errors and result.accounts == 2 and result.servers == 1
    assert store.latest("services_down") == {"": 1} and store.latest("services_total") == {"": 2}
    assert store.latest("queue") == {
        "mta.example.org": 4,
        "mta.example.org/active": 1,
        "mta.example.org/deferred": 3,
    }
    assert store.latest("quota_used") == {ALICE: 2 * GB, BOB: GB}  # unlimited skipped, lower case
    bodies = mocked.bodies("GetQuotaUsageRequest")
    assert [b["offset"] for b in bodies] == [0, 2] and bodies[0]["sortBy"] == "totalUsed"
    assert bodies[0]["allServers"] == 1


def test_record_partial_failure_and_rules(admin_profile, user_profile, store, mocked):
    from tests.conftest import fault

    mocked.script["GetServiceStatusRequest"] = []
    mocked.on("GetServiceStatusRequest", fault("service.PERM_DENIED", "no"), status=500)
    result = recorder.record(
        admin_profile,
        lambda: PASSWORD,
        store=store,
        client_factory=factory,
        parts=("services", "queue"),
    )
    assert result.errors and result.errors[0].startswith("services:")
    assert "queue" in store.stats()
    with pytest.raises(ValueError):
        recorder.record(user_profile, lambda: PASSWORD)
    with pytest.raises(ValueError):
        recorder.record(admin_profile, lambda: PASSWORD, parts=("disk",))


# --------------------------------------------------------------------------- check
@pytest.mark.usefixtures("english")
def test_check_forecast(admin_profile, store):
    none = checks.eval_forecast(admin_profile, lambda: PASSWORD, store=store, now=NOW)
    assert none.exit_code == 3 and "no history" in none.summary
    fill_quota(store, ALICE, 5, 0.5, 6)  # 5 days left
    fill_quota(store, BOB, 2, 0.05, 6)
    result = checks.eval_forecast(admin_profile, lambda: PASSWORD, store=store, now=NOW)
    assert result.exit_code == 2 and ALICE in result.summary  # 5 <= 7 days
    relaxed = checks.eval_forecast(
        admin_profile, lambda: PASSWORD, store=store, now=NOW, warn=4, crit=2
    )
    assert relaxed.exit_code == 0 and "soonest" in relaxed.summary
    stale = checks.eval_forecast(
        admin_profile, lambda: PASSWORD, store=store, now=NOW + timedelta(days=3)
    )
    assert stale.exit_code == 3 and "not recorded since" in stale.summary
    bad = checks.eval_forecast(
        admin_profile, lambda: PASSWORD, store=store, now=NOW, warn=2, crit=5
    )
    assert bad.exit_code == 3


def test_units():
    assert human_bytes(512) == "512 B" and human_bytes(1536) == "1.5 KB"
    assert human_bytes(3 * GB) == "3.0 GB" and human_count(2.0) == "2" and human_count(2.5) == "2.5"


# --------------------------------------------------------------------------- CLI
def test_cli_history(admin_profile, mocked, monkeypatch):
    ProfileStore().add(admin_profile)
    secrets.set_password(admin_profile.id, PASSWORD)
    monkeypatch.setattr(recorder, "SoapClient", lambda p, pw: SoapClient(p, pw, retry_backoff_s=0))
    rec = cli.invoke(app, ["history", "record", "-p", admin_profile.name])
    assert rec.exit_code == 0, rec.output
    assert "2" in rec.output
    quiet = cli.invoke(
        app, ["history", "record", "-p", admin_profile.name, "-q", "--part", "queue"]
    )
    assert quiet.exit_code == 0 and quiet.output == ""
    subjects = cli.invoke(app, ["history", "show", "queue", "-p", admin_profile.name])
    assert "mta.example.org" in subjects.output
    show = cli.invoke(
        app, ["history", "show", "queue", "mta.example.org", "-p", admin_profile.name, "--json"]
    )
    assert [p["value"] for p in json.loads(show.output)] == [4.0, 4.0]
    bad = cli.invoke(app, ["history", "show", "disk", "-p", admin_profile.name])
    assert bad.exit_code == 2
    fc = cli.invoke(app, ["history", "forecast", "-p", admin_profile.name, "--json"])
    assert {f["account"] for f in json.loads(fc.output)} == {ALICE, BOB}
    info = cli.invoke(app, ["history", "info", "-p", admin_profile.name])
    assert ".sqlite3" in info.output and "quota_used" in info.output
    check = cli.invoke(app, ["check", "forecast", "-p", admin_profile.name])
    assert check.output.startswith("FORECAST OK"), check.output  # one reading: no trend yet
    pruned = cli.invoke(app, ["history", "prune", "-p", admin_profile.name, "--days", "1"])
    assert pruned.exit_code == 0
