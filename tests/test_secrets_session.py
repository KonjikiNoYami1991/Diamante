"""Passwords that a profile does not save: asked once, kept in memory only."""

from __future__ import annotations

import threading

import keyring
import pytest

from diamante.core import secrets
from diamante.core.errors import ConfigError

PID = "00000000-0000-0000-0000-000000000001"


@pytest.fixture(autouse=True)
def clean_session():
    secrets.forget_session()
    secrets.set_asker(None)
    yield
    secrets.forget_session()
    secrets.set_asker(None)


def test_saved_password_wins_and_nothing_is_asked():
    secrets.set_password(PID, "saved")
    secrets.set_asker(lambda _pid: pytest.fail("asked although saved"))
    assert secrets.require_password(PID) == "saved"
    assert secrets.is_saved(PID)


def test_not_saved_without_asker_is_an_error():
    with pytest.raises(ConfigError):
        secrets.require_password(PID)
    assert not secrets.has_password(PID)


def test_asked_once_then_remembered_in_memory_only():
    asked: list[str] = []
    secrets.set_asker(lambda pid: asked.append(pid) or "typed")
    assert secrets.require_password(PID) == "typed"
    assert secrets.require_password(PID) == "typed"
    assert asked == [PID]  # once per session
    assert secrets.has_password(PID) and not secrets.is_saved(PID)
    assert keyring.get_password(secrets.SERVICE_NAME, PID) is None  # never in the keyring
    secrets.forget_session(PID)
    assert not secrets.has_password(PID)


def test_cancelled_question_is_an_error_and_asked_again_next_time():
    answers = iter([None, "second"])
    secrets.set_asker(lambda _pid: next(answers))
    with pytest.raises(ConfigError):
        secrets.require_password(PID)
    assert secrets.require_password(PID) == "second"


def test_empty_session_password_is_refused():
    with pytest.raises(ConfigError):
        secrets.remember_session(PID, "")


def test_gui_asker_from_a_worker_thread(monkeypatch, admin_profile):
    from PySide6.QtWidgets import QApplication, QWidget

    from diamante.core.profiles import ProfileStore
    from diamante.qt import password
    from diamante.qt.app import create_app

    if QApplication.instance() is None:
        create_app([])

    store = ProfileStore()
    store.add(admin_profile)
    shown: list[tuple[str, str]] = []
    monkeypatch.setattr(
        password, "ask_password_dialog", lambda _p, name, user: shown.append((name, user)) or "pw"
    )
    window = QWidget()
    secrets.set_asker(password.PasswordAsker(window, store))
    result: list[str] = []
    worker = threading.Thread(
        target=lambda: result.append(secrets.require_password(admin_profile.id))
    )
    worker.start()
    while worker.is_alive():
        QApplication.processEvents()
        worker.join(0.01)
    assert result == ["pw"] and shown == [(admin_profile.name, admin_profile.username)]
    assert secrets.require_password(admin_profile.id) == "pw" and len(shown) == 1
