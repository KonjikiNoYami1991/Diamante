"""The session used for free/busy: the profile's own account on the user endpoint.

Free/busy is not mailbox content (the server decides what each account may see), so no
delegated access is used: an admin profile logs in as its own account on the user port
with the same credentials from the keyring.
"""

from __future__ import annotations

from collections.abc import Callable

from diamante.core.i18n import tr
from diamante.core.profiles import Profile
from diamante.core.soap import SoapClient
from diamante.modules.accounts.api import validate_email
from diamante.modules.calendar.api import Slot, free_busy
from diamante.modules.calendar.freebusy import Window


def user_side(profile: Profile) -> Profile:
    """The same profile pointed at the user endpoint (an in-memory copy, never saved)."""
    return profile.model_copy(update={"use_admin": False}) if profile.use_admin else profile


def freebusy_client(
    profile: Profile,
    password: Callable[[], str],
    *,
    client_factory: Callable[[Profile, Callable[[], str]], SoapClient] = SoapClient,
) -> SoapClient:
    client = client_factory(user_side(profile), password)
    client.login()
    return client


def read_freebusy(
    profile: Profile,
    password: Callable[[], str],
    people: list[str],
    window: Window,
    *,
    client_factory: Callable[[Profile, Callable[[], str]], SoapClient] = SoapClient,
) -> dict[str, list[Slot]]:
    """Free/busy of ``people`` over the whole window (one request)."""
    if not people:
        raise ValueError(tr("Give at least one account."))
    people = [validate_email(p, "account") for p in people]
    client = freebusy_client(profile, password, client_factory=client_factory)
    try:
        start, end = window.bounds()
        return free_busy(client, people, start, end)
    finally:
        client.close()
