from __future__ import annotations

import pytest

from diamante.core.errors import (
    AuthExpired,
    AuthFailed,
    NoSuchAccount,
    PermissionDenied,
    ServiceFault,
    TwoFactorRequired,
    fault_from_envelope,
)
from tests.conftest import envelope, fault


@pytest.mark.parametrize(
    ("code", "cls"),
    [
        ("account.AUTH_FAILED", AuthFailed),
        ("service.AUTH_EXPIRED", AuthExpired),
        ("service.AUTH_REQUIRED", AuthExpired),
        ("service.PERM_DENIED", PermissionDenied),
        ("account.NO_SUCH_ACCOUNT", NoSuchAccount),
        ("account.TWO_FACTOR_AUTH_REQUIRED", TwoFactorRequired),
        ("service.FAILURE", ServiceFault),
        ("something.NEW", ServiceFault),
    ],
)
def test_fault_mapping(code, cls):
    exc = fault_from_envelope(fault(code, "reason text"), 500)
    assert type(exc) is cls
    assert exc.code == code
    assert exc.reason == "reason text"
    assert exc.http_status == 500


def test_not_a_fault():
    assert fault_from_envelope(envelope("NoOpResponse", {}, "urn:zimbraMail")) is None
    assert fault_from_envelope({"weird": 1}) is None
    assert fault_from_envelope(None) is None


def test_fault_with_content_wrappers():
    env = {
        "Body": {
            "Fault": {
                "Reason": {"Text": [{"_content": "wrapped"}]},
                "Detail": {"Error": [{"Code": {"_content": "service.PERM_DENIED"}}]},
            }
        }
    }
    exc = fault_from_envelope(env)
    assert isinstance(exc, PermissionDenied)
    assert exc.reason == "wrapped"


def test_fault_without_detail():
    exc = fault_from_envelope({"Body": {"Fault": {}}})
    assert isinstance(exc, ServiceFault)
    assert exc.code == ""
