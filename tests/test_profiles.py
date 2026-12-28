from __future__ import annotations

import json

import pytest
from pydantic import ValidationError

from diamante.core.errors import ConfigError
from diamante.core.profiles import Profile, ProfileStore
from diamante.core.tls import TlsMode
from tests.conftest import HOST


def make(name="lab", **kw) -> Profile:
    data = {
        "name": name,
        "host": HOST,
        "user_port": 443,
        "admin_port": 6071,
        "username": "admin@example.org",
    }
    data.update(kw)
    return Profile(**data)


def test_defaults_are_safe():
    p = make()
    assert p.tls_mode is TlsMode.VERIFY
    assert p.write_mode_enabled is False
    assert p.admin_url == f"https://{HOST}:6071/service/admin/soap"
    assert p.user_url == f"https://{HOST}/service/soap"


@pytest.mark.parametrize("host", [f"https://{HOST}/", f"  {HOST.upper()} "])
def test_host_normalised(host):
    assert make(host=host).host == HOST


@pytest.mark.parametrize("host", [f"{HOST}:7071", f"{HOST}/service", "bad host", ""])
def test_host_rejected(host):
    with pytest.raises(ValidationError):
        make(host=host)


def test_bracketed_ipv6_allowed():
    assert make(host="[2001:db8::1]").host == "[2001:db8::1]"


def test_ca_bundle_requires_path():
    with pytest.raises(ValidationError):
        make(tls_mode=TlsMode.CA_BUNDLE)


def test_unknown_field_rejected():
    with pytest.raises(ValidationError):
        Profile.model_validate({**make().model_dump(), "password": "x"})


def test_threshold_order():
    with pytest.raises(ValidationError):
        make(thresholds={"quota_warn_pct": 99, "quota_crit_pct": 90})


def test_store_crud_roundtrip(config_dir):
    store = ProfileStore()
    a = store.add(make("Alpha"))
    store.add(make("beta", use_admin=False))
    with pytest.raises(ConfigError):
        store.add(make("ALPHA"))
    reloaded = ProfileStore()
    assert [p.name for p in reloaded.all()] == ["Alpha", "beta"]
    assert reloaded.get("alpha").id == a.id
    assert reloaded.get(a.id).name == "Alpha"
    store.update(a.model_copy(update={"timeout": 10.0}))
    assert ProfileStore().get("Alpha").timeout == 10.0
    store.remove("beta")
    assert [p.name for p in ProfileStore().all()] == ["Alpha"]
    with pytest.raises(ConfigError):
        store.get("beta")


def test_update_name_clash():
    store = ProfileStore()
    store.add(make("one"))
    two = store.add(make("two"))
    with pytest.raises(ConfigError):
        store.update(two.model_copy(update={"name": "One"}))


def test_saved_file_has_no_secrets(config_dir):
    ProfileStore().add(make())
    text = (config_dir / "profiles.json").read_text(encoding="utf-8").lower()
    assert "password" not in text and "authtoken" not in text


def test_export_import(tmp_path):
    store = ProfileStore()
    store.add(make("one"))
    store.add(make("two"))
    dest = tmp_path / "export.json"
    assert store.export_to(dest, ["one"]) == 1
    doc = json.loads(dest.read_text(encoding="utf-8"))
    assert doc["kind"] == "diamante-profiles" and len(doc["profiles"]) == 1

    other = ProfileStore(tmp_path / "other.json")
    imported = other.import_from(dest)
    assert [p.name for p in imported] == ["one"]
    with pytest.raises(ConfigError):
        other.import_from(dest)
    again = other.import_from(dest, overwrite=True)
    assert again[0].id == imported[0].id


@pytest.mark.usefixtures("english")
def test_import_rejects_secrets(tmp_path):
    src = tmp_path / "evil.json"
    doc = {
        "kind": "diamante-profiles",
        "schema_version": 1,
        "profiles": [{**make().model_dump(mode="json"), "password": "x"}],
    }
    src.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(ConfigError, match="secret"):
        ProfileStore(tmp_path / "s.json").import_from(src)


@pytest.mark.parametrize(
    "doc",
    [[], {"kind": "other"}, {"kind": "diamante-profiles", "schema_version": 99, "profiles": []}],
)
def test_import_rejects_foreign_files(tmp_path, doc):
    src = tmp_path / "x.json"
    src.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(ConfigError):
        ProfileStore(tmp_path / "s.json").import_from(src)


def test_corrupt_file_raises_config_error(config_dir):
    config_dir.mkdir(parents=True, exist_ok=True)
    (config_dir / "profiles.json").write_text("{not json", encoding="utf-8")
    with pytest.raises(ConfigError):
        ProfileStore()
