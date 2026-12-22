"""Unified quota, read only (REST Storage Quota API): answers shaped as in its reference."""

from __future__ import annotations

import pytest
import responses

from diamante.core.errors import TransportError
from diamante.core.i18n import t
from diamante.core.soap import SoapClient
from diamante.modules.accounts import quota
from tests.conftest import HOST, PASSWORD, TOKEN, TOKEN2, SoapRouter, auth_ok

BASE = f"https://{HOST}:6071/admin/quota"
GB = 1024**3
ACCOUNT = {
    "total": {
        "used": 3 * GB,
        "computedLimit": {"type": "limited", "value": 5 * GB, "source": "COS"},
        "status": "UNDERQUOTA",
    },
    "modules": {"mailbox": {"used": 2 * GB}, "files": {"used": GB}, "wsc": {"used": 0}},
}


@pytest.fixture
def soap():
    return SoapRouter().on("AuthRequest", auth_ok())


@pytest.fixture
def rest(soap):
    with responses.RequestsMock(assert_all_requests_are_fired=False) as mock:
        url = f"https://{HOST}:6071/service/admin/soap"
        mock.add_callback(mock.POST, url, callback=soap, content_type="application/json")
        yield mock


def client(profile) -> SoapClient:
    return SoapClient(profile, lambda: PASSWORD, retry_backoff_s=0)


def test_account_quota_in_words(admin_profile, rest):
    rest.add(rest.GET, f"{BASE}/accounts/id-1", json=ACCOUNT)
    rows = dict(quota.account_rows(client(admin_profile), "id-1"))
    assert rows[t("uquota.limit")] == t("uquota.number", n=5 * GB, size="5.00 GB")
    assert rows[t("uquota.source")] == t("uquota.source.cos")
    assert rows[t("uquota.state")] == t("uquota.state.underquota")
    assert rows[t("uquota.module.files")].startswith(str(GB))
    sent = rest.calls[-1].request
    assert sent.method == "GET"
    assert sent.headers["Cookie"] == f"ZM_ADMIN_AUTH_TOKEN={TOKEN}"


def test_unlimited_and_unknown_answers(admin_profile, rest):
    c = client(admin_profile)
    rest.add(
        rest.GET,
        f"{BASE}/cos/c1",
        json={"computedLimit": {"type": "UNLIMITED", "source": "GLOBAL"}},
    )
    assert quota.cos_rows(c, "c1") == [
        (t("uquota.limit"), t("dom.unlimited")),
        (t("uquota.source"), t("uquota.source.global")),
    ]
    rest.add(rest.GET, f"{BASE}/cos/c2", json={"computedLimit": {"type": "new"}})
    assert quota.cos_rows(c, "c2") == [(t("uquota.limit"), t("uquota.unknown"))]
    rest.add(rest.GET, f"{BASE}/accounts/a", json={"other": 1})
    rest.add(rest.GET, f"{BASE}/accounts/page", body="<html></html>")
    for wrong in ("a", "page"):  # never read as "no limit"
        with pytest.raises(TransportError):
            quota.account_rows(c, wrong)


def test_domain_cap_and_404(admin_profile, rest):
    c = client(admin_profile)
    rest.add(rest.GET, f"{BASE}/config/domains/d1", json={"limit": 100})
    assert quota.domain_rows(c, "d1") == [(t("uquota.cap"), quota.number_words(100))]
    rest.add(rest.GET, f"{BASE}/config/domains/d2", status=404)
    assert quota.domain_rows(c, "d2") == [(t("uquota.cap"), t("uquota.no_cap"))]
    rest.add(rest.GET, f"{BASE}/accounts/x", status=404)
    with pytest.raises(TransportError, match="404"):
        quota.account_rows(c, "x")


def test_signs_in_again_once_on_401(admin_profile, soap, rest):
    soap.script["AuthRequest"] = []
    soap.on("AuthRequest", auth_ok(TOKEN)).on("AuthRequest", auth_ok(TOKEN2))
    rest.add(rest.GET, f"{BASE}/accounts/id-1", status=401)
    rest.add(rest.GET, f"{BASE}/accounts/id-1", json=ACCOUNT)
    assert quota.account_rows(client(admin_profile), "id-1")
    assert TOKEN2 in rest.calls[-1].request.headers["Cookie"]


def test_the_token_stays_on_the_profile_host(admin_profile, user_profile, rest):
    own = admin_profile.model_copy(update={"quota_api_url": f"https://{HOST}:8443/api/"})
    rest.add(rest.GET, f"https://{HOST}:8443/api/admin/quota/accounts/i", json=ACCOUNT)
    assert quota.account_rows(client(own), "i")
    with pytest.raises(TransportError):
        client(admin_profile).get_json("https://other.example.net/admin/quota/cos/x")
    with pytest.raises(TransportError):
        client(user_profile).get_json(f"{BASE}/cos/x")
    data = admin_profile.model_dump()
    for bad in ("http://" + HOST, "https://other.example.net", f"https://{HOST}/?a=1", "x"):
        with pytest.raises(ValueError):
            type(admin_profile).model_validate({**data, "quota_api_url": bad})
