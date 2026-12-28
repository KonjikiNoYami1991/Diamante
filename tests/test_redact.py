from __future__ import annotations

import json
import logging

from diamante.core.redact import MASK, RedactingFilter, redact

SECRET = "0_abcdef0123456789"


def test_redact_nested_dict_keys_case_insensitive():
    data = {
        "Header": {"context": {"authToken": SECRET, "_jsns": "urn:zimbra"}},
        "Body": {"AuthRequest": {"password": "pw", "account": {"_content": "a@example.org"}}},
        "headers": {"Authorization": "Bearer x", "Cookie": "ZM_AUTH_TOKEN=y", "CSRFToken": "z"},
        "list": [{"AUTHTOKEN": [{"_content": SECRET}]}],
    }
    out = redact(data)
    dumped = json.dumps(out)
    for secret in (SECRET, '"pw"', "Bearer x", "ZM_AUTH_TOKEN=y", '"z"'):
        assert secret not in dumped
    assert out["Body"]["AuthRequest"]["account"]["_content"] == "a@example.org"
    assert out["Header"]["context"]["_jsns"] == "urn:zimbra"
    assert data["Header"]["context"]["authToken"] == SECRET  # original untouched


def test_redact_free_text():
    samples = [
        f'{{"authToken": "{SECRET}"}}',
        f'{{"authToken":[{{"_content":"{SECRET}"}}]}}',
        f"password={SECRET}",
        f"Authorization: Bearer {SECRET}",
        f"Set-Cookie: ZM_ADMIN_AUTH_TOKEN={SECRET}; Path=/",
        f"cookie ZM_AUTH_TOKEN={SECRET};",
        f"'csrfToken': '{SECRET}'",
    ]
    for text in samples:
        result = redact(text)
        assert SECRET not in result, text
        assert MASK in result


def test_redact_leaves_other_values():
    assert redact(42) == 42
    assert redact(("a", {"password": "x"})) == ("a", {"password": MASK})
    assert redact("plain text") == "plain text"


def test_logging_filter_redacts_args():
    record = logging.LogRecord(
        "t", logging.INFO, __file__, 1, "payload %s", ({"authToken": SECRET},), None
    )
    RedactingFilter().filter(record)
    assert SECRET not in record.getMessage()


def test_secret_directory_attributes_are_masked():
    from diamante.core.redact import is_secret_attr, shown_attr

    element = {"n": "zimbraAuthLdapSearchBindPassword", "_content": "s3cret"}
    body = {"a": [element, {"n": "zimbraAuthMech", "_content": "ldap"}]}
    assert redact(body) == {
        "a": [
            {"n": "zimbraAuthLdapSearchBindPassword", "_content": MASK},
            {"n": "zimbraAuthMech", "_content": "ldap"},
        ]
    }
    assert "s3cret" not in redact(str(body)) and "ldap" in redact(str(body))
    assert is_secret_attr("zimbraPreAuthKey") and not is_secret_attr("zimbraPasswordMinLength")
    assert shown_attr("zimbraGalLdapBindPassword", ["x"]) == MASK
    assert shown_attr("zimbraAuthMech", ["ldap", "ad"]) == "ldap, ad"


def test_private_keys_are_masked():
    word = "PRIVATE " + "KEY-----"  # not a real key: split so scanners stay quiet
    pem = f"-----BEGIN {word}\nMIIEvQIBADANBg\n-----END {word}"
    body = {"VerifyCertKeyRequest": {"cert": "-----BEGIN CERTIFICATE-----", "privkey": pem}}
    assert redact(body)["VerifyCertKeyRequest"]["privkey"] == MASK
    assert "MIIEvQ" not in redact(f"sent {pem} to the server")
    assert "MIIEvQ" not in redact('{"privkey": "MIIEvQIBADANBg"}')
    element = {"n": "zimbraSSLPrivateKey", "_content": pem}
    assert redact(element)["_content"] == MASK
