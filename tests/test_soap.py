from __future__ import annotations

import logging

import pytest
import requests
import responses

from diamante.core.auth import NS_ADMIN
from diamante.core.errors import AuthExpired, PermissionDenied, TlsError, TransportError
from diamante.core.soap import SoapClient
from diamante.core.tls import TlsMode
from tests.conftest import (
    ADMIN_USER,
    HOST,
    PASSWORD,
    TOKEN,
    TOKEN2,
    USER,
    auth_ok,
    envelope,
    fault,
)

ADMIN_URL = f"https://{HOST}:6071/service/admin/soap"
USER_URL = f"https://{HOST}/service/soap"
VERSION = envelope("GetVersionInfoResponse", {"info": [{"version": "26.9.0"}]}, NS_ADMIN)


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def client(profile, **kw) -> SoapClient:
    return SoapClient(profile, lambda: PASSWORD, retry_backoff_s=0, **kw)


@responses.activate
def test_admin_auth_request_shape(admin_profile, router):
    router.on("AuthRequest", auth_ok())
    responses.add_callback(responses.POST, ADMIN_URL, callback=router)
    result = client(admin_profile).login()
    assert result.auth_token == TOKEN
    assert result.lifetime_ms == 172799999
    env = router.seen[0]
    assert env["Header"]["context"] == {"_jsns": "urn:zimbra"}
    body = env["Body"]["AuthRequest"]
    assert body == {
        "_jsns": "urn:zimbraAdmin",
        "account": {"by": "name", "_content": ADMIN_USER},
        "password": PASSWORD,
    }
    assert TOKEN not in repr(result)


@responses.activate
def test_user_auth_uses_user_endpoint(user_profile, router):
    router.on("AuthRequest", auth_ok(ns="urn:zimbraAccount"))
    responses.add_callback(responses.POST, USER_URL, callback=router)
    client(user_profile).login()
    body = router.seen[0]["Body"]["AuthRequest"]
    assert body["_jsns"] == "urn:zimbraAccount"
    assert body["account"] == {"by": "name", "_content": USER}
    assert "csrfTokenSecured" not in body


def test_user_url_with_custom_port(user_profile):
    p = user_profile.model_copy(update={"user_port": 8443})
    assert p.user_url == f"https://{HOST}:8443/service/soap"


@responses.activate
def test_call_sends_token_in_header(admin_profile, router):
    router.on("AuthRequest", auth_ok()).on("GetVersionInfoRequest", VERSION)
    responses.add_callback(responses.POST, ADMIN_URL, callback=router)
    resp = client(admin_profile).call("GetVersionInfoRequest", NS_ADMIN)
    assert resp["info"][0]["version"] == "26.9.0"
    assert router.names() == ["AuthRequest", "GetVersionInfoRequest"]
    assert router.seen[1]["Header"]["context"]["authToken"] == TOKEN
    assert router.seen[1]["Body"]["GetVersionInfoRequest"] == {"_jsns": NS_ADMIN}


@responses.activate
def test_proactive_refresh_when_lifetime_elapsed(admin_profile, router):
    clock = FakeClock()
    router.on("AuthRequest", auth_ok(TOKEN, lifetime=120_000))
    router.on("AuthRequest", auth_ok(TOKEN2, lifetime=120_000))
    router.on("GetVersionInfoRequest", VERSION)
    responses.add_callback(responses.POST, ADMIN_URL, callback=router)
    c = client(admin_profile, clock=clock)
    c.call("GetVersionInfoRequest", NS_ADMIN)
    clock.now += 30  # still valid (120s lifetime, 60s margin)
    c.call("GetVersionInfoRequest", NS_ADMIN)
    assert router.names().count("AuthRequest") == 1
    clock.now += 40  # inside the refresh margin
    c.call("GetVersionInfoRequest", NS_ADMIN)
    assert router.names().count("AuthRequest") == 2
    assert router.seen[-1]["Header"]["context"]["authToken"] == TOKEN2


@responses.activate
def test_auth_expired_reauths_once_and_retries(admin_profile, router):
    router.on("AuthRequest", auth_ok(TOKEN)).on("AuthRequest", auth_ok(TOKEN2))
    router.on("GetVersionInfoRequest", fault("service.AUTH_EXPIRED"), status=500)
    router.on("GetVersionInfoRequest", VERSION)
    responses.add_callback(responses.POST, ADMIN_URL, callback=router)
    resp = client(admin_profile).call("GetVersionInfoRequest", NS_ADMIN)
    assert resp["info"][0]["version"] == "26.9.0"
    assert router.names() == [
        "AuthRequest",
        "GetVersionInfoRequest",
        "AuthRequest",
        "GetVersionInfoRequest",
    ]
    assert router.seen[-1]["Header"]["context"]["authToken"] == TOKEN2


@responses.activate
def test_auth_expired_twice_raises(admin_profile, router):
    router.on("AuthRequest", auth_ok())
    router.on("GetVersionInfoRequest", fault("service.AUTH_EXPIRED"), status=500)
    responses.add_callback(responses.POST, ADMIN_URL, callback=router)
    with pytest.raises(AuthExpired):
        client(admin_profile).call("GetVersionInfoRequest", NS_ADMIN)
    assert router.names().count("AuthRequest") == 2


@responses.activate
def test_permission_denied_does_not_reauth(admin_profile, router):
    router.on("AuthRequest", auth_ok())
    router.on("GetVersionInfoRequest", fault("service.PERM_DENIED", "permission denied"), 500)
    responses.add_callback(responses.POST, ADMIN_URL, callback=router)
    with pytest.raises(PermissionDenied):
        client(admin_profile).call("GetVersionInfoRequest", NS_ADMIN)
    assert router.names().count("AuthRequest") == 1


@responses.activate
def test_non_json_error_is_transport_error(admin_profile):
    responses.add(responses.POST, ADMIN_URL, body="<html>Bad gateway</html>", status=502)
    with pytest.raises(TransportError, match="502"):
        client(admin_profile).login()


@responses.activate
def test_connection_error_retried_for_idempotent_calls(admin_profile, router):
    router.on("AuthRequest", auth_ok())
    responses.add_callback(responses.POST, ADMIN_URL, callback=router)
    c = client(admin_profile, retries=2)
    c.login()
    responses.reset()
    responses.add(responses.POST, ADMIN_URL, body=requests.exceptions.ConnectionError("refused"))
    with pytest.raises(TransportError):
        c.call("GetVersionInfoRequest", NS_ADMIN)
    assert len(responses.calls) == 3


@responses.activate
def test_non_idempotent_calls_not_retried(admin_profile, router):
    router.on("AuthRequest", auth_ok())
    responses.add_callback(responses.POST, ADMIN_URL, callback=router)
    c = client(admin_profile, retries=2)
    c.login()
    responses.reset()
    responses.add(responses.POST, ADMIN_URL, body=requests.exceptions.Timeout("slow"))
    with pytest.raises(TransportError):
        c.call("ModifyAccountRequest", NS_ADMIN, idempotent=False)
    assert len(responses.calls) == 1


@responses.activate
def test_ssl_error_becomes_tls_error(admin_profile):
    responses.add(responses.POST, ADMIN_URL, body=requests.exceptions.SSLError("bad cert"))
    with pytest.raises(TlsError):
        client(admin_profile, retries=3).login()
    assert len(responses.calls) == 1


@pytest.mark.parametrize(("mode", "expected"), [(TlsMode.VERIFY, True), (TlsMode.INSECURE, False)])
@responses.activate
def test_tls_mode_passed_to_requests(admin_profile, router, mode, expected):
    router.on("AuthRequest", auth_ok())
    responses.add_callback(responses.POST, ADMIN_URL, callback=router)
    client(admin_profile.model_copy(update={"tls_mode": mode})).login()
    assert responses.calls[0].request.req_kwargs["verify"] is expected


@responses.activate
def test_ca_bundle_path_passed_to_requests(admin_profile, router, tmp_path):
    ca = tmp_path / "ca.pem"
    ca.write_text("-----BEGIN CERTIFICATE-----\n", encoding="ascii")
    router.on("AuthRequest", auth_ok())
    responses.add_callback(responses.POST, ADMIN_URL, callback=router)
    p = admin_profile.model_copy(update={"tls_mode": TlsMode.CA_BUNDLE, "ca_bundle_path": str(ca)})
    client(p).login()
    assert responses.calls[0].request.req_kwargs["verify"] == str(ca)


@responses.activate
def test_secrets_never_logged(admin_profile, router, caplog):
    router.on("AuthRequest", auth_ok()).on("GetVersionInfoRequest", VERSION)
    responses.add_callback(responses.POST, ADMIN_URL, callback=router)
    with caplog.at_level(logging.DEBUG, logger="diamante"):
        client(admin_profile).call("GetVersionInfoRequest", NS_ADMIN)
    assert "SOAP ->" in caplog.text
    assert TOKEN not in caplog.text
    assert PASSWORD not in caplog.text


@responses.activate
def test_close_forgets_token(admin_profile, router):
    router.on("AuthRequest", auth_ok())
    responses.add_callback(responses.POST, ADMIN_URL, callback=router)
    with client(admin_profile) as c:
        c.login()
        assert c.authenticated
    assert not c.authenticated
