from __future__ import annotations

import responses

from diamante.core.connection import check_connection
from diamante.core.errors import ConfigError
from tests.conftest import HOST, PASSWORD, USER, auth_ok, envelope, fault

ADMIN_URL = f"https://{HOST}:6071/service/admin/soap"
USER_URL = f"https://{HOST}/service/soap"

ADMIN_VERSION = envelope(
    "GetVersionInfoResponse",
    {
        "info": [
            {
                "type": "NETWORK",
                "version": "26.9.0_GA_4704",
                "release": "20261113",
                "buildDate": "20261113-1200",
                "host": "build.example.org",
                "majorversion": "26",
                "minorversion": "9",
                "microversion": "0",
                "platform": "UBUNTU22_64",
            }
        ]
    },
    "urn:zimbraAdmin",
)


@responses.activate
def test_admin_connection_ok(admin_profile, router):
    router.on("AuthRequest", auth_ok()).on("GetVersionInfoRequest", ADMIN_VERSION)
    responses.add_callback(responses.POST, ADMIN_URL, callback=router)
    report = check_connection(admin_profile, lambda: PASSWORD)
    assert report.ok
    assert report.mode == "admin"
    assert report.version == "26.9.0_GA_4704"
    assert report.build_date == "20261113-1200"


@responses.activate
def test_user_connection_uses_account_version(user_profile, router):
    router.on("AuthRequest", auth_ok(ns="urn:zimbraAccount"))
    router.on(
        "GetVersionInfoRequest",
        envelope(
            "GetVersionInfoResponse",
            {
                "info": [
                    {
                        "version": "26.9.0",
                        "release": "r",
                        "buildDate": "20261113-1200",
                        "host": HOST,
                    }
                ]
            },
            "urn:zimbraAccount",
        ),
    )
    responses.add_callback(responses.POST, USER_URL, callback=router)
    report = check_connection(user_profile, lambda: PASSWORD)
    assert report.ok and report.version == "26.9.0"
    assert router.seen[1]["Body"]["GetVersionInfoRequest"]["_jsns"] == "urn:zimbraAccount"


@responses.activate
def test_user_connection_falls_back_to_getinfo(user_profile, router):
    router.on("AuthRequest", auth_ok(ns="urn:zimbraAccount"))
    router.on("GetVersionInfoRequest", fault("service.FAILURE", "version not exposed"), status=500)
    router.on(
        "GetInfoRequest",
        envelope(
            "GetInfoResponse",
            {"version": "26.9.0 GA", "name": USER, "lifetime": 1000},
            "urn:zimbraAccount",
        ),
    )
    responses.add_callback(responses.POST, USER_URL, callback=router)
    report = check_connection(user_profile, lambda: PASSWORD)
    assert report.ok
    assert report.version == "26.9.0 GA"
    assert report.account == USER
    assert router.seen[-1]["Body"]["GetInfoRequest"] == {
        "_jsns": "urn:zimbraAccount",
        "sections": "mbox",
    }


@responses.activate
def test_auth_failure_reported(admin_profile, router):
    router.on("AuthRequest", fault("account.AUTH_FAILED", "authentication failed"), status=500)
    responses.add_callback(responses.POST, ADMIN_URL, callback=router)
    report = check_connection(admin_profile, lambda: PASSWORD)
    assert not report.ok
    assert report.error_kind == "auth"
    assert PASSWORD not in report.message


@responses.activate
def test_two_factor_reported(admin_profile, router):
    router.on("AuthRequest", fault("account.TWO_FACTOR_AUTH_REQUIRED"), status=500)
    responses.add_callback(responses.POST, ADMIN_URL, callback=router)
    assert check_connection(admin_profile, lambda: PASSWORD).error_kind == "2fa"


def test_missing_password_is_config_error(admin_profile):
    def provider() -> str:
        raise ConfigError("no password")

    report = check_connection(admin_profile, provider)
    assert not report.ok and report.error_kind == "config"
