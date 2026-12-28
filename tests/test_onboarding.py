"""Onboarding templates (M17f): address patterns, validation, the per-profile store and
its import/export, the plan built from mocked read-only calls and its execution."""

from __future__ import annotations

import json

import pytest
import responses
import typer
from typer.testing import CliRunner

from diamante.core.audit import AuditLog
from diamante.core.auth import NS_ACCOUNT, NS_ADMIN, NS_MAIL
from diamante.core.errors import DiamanteError
from diamante.core.i18n import t
from diamante.core.soap import SoapClient
from diamante.modules import all_modules, load_builtin_modules
from diamante.modules.accounts.plans import plan_succeeded, run_plan
from diamante.modules.onboarding import plans, templates
from diamante.modules.onboarding.templates import (
    OnboardingTemplate,
    TemplateFileError,
    TemplateStore,
)
from tests.conftest import HOST, PASSWORD, auth_ok, envelope

ADMIN_URL = f"https://{HOST}:6071/service/admin/soap"
USER_URL = f"https://{HOST}/service/soap"
NEW = "nicolo.dangelo@example.org"


def env(name: str, body: dict) -> dict:
    return envelope(name, body, NS_ADMIN)


@pytest.fixture
def mocked(router):
    router.on("AuthRequest", auth_ok())
    with responses.RequestsMock(assert_all_requests_are_fired=False) as rsps:
        rsps.add_callback(responses.POST, ADMIN_URL, callback=router)
        rsps.add_callback(responses.POST, USER_URL, callback=router)
        yield router


@pytest.fixture
def writable(admin_profile):
    return admin_profile.model_copy(update={"write_mode_enabled": True})


def client(profile) -> SoapClient:
    return SoapClient(profile, lambda: PASSWORD, retry_backoff_s=0)


def person(**kw) -> plans.Person:
    return plans.Person("Nicolò", "D'Angelo", **kw)


# --------------------------------------------------------------------------- patterns
def test_address_parts_and_patterns():
    assert templates.address_part("Nicolò") == "nicolo"
    assert templates.address_part("D'Angelo") == "dangelo"
    assert templates.address_part("De Luca") == "deluca"
    assert templates.fill_pattern("{given}.{surname}", "Anna Maria", "Ré") == "annamaria.re"
    assert templates.fill_pattern("{g}{surname}", "Anna", "Rossi") == "arossi"
    assert templates.fill_pattern("{s}.{given}", "Anna", "Rossi") == "r.anna"
    tpl = templates.example()
    assert tpl.address("Nicolò", "D'Angelo") == NEW
    assert tpl.aliases("Nicolò", "D'Angelo") == ["n.dangelo@example.org"]
    with pytest.raises(ValueError):
        templates.fill_pattern("{given}.{surname}", "Anna", "'")  # nothing usable
    for bad in ("{foo}", "plain", "{given}@x", "{given} {surname}"):
        with pytest.raises(ValueError):
            templates.check_pattern(bad)


@pytest.mark.usefixtures("english")
@pytest.mark.parametrize(
    ("extra", "message"),
    [
        ({"attrs": {"userPassword": "x"}}, "userPassword"),
        ({"attrs": {"displayName": "x"}}, "displayName"),
        ({"attrs": {"mail": "x@example.org"}}, "mail"),
        ({"attrs": {"zimbraCOSId": "x"}}, "cos"),
        ({"attrs": {"zimbraPasswordMustChange": "TRUE"}}, "must_change_password"),
        ({"address_pattern": "{foo}"}, "Unknown placeholders"),
        ({"signature": {"name": "s", "html": "{{bogus}}"}}, "Unknown placeholders"),
        ({"signature": {"name": "s"}}, "HTML and/or a text"),
        ({"shares": [{"mailbox": "office@example.org", "level": "all"}]}, "level"),
        ({"lists": ["not an address"]}, "Invalid list"),
        ({"password": "x"}, "Extra inputs"),
    ],
)
def test_template_refusals(extra, message):
    with pytest.raises(TemplateFileError, match=message):
        templates.parse({"name": "T", "domain": "example.org", **extra})


def test_template_normalises():
    tpl = templates.parse(
        {
            "name": " Staff ",
            "domain": "@Example.ORG",
            "lists": ["Staff@example.org", "staff@example.org", ""],
            "alias_patterns": ["{g}.{surname}", "{g}.{surname}"],
            "attrs": {"company": " Example ", "l": ""},
            "shares": [{"mailbox": "Office@example.org", "folder": "Inbox"}],
        }
    )
    assert tpl.name == "Staff"
    assert tpl.domain == "example.org"
    assert tpl.lists == ["staff@example.org"]
    assert tpl.alias_patterns == ["{g}.{surname}"]
    assert tpl.attrs == {"company": "Example"}
    assert tpl.shares[0].mailbox == "office@example.org"
    assert tpl.shares[0].folder == "/Inbox"
    assert tpl.shares[0].level == "read"


# --------------------------------------------------------------------------- store
def test_store_save_rename_remove_export_import(admin_profile, tmp_path):
    store = TemplateStore(admin_profile.id)
    assert store.all() == []
    tpl = templates.example()
    store.save(tpl)
    store.save(tpl.model_copy(update={"description": "changed"}))
    assert [t.description for t in store.all()] == ["changed"]
    store.save(tpl.model_copy(update={"name": "Teachers"}), replace=tpl.name)
    assert [t.name for t in store.all()] == ["Teachers"]
    out = tmp_path / "share.json"
    assert store.export(out) == 1
    raw = out.read_text(encoding="utf-8")
    assert "password" not in raw.lower().replace("must_change_password", "")
    assert json.loads(raw)["version"] == templates.FILE_VERSION
    other = TemplateStore("other-profile")
    assert other.import_file(out) == ["Teachers"]
    assert other.get("teachers").domain == "example.org"
    assert store.remove("teachers") and not store.remove("teachers")
    assert store.all() == []
    with pytest.raises(KeyError):
        store.get("nothing")


@pytest.mark.usefixtures("english")
def test_store_refuses_bad_files(admin_profile, tmp_path):
    store = TemplateStore(admin_profile.id)
    bad = tmp_path / "bad.json"
    for content in ("{", "[]", '{"version": 9, "templates": []}'):
        bad.write_text(content, encoding="utf-8")
        with pytest.raises(TemplateFileError):
            store.import_file(bad)
    bad.write_text(
        json.dumps({"version": 1, "templates": [{"name": "x", "domain": "example.org",
                                                 "attrs": {"userPassword": "s"}}]}),
        encoding="utf-8",
    )  # fmt: skip
    with pytest.raises(TemplateFileError, match="template 1"):
        store.import_file(bad)
    with pytest.raises(ValueError):
        TemplateStore("../escape")


# --------------------------------------------------------------------------- plan
def _reads(router, *, used: bool = False) -> None:
    hit = {"account": [{"name": NEW, "id": "x", "a": []}]} if used else {}
    router.on("SearchDirectoryRequest", env("SearchDirectoryResponse", {"more": False, **hit}))
    router.on(
        "GetAllCosRequest",
        env("GetAllCosResponse", {"cos": [{"name": "default", "id": "cos-1"}]}),
    )
    router.on(
        "GetDistributionListRequest",
        env(
            "GetDistributionListResponse",
            {"more": False, "dl": [{"name": "staff@example.org", "id": "dl-1", "dlm": []}]},
        ),
    )
    router.on(
        "GetAccountRequest",
        env("GetAccountResponse", {"account": [{"name": "office@example.org", "id": "o-1"}]}),
    )
    router.on("GetShareInfoRequest", env("GetShareInfoResponse", {}))


def test_plan_lists_every_step(admin_profile, mocked):
    _reads(mocked)
    tpl = templates.example()
    plan = plans.plan_onboard(
        client(admin_profile), tpl, person(attrs={"title": "Clerk"}), password="Secret-1"
    )
    actions = [s.change.action for s in plan.steps]
    assert actions == [
        "account.create",
        "account.alias.add",
        "account.dl.add",
        "signature.create",
        "account.share.grant",
    ]
    create = plan.steps[0].change
    assert create.target == NEW
    attrs = create.details["attrs"]
    assert attrs["zimbraCOSId"] == "cos-1"
    assert attrs["zimbraPasswordMustChange"] == "TRUE"
    assert attrs["displayName"] == "Nicolò D'Angelo"
    assert attrs["company"] == "Example"
    assert attrs["title"] == "Clerk"
    text = "\n".join(plan.as_change().describe(max_lines=200))
    assert "Secret-1" not in text and "Secret-1" not in json.dumps(create.details)
    assert t("shp.delegated", name="nicolo.dangelo@example.org") in text
    assert "office@example.org" in text
    # the address is checked as owner of mail, alias or uid before anything is planned
    query = mocked.bodies("SearchDirectoryRequest")[0]["query"]
    assert NEW in query


def test_plan_refuses_used_address_missing_cos(admin_profile, mocked):
    _reads(mocked, used=True)
    with pytest.raises(ValueError, match=r"nicolo\.dangelo@example\.org"):
        plans.plan_onboard(client(admin_profile), templates.example(), person(), password="x")
    mocked.script["SearchDirectoryRequest"] = [
        (200, env("SearchDirectoryResponse", {"more": False}))
    ]
    tpl = templates.example().model_copy(update={"cos": "missing"})
    with pytest.raises(ValueError, match="missing"):
        plans.plan_onboard(client(admin_profile), tpl, person(), password="x")
    with pytest.raises(ValueError, match=t("onp.err.names")):
        plans.account_attrs(tpl, plans.Person("", "Rossi"))
    with pytest.raises(ValueError, match="zimbraIsAdminAccount"):
        plans.account_attrs(tpl, plans.Person("A", "B", attrs={"zimbraIsAdminAccount": "TRUE"}))


def test_plan_runs_in_order(writable, mocked):
    _reads(mocked)
    created = {"account": [{"name": NEW, "id": "new-1"}]}
    mocked.on("CreateAccountRequest", env("CreateAccountResponse", created))
    for req in ("AddAccountAliasRequest", "AddDistributionListMemberRequest"):
        mocked.on(req, env(req.replace("Request", "Response"), {}))
    mocked.on(
        "DelegateAuthRequest",
        env("DelegateAuthResponse", {"authToken": [{"_content": "delegated"}], "lifetime": 3600}),
    )
    mocked.on(
        "CreateSignatureRequest",
        envelope("CreateSignatureResponse", {"signature": [{"id": "s1"}]}, NS_ACCOUNT),
    )
    mocked.on("ModifyPrefsRequest", envelope("ModifyPrefsResponse", {}, NS_ACCOUNT))
    mocked.on(
        "GetFolderRequest",
        envelope("GetFolderResponse", {"folder": [{"id": "2", "name": "Inbox"}]}, NS_MAIL),
    )
    mocked.on("FolderActionRequest", envelope("FolderActionResponse", {"action": {}}, NS_MAIL))
    c = client(writable)
    plan = plans.plan_onboard(c, templates.example(), person(), password="Secret-1")
    audit = AuditLog()
    assert plan_succeeded(run_plan(c, writable, plan, dry_run=False, audit=audit))
    created = mocked.bodies("CreateAccountRequest")[0]
    sent = {a["n"]: a["_content"] for a in created["a"]}
    assert sent["company"] == "Example" and sent["zimbraPasswordMustChange"] == "TRUE"
    assert created["name"] == NEW and created["password"] == "Secret-1"
    assert mocked.bodies("AddAccountAliasRequest")[0] == {
        "_jsns": NS_ADMIN,
        "id": "new-1",
        "alias": "n.dangelo@example.org",
    }
    assert mocked.bodies("AddDistributionListMemberRequest")[0]["id"] == "dl-1"
    delegated = [b["account"]["_content"] for b in mocked.bodies("DelegateAuthRequest")]
    assert delegated == [NEW, "office@example.org"]
    sig = mocked.bodies("CreateSignatureRequest")[0]["signature"]
    html = next(c["_content"] for c in sig["content"] if c["type"] == "text/html")
    assert "Nicolò D&#x27;Angelo" in html or "Nicolò D&#39;Angelo" in html
    grant = mocked.bodies("FolderActionRequest")[0]["action"]
    assert grant["grant"] == {"perm": "rwidx", "gt": "usr", "d": NEW}
    logged = audit.path.read_text(encoding="utf-8")
    assert "Secret-1" not in logged


def test_dry_run_sends_no_write(admin_profile, mocked):
    _reads(mocked)
    plan = plans.plan_onboard(
        client(admin_profile), templates.example(), person(), password="Secret-1"
    )
    results = run_plan(None, admin_profile, plan, dry_run=True, audit=AuditLog())
    assert plan_succeeded(results)
    assert not mocked.bodies("CreateAccountRequest")


# --------------------------------------------------------------------------- CLI
@pytest.mark.usefixtures("english")
def test_cli_templates_and_dry_run(admin_profile, mocked, tmp_path, monkeypatch):
    from diamante.cli import onboard_cmd
    from diamante.cli.main import app

    monkeypatch.setattr(onboard_cmd, "_profile", lambda _name: admin_profile)
    monkeypatch.setattr(
        "diamante.cli.accounts_cmd._client", lambda profile: client(profile)
    )  # no keyring
    runner = CliRunner()
    example = runner.invoke(app, ["onboard", "example"])
    assert example.exit_code == 0
    file = tmp_path / "t.json"
    file.write_text(example.output, encoding="utf-8")
    assert runner.invoke(app, ["onboard", "import", str(file), "-p", "x"]).exit_code == 0
    listed = runner.invoke(app, ["onboard", "list", "-p", "x"])
    assert "Office staff" in listed.output
    _reads(mocked)
    result = runner.invoke(
        app,
        ["onboard", "run", "office staff", "--given", "Nicolò", "--surname", "D'Angelo",
         "-p", "x", "--dry-run"],
    )  # fmt: skip
    assert result.exit_code == 0, result.output
    assert t("plan.create", name=NEW) in result.output
    assert "Generated password" not in result.output  # dry run: nothing created
    missing = runner.invoke(
        app, ["onboard", "run", "nope", "--given", "A", "--surname", "B", "-p", "x"]
    )
    assert missing.exit_code == 2


def test_module_registered():
    load_builtin_modules()
    info = {m.id: m for m in all_modules()}["onboarding"]
    assert info.requires_admin and info.writes
    assert isinstance(OnboardingTemplate.model_fields, dict)


def test_cli_password_shown_when_a_later_step_fails(writable, monkeypatch):
    """The password of an account just created is shown even if a later step fails."""
    from diamante.cli import accounts_cmd
    from diamante.core.writes import PlannedChange
    from diamante.modules.accounts.plans import Plan, Step

    monkeypatch.setattr(accounts_cmd, "_client", lambda _profile: client(writable))

    def boom(_c):
        raise DiamanteError("later step failed")

    plan = Plan(
        "p",
        NEW,
        [
            Step(PlannedChange("account.create", NEW, "create"), lambda c: None),
            Step(PlannedChange("account.alias.add", NEW, "alias"), boom),
        ],
    )
    shown: list[str] = []
    with pytest.raises(typer.Exit):
        accounts_cmd._apply(
            writable,
            lambda _c: plan,
            dry_run=False,
            yes=True,
            after=lambda: shown.append("after"),
            after_first=lambda: shown.append("password"),
        )
    assert shown == ["password"]
