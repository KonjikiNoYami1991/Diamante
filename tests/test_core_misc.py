"""Keyring wrapper, audit log, TLS modes, paths, settings, module registry."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from diamante.core import paths, secrets
from diamante.core.audit import AuditEntry, AuditLog
from diamante.core.errors import ConfigError
from diamante.core.settings import AppSettings, load_settings, save_settings
from diamante.core.tls import TlsMode, is_insecure, requests_verify
from diamante.modules import ModuleInfo, enabled_for, register, unregister


# -- secrets -----------------------------------------------------------------
def test_keyring_roundtrip(memory_keyring):
    secrets.set_password("profile-uuid", "pw")
    assert memory_keyring.store == {("Diamante", "profile-uuid"): "pw"}
    assert secrets.get_password("profile-uuid") == "pw"
    assert secrets.has_password("profile-uuid")
    secrets.delete_password("profile-uuid")
    secrets.delete_password("profile-uuid")  # idempotent
    assert secrets.get_password("profile-uuid") is None
    with pytest.raises(ConfigError):
        secrets.require_password("profile-uuid")


def test_empty_password_refused():
    with pytest.raises(ConfigError):
        secrets.set_password("id", "")


# -- audit -------------------------------------------------------------------
def test_audit_append_only_and_redacted(config_dir):
    log = AuditLog()
    log.record(
        AuditEntry(
            action="account.lock",
            target="user@example.org",
            result="ok",
            profile="lab",
            dry_run=True,
            details={"password": "x"},
        )
    )
    log.record(
        AuditEntry(
            action="queue.flush",
            target="mta.example.org",
            result="error",
            profile="lab",
            dry_run=False,
        )
    )
    lines = (config_dir / "audit.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    first = json.loads(lines[0])
    assert first["details"]["password"] == "***REDACTED***"
    assert first["dry_run"] is True and first["timestamp"] and first["actor"]
    assert [e["action"] for e in log.entries()] == ["account.lock", "queue.flush"]


# -- TLS ---------------------------------------------------------------------
def test_tls_modes(tmp_path):
    assert requests_verify(TlsMode.VERIFY) is True
    assert requests_verify("insecure") is False
    assert is_insecure("insecure") and not is_insecure("verify")
    ca = tmp_path / "ca.pem"
    ca.write_text("x", encoding="ascii")
    assert requests_verify(TlsMode.CA_BUNDLE, str(ca)) == str(ca)
    with pytest.raises(ConfigError):
        requests_verify(TlsMode.CA_BUNDLE, str(tmp_path / "missing.pem"))
    with pytest.raises(ConfigError):
        requests_verify(TlsMode.CA_BUNDLE, None)


# -- paths -------------------------------------------------------------------
def test_env_override(config_dir):
    assert paths.config_dir() == config_dir
    assert paths.profiles_file() == config_dir / "profiles.json"


def test_portable_mode(tmp_path, monkeypatch):
    monkeypatch.delenv("DIAMANTE_CONFIG_DIR", raising=False)
    (tmp_path / "portable.flag").write_text("", encoding="ascii")
    monkeypatch.setattr(sys, "argv", [str(tmp_path / "diamante.py")])
    assert paths.is_portable()
    assert paths.config_dir() == tmp_path / "diamante-data"


def _frozen(monkeypatch, exe: Path) -> None:
    monkeypatch.delenv("DIAMANTE_CONFIG_DIR", raising=False)
    monkeypatch.delenv("APPIMAGE", raising=False)
    monkeypatch.delenv("APPDIR", raising=False)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(exe))


def test_portable_flag_beside_the_windows_executable(tmp_path, monkeypatch):
    _frozen(monkeypatch, tmp_path / "Diamante.exe")
    assert not paths.is_portable()
    (tmp_path / "portable.flag").write_text("", encoding="ascii")
    assert paths.config_dir() == tmp_path / "diamante-data"


def test_portable_flag_beside_the_appimage(tmp_path, monkeypatch):
    mount = tmp_path / "mnt" / ".mount_Diamante"
    home = tmp_path / "apps"
    home.mkdir()
    _frozen(monkeypatch, mount / "usr" / "lib" / "diamante" / "Diamante")
    monkeypatch.setenv("APPDIR", str(mount))
    monkeypatch.setenv("APPIMAGE", str(home / "Diamante-1.0.0-linux-x86_64.AppImage"))
    (home / "portable.flag").write_text("", encoding="ascii")
    assert paths.config_dir() == home / "diamante-data"


def test_stray_appimage_variable_is_ignored(tmp_path, monkeypatch):
    # Diamante started from a terminal opened by another AppImage inherits its variables.
    _frozen(monkeypatch, tmp_path / "Diamante")
    monkeypatch.setenv("APPDIR", str(tmp_path / "other-mount"))
    monkeypatch.setenv("APPIMAGE", str(tmp_path / "elsewhere" / "Other.AppImage"))
    (tmp_path / "portable.flag").write_text("", encoding="ascii")
    assert paths.config_dir() == tmp_path / "diamante-data"


def test_portable_flag_beside_the_app_bundle(tmp_path, monkeypatch):
    _frozen(monkeypatch, tmp_path / "Diamante.app" / "Contents" / "MacOS" / "diamante-cli")
    (tmp_path / "portable.flag").write_text("", encoding="ascii")
    assert paths.config_dir() == tmp_path / "diamante-data"
    assert not (tmp_path / "Diamante.app" / "Contents" / "MacOS" / "diamante-data").exists()


# -- settings ----------------------------------------------------------------
def test_settings_roundtrip_and_defaults(config_dir):
    assert load_settings().language == "it"
    save_settings(AppSettings(language="en", theme="high_contrast", last_profile_id="x"))
    loaded = load_settings()
    assert (loaded.language, loaded.theme, loaded.last_profile_id) == ("en", "high_contrast", "x")
    (config_dir / "settings.json").write_text('{"language": "xx", "theme": 5}', encoding="utf-8")
    assert load_settings().language == "it"


# -- module registry -----------------------------------------------------------
def test_registry_filters_by_profile_and_rights():
    admin_only = register(ModuleInfo(id="t_admin", title_key="x", description_key="y"))
    user_ok = register(
        ModuleInfo(id="t_user", title_key="x", description_key="y", requires_admin=False)
    )
    try:
        with pytest.raises(ValueError):
            register(admin_only)
        ids = ["t_admin", "t_user"]
        assert {m.id for m in enabled_for(ids, is_admin=True)} == {"t_admin", "t_user"}
        assert [m.id for m in enabled_for(ids, is_admin=False)] == [user_ok.id]
        assert enabled_for([], is_admin=True) == []
    finally:
        unregister("t_admin")
        unregister("t_user")
