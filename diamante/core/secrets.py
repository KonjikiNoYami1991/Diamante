"""Keyring wrapper: passwords never touch the disk in clear text.

Entries are stored under service ``Diamante`` with the profile **id** (a random UUID) as
username, so the OS credential store does not reveal hosts or account names either.
"""

from __future__ import annotations

import base64
import os

import keyring
from keyring.errors import KeyringError, PasswordDeleteError

from diamante.core.errors import ConfigError

SERVICE_NAME = "Diamante"


def set_password(profile_id: str, password: str) -> None:
    if not password:
        raise ConfigError("Empty password")
    try:
        keyring.set_password(SERVICE_NAME, profile_id, password)
    except KeyringError as exc:
        raise ConfigError(f"Cannot store the password in the OS keyring: {exc}") from exc


def get_password(profile_id: str) -> str | None:
    try:
        return keyring.get_password(SERVICE_NAME, profile_id)
    except KeyringError as exc:
        raise ConfigError(f"Cannot read the password from the OS keyring: {exc}") from exc


def require_password(profile_id: str) -> str:
    password = get_password(profile_id)
    if not password:
        raise ConfigError("No password stored for this profile: set it first")
    return password


def delete_password(profile_id: str) -> None:
    try:
        keyring.delete_password(SERVICE_NAME, profile_id)
    except PasswordDeleteError:
        pass  # nothing stored
    except KeyringError as exc:
        raise ConfigError(f"Cannot delete the password from the OS keyring: {exc}") from exc


def has_password(profile_id: str) -> bool:
    return bool(get_password(profile_id))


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
