"""Keyring wrapper: passwords never touch the disk in clear text.

Entries are stored under service ``Diamante`` with the profile **id** (a random UUID) as
username, so the OS credential store does not reveal hosts or account names either.
"""

from __future__ import annotations

import base64
import os
import threading
from collections.abc import Callable

import keyring
from keyring.errors import KeyringError, PasswordDeleteError

from diamante.core.errors import ConfigError
from diamante.core.i18n import t, tr

SERVICE_NAME = "Diamante"

# A profile whose password is not saved: the password typed this session, in memory
# only (never on disk, never in the keyring), until forget_session() or the app ends.
_session: dict[str, str] = {}
_session_lock = threading.Lock()
# Asks for a password that is not saved (GUI dialog / CLI prompt); None = cancelled.
Asker = Callable[[str], str | None]
_asker: Asker | None = None


def set_asker(asker: Asker | None) -> None:
    """Install how a password that is not saved is asked (one per process)."""
    global _asker
    _asker = asker


def current_asker() -> Asker | None:
    return _asker


def remember_session(profile_id: str, password: str) -> None:
    """Keep a password for this session only (the profile does not save it)."""
    if not password:
        raise ConfigError(t("password.empty"))
    with _session_lock:
        _session[profile_id] = password


def session_password(profile_id: str) -> str | None:
    with _session_lock:
        return _session.get(profile_id)


def forget_session(profile_id: str | None = None) -> None:
    """Forget the passwords typed this session (one profile, or all)."""
    with _session_lock:
        if profile_id is None:
            _session.clear()
        else:
            _session.pop(profile_id, None)


def set_password(profile_id: str, password: str) -> None:
    if not password:
        raise ConfigError(tr("Empty password"))
    try:
        keyring.set_password(SERVICE_NAME, profile_id, password)
    except KeyringError as exc:
        raise ConfigError(
            tr("Cannot store the password in the OS keyring: {exc}", exc=exc)
        ) from exc


def get_password(profile_id: str) -> str | None:
    try:
        return keyring.get_password(SERVICE_NAME, profile_id)
    except KeyringError as exc:
        raise ConfigError(
            tr("Cannot read the password from the OS keyring: {exc}", exc=exc)
        ) from exc


def is_saved(profile_id: str) -> bool:
    """True when the password is in the OS keyring ("save the password")."""
    return bool(get_password(profile_id))


def require_password(profile_id: str) -> str:
    """The saved password; otherwise the one typed this session; otherwise ask once
    (GUI dialog or terminal prompt) and remember it for this session only."""
    password = get_password(profile_id) or session_password(profile_id)
    if password:
        return password
    if _asker is None:
        raise ConfigError(t("password.not_saved"))
    asked = _asker(profile_id)
    if not asked:
        raise ConfigError(t("password.not_entered"))
    remember_session(profile_id, asked)
    return asked


def delete_password(profile_id: str) -> None:
    try:
        keyring.delete_password(SERVICE_NAME, profile_id)
    except PasswordDeleteError:
        pass  # nothing stored
    except KeyringError as exc:
        raise ConfigError(
            tr("Cannot delete the password from the OS keyring: {exc}", exc=exc)
        ) from exc


def has_password(profile_id: str) -> bool:
    """A password is at hand without asking: saved, or typed this session."""
    return bool(get_password(profile_id) or session_password(profile_id))


def local_key(name: str) -> bytes:
    """A random 32-byte key kept in the OS keyring (created on first use).

    Used for digests that must stay comparable between runs (e.g. snapshots) without
    writing a key to disk. Keyring usernames of profiles are UUIDs, so ``local:`` names
    cannot collide with them.
    """
    username = f"local:{name}"
    stored = get_password(username)
    if stored:
        try:
            key = base64.b64decode(stored, validate=True)
            if len(key) == 32:
                return key
        except ValueError:
            pass  # unreadable: replace it
    key = os.urandom(32)
    set_password(username, base64.b64encode(key).decode("ascii"))
    return key
