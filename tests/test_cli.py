from __future__ import annotations

import json
import subprocess
import sys

import responses
from typer.testing import CliRunner

from diamante.cli.main import app
from diamante.core import secrets
from diamante.core.profiles import ProfileStore
from tests.conftest import HOST, PASSWORD, auth_ok, envelope, fault

runner = CliRunner()
ADMIN_URL = f"https://{HOST}:6071/service/admin/soap"


def add_profile(name: str = "lab") -> None:
    result = runner.invoke(
        app,
        [
            "profile",
            "add",
            "--name",
            name,
            "--host",
            HOST,
            "--username",
            "admin@example.org",
            "--user-port",
            "443",
            "--admin-port",
            "6071",
        ],
        input=f"{PASSWORD}\n",
    )
    assert result.exit_code == 0, result.output


def test_help_and_version():
    assert runner.invoke(app, ["--help"]).exit_code == 0
    result = runner.invoke(app, ["version"])
    assert result.exit_code == 0
    assert "Diamante" in result.output and "Zextras" in result.output


def test_profile_add_list_export(tmp_path, memory_keyring):
    assert "diamante profile add" in runner.invoke(app, ["profile", "list"]).output
    add_profile()
    profile = ProfileStore().get("lab")
    assert secrets.get_password(profile.id) == PASSWORD
    listing = runner.invoke(app, ["profile", "list"])
    assert "lab" in listing.output and HOST in listing.output
    assert PASSWORD not in listing.output
    as_json = json.loads(runner.invoke(app, ["profile", "list", "--json"]).output)
    assert as_json[0]["name"] == "lab"
    dest = tmp_path / "exp.json"
    assert runner.invoke(app, ["profile", "export", str(dest)]).exit_code == 0
    assert PASSWORD not in dest.read_text(encoding="utf-8")


def test_profile_add_invalid_host():
    result = runner.invoke(
        app,
        [
            "profile",
            "add",
            "--name",
            "x",
            "--host",
            "https://a/b",
            "--username",
            "u@example.org",
            "--user-port",
            "443",
            "--admin-port",
            "6071",
            "--no-password",
        ],
    )
    assert result.exit_code == 1


def test_profile_remove_deletes_secret(memory_keyring):
    add_profile()
    assert runner.invoke(app, ["profile", "remove", "lab", "--yes"]).exit_code == 0
    assert memory_keyring.store == {}
    assert runner.invoke(app, ["profile", "remove", "lab", "--yes"]).exit_code == 1


@responses.activate
def test_profile_test_ok_and_failure(router):
    add_profile()
    router.on("AuthRequest", auth_ok())
    router.on(
        "GetVersionInfoRequest",
        envelope("GetVersionInfoResponse", {"info": [{"version": "26.9.0"}]}, "urn:zimbraAdmin"),
    )
    responses.add_callback(responses.POST, ADMIN_URL, callback=router)
    result = runner.invoke(app, ["profile", "test", "lab"])
    assert result.exit_code == 0, result.output
    assert "26.9.0" in result.output

    responses.reset()
    responses.add(responses.POST, ADMIN_URL, json=fault("account.AUTH_FAILED"), status=500)
    result = runner.invoke(app, ["profile", "test", "lab"])
    assert result.exit_code == 1


def test_check_missing_profile_returns_unknown():
    for check in ("health", "queue", "quota", "services"):
        result = runner.invoke(app, ["check", check, "--profile", "lab"])
        assert result.exit_code == 3
        assert result.output.startswith(f"{check.upper()} UNKNOWN")


def test_cli_does_not_import_gui():
    code = (
        "import sys, diamante.cli.main; "
        "sys.exit(1 if any(m.startswith(('PySide6', 'shiboken6', 'diamante.qt')) "
        "for m in sys.modules) else 0)"
    )
    assert subprocess.run([sys.executable, "-c", code], check=False).returncode == 0


@responses.activate
def test_password_not_saved_asked_in_terminal_or_unknown(router, memory_keyring, monkeypatch):
    from diamante.cli import main

    add_profile()
    result = runner.invoke(app, ["profile", "forget-password", "lab"])
    assert result.exit_code == 0 and memory_keyring.store == {}
    assert "lab" in runner.invoke(app, ["profile", "list"]).output
    assert runner.invoke(app, ["profile", "forget-password", "nope"]).exit_code == 1
    responses.add_callback(responses.POST, ADMIN_URL, callback=router)
    try:
        # no terminal (monitoring): UNKNOWN, saying the password must be saved
        result = runner.invoke(app, ["check", "health", "--profile", "lab"])
        assert result.exit_code == 3 and result.output.startswith("HEALTH UNKNOWN")
        assert "set-password" in result.output and router.seen == []
        # a terminal: asked once (prompt on stderr), never saved
        monkeypatch.setattr(main, "_stdin_is_terminal", lambda: True)
        router.on("AuthRequest", auth_ok())
        router.on(
            "CheckHealthRequest",
            envelope("CheckHealthResponse", {"healthy": True}, "urn:zimbraAdmin"),
        )
        result = runner.invoke(app, ["check", "health", "--profile", "lab"], input=f"{PASSWORD}\n")
        assert result.exit_code == 0, result.output
        assert result.stdout.strip().startswith("HEALTH OK")  # the summary alone on stdout
        auth = router.bodies("AuthRequest")[0]
        assert PASSWORD in json.dumps(auth) and memory_keyring.store == {}
        # the next run asks again (one process per run); nothing typed: UNKNOWN
        secrets.forget_session()
        result = runner.invoke(app, ["check", "health", "--profile", "lab"], input="\n")
        assert result.exit_code == 3
    finally:
        secrets.set_asker(None)
        secrets.forget_session()


def test_output_survives_a_code_page_without_the_symbol(monkeypatch):
    """A Windows console piped into findstr writes cp1252/cp850: no crash on '≠'."""
    import io

    from diamante.cli.main import safe_streams

    out = io.TextIOWrapper(io.BytesIO(), encoding="cp1252", newline="\n")
    monkeypatch.setattr(sys, "stdout", out)
    monkeypatch.setattr(sys, "stderr", io.TextIOWrapper(io.BytesIO(), encoding="cp850"))
    safe_streams()
    sys.stdout.write("≠ zimbraMailQuota è diverso\n")
    sys.stdout.flush()
    assert out.buffer.getvalue() == "? zimbraMailQuota è diverso\n".encode("cp1252")
