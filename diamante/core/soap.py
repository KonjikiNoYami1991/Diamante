"""SoapClient: the only component allowed to talk HTTP to a Carbonio server.

- JSON SOAP envelopes (``_jsns`` namespaces), token in ``Header.context.authToken``.
- Admin profiles use ``/service/admin/soap`` on the admin port, user profiles use
  ``/service/soap`` on the user port. Every request goes to the endpoint of the
  session that was authenticated.
- Token refresh: proactive when ``lifetime`` is about to elapse, reactive on
  ``service.AUTH_EXPIRED`` / ``service.AUTH_REQUIRED``: re-authenticate once (password
  re-read through ``password_provider``, i.e. the keyring) and retry the call once.
- ``csrfTokenSecured`` is never requested, so no CSRF token is expected or sent.
- Idempotent calls are retried on connection errors/timeouts (never on TLS errors).
- Tokens live only in memory and are redacted from every log line.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from typing import Any
from urllib.parse import urljoin, urlsplit

import requests

from diamante import __version__
from diamante.core.auth import (
    NS_ACCOUNT,
    NS_ADMIN,
    AuthResult,
    account_auth_body,
    admin_auth_body,
    parse_auth_response,
)
from diamante.core.errors import (
    AUTH_RETRY_CODES,
    AuthExpired,
    RequestTimeout,
    ServiceFault,
    SoapFault,
    TlsError,
    TransportError,
    fault_from_envelope,
)
from diamante.core.i18n import tr
from diamante.core.profiles import Profile
from diamante.core.redact import redact
from diamante.core.tls import requests_verify

log = logging.getLogger("diamante.soap")

NS_SOAP_CONTEXT = "urn:zimbra"
USER_AGENT = f"Diamante/{__version__}"
REFRESH_MARGIN_S = 60.0
MAX_FETCH_BYTES = 200 * 1024 * 1024
FETCH_CHUNK = 64 * 1024


class SoapClient:
    def __init__(
        self,
        profile: Profile,
        password_provider: Callable[[], str],
        *,
        session: requests.Session | None = None,
        clock: Callable[[], float] = time.monotonic,
        retries: int = 1,
        retry_backoff_s: float = 0.5,
    ) -> None:
        self.profile = profile
        self._password_provider = password_provider
        self._session = session or requests.Session()
        self._session.headers.update({"User-Agent": USER_AGENT})
        self._verify = requests_verify(profile.tls_mode, profile.ca_bundle_path)
        self._clock = clock
        self._retries = max(0, retries)
        self._backoff = retry_backoff_s
        self._auth: AuthResult | None = None
        self._expires_at: float | None = None

    # -- context manager ---------------------------------------------------
    def __enter__(self) -> SoapClient:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def close(self) -> None:
        self._auth = None
        self._expires_at = None
        self._session.close()

    # -- properties ----------------------------------------------------------
    @property
    def is_admin(self) -> bool:
        return self.profile.use_admin

    @property
    def url(self) -> str:
        return self.profile.admin_url if self.is_admin else self.profile.user_url

    @property
    def authenticated(self) -> bool:
        return self._auth is not None

    def fork(self) -> SoapClient:
        """Return a client with its own HTTP session sharing this client's token.

        ``requests.Session`` is not thread-safe: use one fork per worker thread when
        querying several servers in parallel. Logs in first if needed.
        """
        if self._token_stale():
            self.login()
        twin = SoapClient(
            self.profile,
            self._password_provider,
            clock=self._clock,
            retries=self._retries,
            retry_backoff_s=self._backoff,
        )
        twin._auth = self._auth
        twin._expires_at = self._expires_at
        return twin

    # -- auth ------------------------------------------------------------
    def login(self) -> AuthResult:
        """Authenticate with the profile credentials (password from the provider)."""
        password = self._password_provider()
        if self.is_admin:
            body = admin_auth_body(self.profile.username, password)
        else:
            body = account_auth_body(self.profile.username, password)
        del password
        response = self._send("AuthRequest", body, with_token=False, idempotent=False)
        self._auth = parse_auth_response(response)
        if self._auth.lifetime_ms > 0:
            self._expires_at = self._clock() + self._auth.lifetime_ms / 1000.0
        else:
            self._expires_at = None
        log.info("Authenticated to %s as %s", self.profile.host, self.profile.username)
        return self._auth

    def _token_stale(self) -> bool:
        if self._auth is None:
            return True
        if self._expires_at is None:
            return False
        return self._clock() >= self._expires_at - REFRESH_MARGIN_S

    # -- public API ------------------------------------------------------
    def call(
        self,
        request: str,
        namespace: str,
        attrs: dict[str, Any] | None = None,
        *,
        idempotent: bool = True,
        authenticate: bool = True,
        timeout: float | None = None,
    ) -> dict[str, Any]:
        """Send ``<request>`` in ``namespace`` and return the matching Response element.

        ``request`` is the element name, e.g. ``"GetVersionInfoRequest"``. ``timeout``
        overrides the profile timeout for this call (long-polls such as WaitSet).
        """
        body = {"_jsns": namespace, **(attrs or {})}
        if not authenticate:
            return self._send(
                request, body, with_token=False, idempotent=idempotent, timeout=timeout
            )
        if self._token_stale():
            self.login()
        try:
            return self._send(
                request, body, with_token=True, idempotent=idempotent, timeout=timeout
            )
        except AuthExpired as exc:
            if exc.code not in AUTH_RETRY_CODES:
                raise
            log.info("Auth token rejected (%s): re-authenticating once", exc.code)
            self._auth = None
            self.login()
            return self._send(
                request, body, with_token=True, idempotent=idempotent, timeout=timeout
            )

    def fetch(self, url: str, *, max_bytes: int = MAX_FETCH_BYTES) -> bytes:
        """GET a content URL returned by the server (e.g. ``GetMsg`` raw ``content@url``).

        Authenticated with the ``ZM_AUTH_TOKEN`` cookie, as in the REST authentication
        guide. Relative URLs are resolved against the user endpoint; only ``https`` URLs on
        the profile's own host are followed (the token never goes anywhere else), without
        redirects, and the download stops at ``max_bytes``.
        """
        target = urljoin(self.profile.user_url, url)
        parts = urlsplit(target)
        if parts.scheme != "https" or (parts.hostname or "").lower() != self.profile.host.lower():
            raise TransportError(
                tr("Refusing to download from another host: {hostname}", hostname=parts.hostname)
            )
        if self._token_stale():
            self.login()
        for attempt in range(2):
            assert self._auth is not None
            log.debug("REST GET %s", parts.path)
            try:
                with self._session.get(
                    target,
                    cookies={"ZM_AUTH_TOKEN": self._auth.auth_token},
                    timeout=self.profile.timeout,
                    verify=self._verify,
                    stream=True,
                    allow_redirects=False,
                ) as http:
                    if http.status_code in (401, 403) and attempt == 0:
                        self._auth = None
                        self.login()
                        continue
                    if http.status_code != 200:
                        raise TransportError(
                            tr(
                                "HTTP {status_code} from {host} downloading an item",
                                status_code=http.status_code,
                                host=self.profile.host,
                            )
                        )
                    chunks: list[bytes] = []
                    size = 0
                    for chunk in http.iter_content(FETCH_CHUNK):
                        size += len(chunk)
                        if size > max_bytes:
                            raise TransportError(
                                tr(
                                    "Item larger than {max_bytes} bytes: skipped",
                                    max_bytes=max_bytes,
                                )
                            )
                        chunks.append(chunk)
                    return b"".join(chunks)
            except requests.exceptions.SSLError as exc:
                raise TlsError(
                    tr("TLS error talking to {host}: {exc}", host=self.profile.host, exc=exc)
                ) from exc
            except requests.exceptions.RequestException as exc:
                raise TransportError(str(redact(str(exc)))) from exc
        raise TransportError(
            tr("Download refused by {host} (authentication)", host=self.profile.host)
        )

    def get_json(self, url: str, *, missing_ok: bool = False) -> dict[str, Any] | None:
        """GET a JSON object from an administration REST API (``ZM_ADMIN_AUTH_TOKEN``
        cookie). Like :meth:`fetch`: only ``https`` on the profile's own host, without
        redirects. ``missing_ok``: HTTP 404 gives None instead of an error."""
        parts = urlsplit(url)
        host = self.profile.host.strip("[]").lower()
        if parts.scheme != "https" or (parts.hostname or "").lower() != host:
            raise TransportError(
                tr("Refusing to call another host: {hostname}", hostname=parts.hostname)
            )
        if not self.is_admin:
            raise TransportError(tr("This API needs an administrator profile"))
        if self._token_stale():
            self.login()
        for attempt in range(2):
            assert self._auth is not None
            log.debug("REST GET %s", parts.path)
            try:
                http = self._session.get(
                    url,
                    cookies={"ZM_ADMIN_AUTH_TOKEN": self._auth.auth_token},
                    headers={"Accept": "application/json"},
                    timeout=self.profile.timeout,
                    verify=self._verify,
                    allow_redirects=False,
                )
            except requests.exceptions.SSLError as exc:
                raise TlsError(
                    tr("TLS error talking to {host}: {exc}", host=self.profile.host, exc=exc)
                ) from exc
            except requests.exceptions.RequestException as exc:
                raise TransportError(str(redact(str(exc)))) from exc
            if http.status_code == 401 and attempt == 0:
                self.login()
                continue
            break
        if http.status_code == 404 and missing_ok:
            return None
        if http.status_code != 200:
            raise TransportError(
                tr(
                    "HTTP {status_code} from {host}{path}",
                    status_code=http.status_code,
                    host=self.profile.host,
                    path=parts.path,
                )
            )
        try:
            data = http.json()
        except ValueError:
            data = None
        if not isinstance(data, dict):
            raise TransportError(
                tr("{host}{path}: the answer is not JSON", host=self.profile.host, path=parts.path)
            )
        return data

    # -- transport -----------------------------------------------------
    def _envelope(self, request: str, body: dict[str, Any], with_token: bool) -> dict[str, Any]:
        # Only fields documented by the Carbonio guide go in the context header.
        context: dict[str, Any] = {"_jsns": NS_SOAP_CONTEXT}
        if with_token and self._auth is not None:
            context["authToken"] = self._auth.auth_token
        return {"Header": {"context": context}, "Body": {request: body}}

    def _send(
        self,
        request: str,
        body: dict[str, Any],
        *,
        with_token: bool,
        idempotent: bool,
        timeout: float | None = None,
    ) -> dict[str, Any]:
        envelope = self._envelope(request, body, with_token)
        log.debug("SOAP -> %s %s", self.url, redact(envelope))
        attempts = 1 + (self._retries if idempotent else 0)
        last_exc: Exception | None = None
        for attempt in range(attempts):
            try:
                http = self._session.post(
                    self.url,
                    json=envelope,
                    timeout=timeout or self.profile.timeout,
                    verify=self._verify,
                )
                break
            except requests.exceptions.SSLError as exc:
                raise TlsError(
                    tr("TLS error talking to {host}: {exc}", host=self.profile.host, exc=exc)
                ) from exc
            except (requests.exceptions.ConnectionError, requests.exceptions.Timeout) as exc:
                last_exc = exc
                if attempt + 1 < attempts:
                    time.sleep(self._backoff * (attempt + 1))
            except requests.exceptions.RequestException as exc:
                raise TransportError(str(redact(str(exc)))) from exc
        else:
            if isinstance(last_exc, requests.exceptions.ReadTimeout):
                raise RequestTimeout(
                    tr("No answer from {host} in time", host=self.profile.host)
                ) from last_exc
            raise TransportError(
                tr(
                    "Cannot reach {host}: {redact}",
                    host=self.profile.host,
                    redact=redact(str(last_exc)),
                )
            ) from last_exc
        return self._parse(request, http)

    def _parse(self, request: str, http: requests.Response) -> dict[str, Any]:
        try:
            data = http.json()
        except ValueError:
            data = None
        log.debug("SOAP <- HTTP %s %s", http.status_code, redact(data) if data else "<non-JSON>")
        if data is None:
            raise TransportError(
                tr(
                    "HTTP {status_code} from {host}: response is not JSON SOAP",
                    status_code=http.status_code,
                    host=self.profile.host,
                )
            )
        fault = fault_from_envelope(data, http.status_code)
        if fault is not None:
            raise fault
        response_name = request.removesuffix("Request") + "Response"
        body = data.get("Body") if isinstance(data, dict) else None
        result = body.get(response_name) if isinstance(body, dict) else None
        if not isinstance(result, dict):
            if http.status_code >= 400:
                raise TransportError(
                    tr(
                        "HTTP {status_code} from {host}",
                        status_code=http.status_code,
                        host=self.profile.host,
                    )
                )
            raise ServiceFault(
                "",
                tr("Missing {response_name} in server reply", response_name=response_name),
                http.status_code,
            )
        return result


DELEGATION_SECONDS = 3600


class DelegatedClient(SoapClient):
    """Session acting as another account, obtained with ``DelegateAuthRequest`` through an
    admin client. It talks to the user endpoint (``/service/soap``) and, when its token
    expires, asks the admin client for a new one (never uses a password).

    Creating one is "delegated access": callers must go through the write gate.
    """

    def __init__(self, admin: SoapClient, account: str, duration_s: int = DELEGATION_SECONDS):
        if not admin.is_admin:
            raise ValueError(tr("Delegated access needs an admin profile."))
        super().__init__(
            admin.profile,
            _no_password,
            clock=admin._clock,
            retries=admin._retries,
            retry_backoff_s=admin._backoff,
        )
        self._admin = admin
        self.account = account
        self._duration_s = duration_s

    @property
    def is_admin(self) -> bool:
        return False

    @property
    def url(self) -> str:
        return self.profile.user_url

    def login(self) -> AuthResult:
        resp = self._admin.call(
            "DelegateAuthRequest",
            NS_ADMIN,
            {"duration": self._duration_s, "account": {"by": "name", "_content": self.account}},
        )
        result = parse_auth_response(resp)
        # The unit of the response ``lifetime`` is not documented: rely on the duration
        # we asked for (seconds) instead.
        self._auth = AuthResult(auth_token=result.auth_token, lifetime_ms=self._duration_s * 1000)
        self._expires_at = self._clock() + self._duration_s
        log.info("Delegated access to %s", self.account)
        return self._auth

    def fork(self) -> SoapClient:
        raise NotImplementedError(tr("Use one DelegatedClient per thread."))


def _no_password() -> str:
    raise RuntimeError(tr("A delegated session never uses a password."))


def namespace_for_admin(is_admin: bool) -> str:
    return NS_ADMIN if is_admin else NS_ACCOUNT


__all__ = ["DelegatedClient", "SoapClient", "SoapFault", "namespace_for_admin"]
