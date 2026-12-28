"""Shared fixtures. Every hostname/account here uses example.org."""

from __future__ import annotations

import json
import threading
from collections.abc import Callable, Iterator
from typing import Any

import keyring
import pytest
from keyring.backend import KeyringBackend
from keyring.errors import PasswordDeleteError

from diamante.core.i18n import DEFAULT_LANGUAGE, set_language
from diamante.core.profiles import Profile

HOST = "mail.example.org"
ADMIN_USER = "admin@example.org"
USER = "user@example.org"
PASSWORD = "s3cret-Pa55"
TOKEN = "0_fake-token-1234567890abcdef"
TOKEN2 = "0_fake-token-second-fedcba0987"


class MemoryKeyring(KeyringBackend):
    priority = 1  # type: ignore[assignment]

    def __init__(self) -> None:
        super().__init__()
        self.store: dict[tuple[str, str], str] = {}

    def get_password(self, service: str, username: str) -> str | None:
        return self.store.get((service, username))

    def set_password(self, service: str, username: str, password: str) -> None:
        self.store[(service, username)] = password

    def delete_password(self, service: str, username: str) -> None:
        if (service, username) not in self.store:
            raise PasswordDeleteError("not found")
        del self.store[(service, username)]


@pytest.fixture(autouse=True)
def memory_keyring() -> Iterator[MemoryKeyring]:
    previous = keyring.get_keyring()
    backend = MemoryKeyring()
    keyring.set_keyring(backend)
    yield backend
    keyring.set_keyring(previous)


@pytest.fixture
def english() -> Iterator[None]:
    """For tests that read the English wording (the default language is Italian)."""
    set_language("en")
    yield
    set_language(DEFAULT_LANGUAGE)


@pytest.fixture(autouse=True)
def config_dir(tmp_path, monkeypatch):
    path = tmp_path / "config"
    monkeypatch.setenv("DIAMANTE_CONFIG_DIR", str(path))
    return path


@pytest.fixture
def admin_profile() -> Profile:
    return Profile(
        name="lab-admin",
        host=HOST,
        user_port=443,
        admin_port=6071,
        use_admin=True,
        username=ADMIN_USER,
    )


@pytest.fixture
def user_profile() -> Profile:
    return Profile(
        name="lab-user", host=HOST, user_port=443, admin_port=6071, use_admin=False, username=USER
    )


def envelope(response_name: str, body: dict[str, Any], ns: str) -> dict[str, Any]:
    return {
        "Header": {"context": {"_jsns": "urn:zimbra"}},
        "Body": {response_name: {"_jsns": ns, **body}},
        "_jsns": "urn:zimbraSoap",
    }


def fault(code: str, reason: str = "fault") -> dict[str, Any]:
    return {
        "Header": {"context": {"_jsns": "urn:zimbra"}},
        "Body": {
            "Fault": {
                "Code": {"Value": "soap:Sender"},
                "Reason": {"Text": reason},
                "Detail": {"Error": {"Code": code, "Trace": "qtp-1", "_jsns": "urn:zimbra"}},
            }
        },
        "_jsns": "urn:zimbraSoap",
    }


def auth_ok(token: str = TOKEN, lifetime: int = 172799999, ns: str = "urn:zimbraAdmin"):
    # Shape from the Carbonio SOAP guide: authToken as [{"_content": ...}].
    return envelope("AuthResponse", {"authToken": [{"_content": token}], "lifetime": lifetime}, ns)


class SoapRouter:
    """``responses`` callback that serves scripted replies per request element name."""

    def __init__(self) -> None:
        self.script: dict[str, list[tuple[int, dict[str, Any]] | Callable[[dict], Any]]] = {}
        self.seen: list[dict[str, Any]] = []
        self._lock = threading.Lock()  # requests may arrive from worker threads

    def on(self, request_name: str, reply: dict[str, Any], status: int = 200) -> SoapRouter:
        self.script.setdefault(request_name, []).append((status, reply))
        return self

    def on_call(
        self, request_name: str, handler: Callable[[dict[str, Any]], tuple[int, dict[str, Any]]]
    ) -> SoapRouter:
        """Reply computed from the request body element: ``handler(body) -> (status, env)``."""
        self.script.setdefault(request_name, []).append(handler)
        return self

    def names(self) -> list[str]:
        return [next(iter(env["Body"])) for env in self.seen]

    def bodies(self, request_name: str) -> list[dict[str, Any]]:
        return [env["Body"][request_name] for env in self.seen if request_name in env["Body"]]

    def __call__(self, request) -> tuple[int, dict[str, str], str]:
        env = json.loads(request.body)
        name = next(iter(env["Body"]))
        with self._lock:
            self.seen.append(env)
            queue = self.script.get(name)
            if not queue:
                return 500, {}, json.dumps(fault("service.UNKNOWN_DOCUMENT", f"unscripted {name}"))
            entry = queue.pop(0) if len(queue) > 1 else queue[0]
        status, reply = entry(env["Body"][name]) if callable(entry) else entry
        return status, {"Content-Type": "application/json"}, json.dumps(reply)


@pytest.fixture
def router() -> SoapRouter:
    return SoapRouter()
