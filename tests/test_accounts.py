"""Accounts module: request shapes, plan building, guards, dry run, audit, CLI."""

from __future__ import annotations

import json

import pytest
import responses
from typer.testing import CliRunner

from diamante.cli.main import app
from diamante.core import secrets
from diamante.core.audit import AuditLog
from diamante.core.auth import NS_ADMIN
from diamante.core.i18n import t
from diamante.core.profiles import ProfileStore
from diamante.core.soap import SoapClient
from diamante.core.writes import WriteModeDisabled
from diamante.modules import all_modules, load_builtin_modules
from diamante.modules.accounts import api, plans, text
from tests.conftest import HOST, PASSWORD, auth_ok, envelope, fault

ADMIN_URL = f"https://{HOST}:6071/service/admin/soap"
USER = "mario.rossi@example.org"
UID = "acc-1234"
runner = CliRunner()


def env(name: str, body: dict) -> dict:
    return envelope(name, body, NS_ADMIN)


def account_env(name: str = USER, **attrs) -> dict:
    a = []
    for k, v in attrs.items():
        for value in v if isinstance(v, list) else [v]:
            a.append({"n": k, "_content": value})
    return env("GetAccountResponse", {"account": [{"name": name, "id": UID, "a": a}]})


def dl_env(name: str, dl_id: str, members: list[str]) -> dict:
    return env(
        "GetDistributionListResponse",
        {
            "more": False,
            "dl": [{"name": name, "id": dl_id, "dlm": [{"_content": m} for m in members]}],
        },
    )


@pytest.fixture
def mocked(router):
    router.on("AuthRequest", auth_ok())
    with responses.RequestsMock(assert_all_requests_are_fired=False) as rsps:
        rsps.add_callback(responses.POST, ADMIN_URL, callback=router)
        yield router


@pytest.fixture
def writable(admin_profile):
    return admin_profile.model_copy(update={"write_mode_enabled": True})


def client(profile) -> SoapClient:
    return SoapClient(profile, lambda: PASSWORD, retry_backoff_s=0)


def acct(**attrs) -> api.Account:
    return api.Account(USER, UID, {k: v if isinstance(v, list) else [v] for k, v in attrs.items()})


# --------------------------------------------------------------------------- api shapes
def test_get_account_and_membership_shapes(admin_profile, mocked):
    mocked.on(
        "GetAccountRequest",
        account_env(zimbraAccountStatus="active", zimbraMailAlias=[USER, "m.rossi@example.org"]),
    )
    mocked.on(
        "GetAccountMembershipRequest",
        env(
            "GetAccountMembershipResponse",
            {
                "dl": [
                    {"name": "all@example.org", "id": "d2", "via": "staff@example.org"},
                    {"name": "staff@example.org", "id": "d1", "dynamic": 0},
                ]
            },
        ),
    )
    c = client(admin_profile)
    a = api.get_account(c, USER)
    assert a.status == "active" and a.aliases == ["m.rossi@example.org"]
    body = mocked.bodies("GetAccountRequest")[0]
    assert body["account"] == {"by": "name", "_content": USER} and body["applyCos"] == 0
    assert "zimbraAccountStatus" in body["attrs"].split(",")
    lists = api.account_membership(c, USER)
    assert [(m.name, m.direct) for m in lists] == [
        ("all@example.org", False),
        ("staff@example.org", True),
    ]


def test_write_request_shapes(admin_profile, mocked):
    for name in (
        "CreateAccount",
        "ModifyAccount",
        "AddAccountAlias",
        "RemoveAccountAlias",
        "AddDistributionListMember",
        "RemoveDistributionListMember",
        "SetPassword",
    ):
        mocked.on(
            f"{name}Request", env(f"{name}Response", {"account": [{"name": USER, "id": UID}]})
        )
    c = client(admin_profile)
    api.create_account(c, USER, "N3w-pass!", {"displayName": "Mario Rossi"})
    api.modify_account(c, UID, {"zimbraHideInGal": "TRUE", "zimbraMailForwardingAddress": []})
    api.add_alias(c, UID, "m.rossi@example.org")
    api.remove_alias(c, UID, "m.rossi@example.org")
    api.add_dl_members(c, "d1", [USER])
    api.remove_dl_members(c, "d1", [USER])
    api.set_password(c, UID, "N3w-pass!")
    b = mocked.bodies
    assert b("CreateAccountRequest")[0] == {
        "_jsns": NS_ADMIN,
        "name": USER,
        "password": "N3w-pass!",
        "a": [{"n": "displayName", "_content": "Mario Rossi"}],
    }
    assert b("ModifyAccountRequest")[0]["a"] == [
        {"n": "zimbraHideInGal", "_content": "TRUE"},
        {"n": "zimbraMailForwardingAddress", "_content": ""},
    ]  # empty value removes
    assert b("AddAccountAliasRequest")[0] == {
        "_jsns": NS_ADMIN,
        "id": UID,
        "alias": "m.rossi@example.org",
    }
    assert b("RemoveDistributionListMemberRequest")[0]["dlm"] == [{"_content": USER}]
    assert b("SetPasswordRequest")[0]["newPassword"] == "N3w-pass!"
    assert all("Retry" not in n for n in mocked.names())


@pytest.mark.usefixtures("english")
def test_unknown_attributes_and_bad_addresses_are_refused():
    with pytest.raises(ValueError, match="not editable"):
        api.attr_list({"zimbraIsAdminAccount": "TRUE"})
    for bad in ("nobody", "a@b@c", "x@example.org,y@example.org", "a @example.org"):
        with pytest.raises(ValueError):
            api.validate_email(bad)


def test_get_distribution_list_by_name_pages(admin_profile, mocked):
    mocked.on(
        "GetDistributionListRequest",
        env(
            "GetDistributionListResponse",
            {
                "more": True,
                "dl": [
                    {
                        "name": "staff@example.org",
                        "id": "d1",
                        "dlm": [{"_content": "a@example.org"}],
                    }
                ],
            },
        ),
    )
    mocked.on("GetDistributionListRequest", dl_env("staff@example.org", "d1", ["b@example.org"]))
    dl = api.get_distribution_list(client(admin_profile), "staff@example.org")
    assert dl.id == "d1" and dl.members == ["a@example.org", "b@example.org"]
    assert mocked.bodies("GetDistributionListRequest")[1]["offset"] == 1


# --------------------------------------------------------------------------- plans
def test_plan_status_and_noop():
    plan = plans.plan_status(acct(zimbraAccountStatus="active"), "locked")
    (step,) = plan.steps
    active, locked = t("account.state.active"), t("account.state.locked")
    status = t("account.attr.zimbraAccountStatus")
    assert step.change.lines == (f"{status}: {active} → {locked}",)  # in words
    assert step.rollback == t("plan.restore", values=f"{status} = {active}")
    assert step.change.details["attrs"] == {"zimbraAccountStatus": "locked"}  # audit: raw
    assert not plans.plan_status(acct(zimbraAccountStatus="locked"), "locked").steps
    with pytest.raises(ValueError):
        plans.plan_status(acct(), "deleted")


def test_plan_aliases_skips_existing_and_missing():
    a = acct(zimbraMailAlias=[USER, "m.rossi@example.org"])
    plan = plans.plan_aliases(
        a, ["m.rossi@example.org", "mr@example.org"], ["nope@example.org", "m.rossi@example.org"]
    )
    assert [s.change.action for s in plan.steps] == ["account.alias.add", "account.alias.remove"]
    assert len(plan.notes) == 2


def test_plan_password_never_exposes_the_password(tmp_path, writable):
    plan = plans.plan_password(acct(), "S3cret-New!", must_change=True)
    text = "\n".join(plan.as_change().describe(1000))
    assert "S3cret-New!" not in text and len(plan.steps) == 2
    audit = AuditLog(tmp_path / "a.jsonl")
    plans.run_plan(None, writable, plan, dry_run=True, audit=audit)
    assert "S3cret-New!" not in (tmp_path / "a.jsonl").read_text(encoding="utf-8")


def test_generate_password():
    pw = plans.generate_password()
    assert len(pw) == plans.GENERATED_PASSWORD_LENGTH
    assert any(c.isupper() for c in pw) and any(c.isdigit() for c in pw)
    assert pw != plans.generate_password()


def test_offboarding_plan(admin_profile, mocked):
    mocked.on(
        "GetAccountMembershipRequest",
        env(
            "GetAccountMembershipResponse",
            {
                "dl": [
                    {"name": "staff@example.org", "id": "d1"},
                    {"name": "all@example.org", "id": "d2", "via": "staff@example.org"},
                    {"name": "dyn@example.org", "id": "d3", "dynamic": 1},
                ]
            },
        ),
    )
    mocked.on(
        "GetDistributionListRequest",
        dl_env("staff@example.org", "d1", ["m.rossi@example.org", "x@example.org"]),
    )
    a = acct(zimbraAccountStatus="active", zimbraMailAlias=["m.rossi@example.org"])
    options = plans.OffboardingOptions(
        forward_to="boss@example.org",
        keep_local_copy=False,
        auto_reply="I left.",
        remove_aliases=True,
        note="ticket 1",
    )
    plan = plans.plan_offboarding(client(admin_profile), a, options)
    summaries = [s.change.summary for s in plan.steps]
    assert summaries == [
        t("plan.status", old=t("account.state.active"), new=t("account.state.locked")),
        t("plan.hide"),
        t("plan.forward_to", address="boss@example.org"),
        t("plan.auto_reply"),
        t("plan.note_add"),
        t("plan.dl.remove", list="staff@example.org"),
        t("plan.alias.remove", alias="m.rossi@example.org"),
    ]
    fwd = plan.steps[2].change.details["attrs"]
    assert fwd == {
        "zimbraPrefMailForwardingAddress": "boss@example.org",
        "zimbraPrefMailLocalDeliveryDisabled": "TRUE",
    }
    # the alias (not the primary name) is the real list member
    assert plan.steps[5].change.details["members"] == ["m.rossi@example.org"]
    assert any("staff@example.org" in n for n in plan.notes)
    assert any(n.startswith("dyn@") for n in plan.notes)
    assert mocked.names().count("GetDistributionListRequest") == 1  # only direct lists


def test_offboarding_rejects_active_status(admin_profile):
    with pytest.raises(ValueError):
        plans.plan_offboarding(
            client(admin_profile),
            acct(),
            plans.OffboardingOptions(status="active", remove_from_lists=False),
        )


# --------------------------------------------------------------------------- run_plan
def test_dry_run_sends_nothing_and_audits_every_step(admin_profile, mocked, tmp_path):
    audit = AuditLog(tmp_path / "a.jsonl")
    plan = plans.plan_aliases(acct(), ["a1@example.org", "a2@example.org"], [])
    results = plans.run_plan(None, admin_profile, plan, dry_run=True, audit=audit)
    assert [r.result for r in results] == ["dry-run", "dry-run"]
    assert mocked.seen == []
    assert [e["dry_run"] for e in audit.entries()] == [True, True]


def test_write_mode_off_refuses_before_any_step(admin_profile, mocked, tmp_path):
    plan = plans.plan_status(acct(zimbraAccountStatus="active"), "locked")
    with pytest.raises(WriteModeDisabled):
        plans.run_plan(
            client(admin_profile),
            admin_profile,
            plan,
            dry_run=False,
            audit=AuditLog(tmp_path / "a.jsonl"),
        )
    assert mocked.seen == []


def test_execution_stops_at_first_failure(writable, mocked, tmp_path):
    mocked.on("AddAccountAliasRequest", env("AddAccountAliasResponse", {}))
    mocked.on("AddAccountAliasRequest", fault("account.ACCOUNT_EXISTS", "exists"), status=500)
    audit = AuditLog(tmp_path / "a.jsonl")
    plan = plans.plan_aliases(acct(), ["a1@example.org", "a2@example.org", "a3@example.org"], [])
    results = plans.run_plan(client(writable), writable, plan, dry_run=False, audit=audit)
    assert [r.result.split(":")[0] for r in results] == ["ok", "error", "not-run"]
    assert not plans.plan_succeeded(results)
    assert mocked.names().count("AddAccountAliasRequest") == 2
    assert [e["result"].split(":")[0] for e in audit.entries()] == ["ok", "error"]


def test_password_policy_message_is_reported(writable, mocked, tmp_path):
    mocked.on(
        "SetPasswordRequest", env("SetPasswordResponse", {"message": [{"_content": "too short"}]})
    )
    plan = plans.plan_password(acct(zimbraPasswordMustChange="TRUE"), "x", must_change=True)
    (result,) = plans.run_plan(
        client(writable), writable, plan, dry_run=False, audit=AuditLog(tmp_path / "a.jsonl")
    )
    assert result.result == "ok" and result.message == "too short"


def test_module_registered():
    load_builtin_modules()
    info = {m.id: m for m in all_modules()}["accounts"]
    assert info.writes and info.requires_admin


# --------------------------------------------------------------------------- CLI
def _save(profile) -> None:
    ProfileStore().add(profile)
    secrets.set_password(profile.id, PASSWORD)


def test_cli_show(admin_profile, mocked):
    _save(admin_profile)
    mocked.on(
        "GetAccountRequest",
        account_env(
            displayName="Mario Rossi",
            zimbraAccountStatus="locked",
            zimbraCOSId="cos-1",
            zimbraHideInGal="TRUE",
        ),
    )
    mocked.on("GetAccountMembershipRequest", env("GetAccountMembershipResponse", {}))
    mocked.on(
        "GetAllCosRequest", env("GetAllCosResponse", {"cos": [{"id": "cos-1", "name": "staff"}]})
    )
    result = runner.invoke(app, ["account", "show", USER, "-p", admin_profile.name])
    assert result.exit_code == 0 and "Mario Rossi" in result.output
    # values in words: labels, the class of service by name, Yes/No, the state
    assert "zimbra" not in result.output and "TRUE" not in result.output
    assert t("account.attr.zimbraCOSId") + ": staff" in result.output
    assert t("account.attr.zimbraHideInGal") + ": " + t("report.yes") in result.output
    assert t("account.state.locked") in result.output
    as_json = runner.invoke(app, ["account", "show", USER, "-p", admin_profile.name, "--json"])
    raw = json.loads(as_json.output)
    assert raw["id"] == UID and raw["attrs"]["zimbraCOSId"] == ["cos-1"]  # JSON stays raw


def test_text_rows_in_words():
    account = api.Account(
        USER,
        UID,
        {
            "zimbraAccountStatus": ["lockout"],
            "zimbraCOSId": ["gone"],
            "zimbraPasswordMustChange": ["FALSE"],
            "zimbraCreateTimestamp": ["20261201083000Z"],
            "zimbraPrefOutOfOfficeFromDate": ["not a date"],
            "zimbraMailAlias": [USER],
        },
    )
    rows = dict(text.rows(account, {}))
    assert rows[t("account.attr.zimbraAccountStatus")] == t("account.state.lockout")
    assert rows[t("account.attr.zimbraCOSId")] == "gone"  # unknown id: shown as it is
    assert rows[t("account.attr.zimbraPasswordMustChange")] == t("report.no")
    assert rows[t("account.attr.zimbraCreateTimestamp")].startswith("2026-12-01 ")
    assert rows[t("account.attr.zimbraPrefOutOfOfficeFromDate")] == "not a date"
    assert all("zimbra" not in label for label in rows)
    assert len(rows) == 5  # aliases have their own line
    missing = dict(text.rows(account, attrs=["displayName"], missing="—"))
    assert missing == {t("account.attr.displayName"): "—"}
    assert text.all_rows(account)[0] == ("ID", UID)
    assert ("zimbraCOSId", "gone") in text.all_rows(account)


def test_every_account_attribute_has_a_label():
    from diamante.core.i18n import load_catalog

    for lang in ("en", "it"):
        keys = load_catalog(lang)
        for attr in api.ACCOUNT_ATTRS:
            if attr not in ("zimbraMailAlias", "zimbraLastLogonTimestamp"):
                assert f"account.attr.{attr}" in keys, (lang, attr)


def test_cli_lock_read_only_and_dry_run(admin_profile, mocked):
    _save(admin_profile)
    mocked.on("GetAccountRequest", account_env(zimbraAccountStatus="active"))
    refused = runner.invoke(app, ["account", "lock", USER, "-p", admin_profile.name, "--yes"])
    assert refused.exit_code == 1 and mocked.seen == []
    dry = runner.invoke(app, ["account", "lock", USER, "-p", admin_profile.name, "--dry-run"])
    assert dry.exit_code == 0, dry.output
    assert f"{t('account.state.active')} → {t('account.state.locked')}" in dry.output
    assert "ModifyAccountRequest" not in mocked.names()  # reads only
    (entry,) = AuditLog().entries()
    assert entry["dry_run"] and entry["action"] == "account.status.locked"


def test_cli_offboard_executes_after_confirmation(writable, mocked):
    _save(writable)
    mocked.on("GetAccountRequest", account_env(zimbraAccountStatus="active"))
    mocked.on("ModifyAccountRequest", env("ModifyAccountResponse", {}))
    args = ["account", "offboard", USER, "-p", writable.name, "--no-remove-lists"]
    refused = runner.invoke(app, args, input="n\n")
    assert refused.exit_code == 1 and "ModifyAccountRequest" not in mocked.names()
    done = runner.invoke(app, args, input="y\n")
    assert done.exit_code == 0, done.output
    assert mocked.names().count("ModifyAccountRequest") == 2  # lock + hide


def test_cli_set_rejects_unknown_attr(writable):
    _save(writable)
    result = runner.invoke(
        app,
        [
            "account",
            "set",
            USER,
            "-p",
            writable.name,
            "--attr",
            "zimbraIsAdminAccount=TRUE",
            "--yes",
        ],
    )
    assert result.exit_code == 2


def test_cli_create_generated_password_shown_once(writable, mocked):
    _save(writable)
    mocked.on(
        "CreateAccountRequest",
        env("CreateAccountResponse", {"account": [{"name": USER, "id": UID}]}),
    )
    result = runner.invoke(
        app,
        [
            "account",
            "create",
            USER,
            "-p",
            writable.name,
            "--generate-password",
            "--display-name",
            "Mario",
            "--yes",
        ],
    )
    assert result.exit_code == 0, result.output
    sent = mocked.bodies("CreateAccountRequest")[0]
    assert sent["password"] in result.output  # shown once to the operator
    assert {"n": "zimbraPasswordMustChange", "_content": "TRUE"} in sent["a"]
    assert sent["password"] not in json.dumps(list(AuditLog().entries()))


def test_rename_and_delete(writable, mocked, tmp_path):
    mocked.on(
        "RenameAccountRequest",
        env("RenameAccountResponse", {"account": [{"name": "x", "id": UID}]}),
    )
    mocked.on("DeleteAccountRequest", env("DeleteAccountResponse", {}))
    account = acct(zimbraMailAlias=["m.rossi@example.org"])
    assert plans.plan_rename(account, USER.upper()).steps == []  # same address
    with pytest.raises(ValueError):
        plans.plan_rename(account, "not an address")
    rename = plans.plan_rename(account, " Mario.Bianchi@example.org ")
    assert rename.account == "mario.bianchi@example.org"
    assert t("plan.rename.note", old=USER) in rename.notes
    delete = plans.plan_delete(account)
    assert "m.rossi@example.org" in "\n".join(delete.steps[0].change.lines)
    assert delete.steps[0].rollback == t("plan.delete.undo")  # says it cannot be undone
    audit = AuditLog(tmp_path / "a.jsonl")
    c = client(writable)
    for plan in (rename, delete):
        results = plans.run_plan(c, writable, plan, dry_run=False, audit=audit)
        assert plans.plan_succeeded(results)
    assert mocked.bodies("RenameAccountRequest")[0] == {
        "_jsns": NS_ADMIN,
        "id": UID,
        "newName": "mario.bianchi@example.org",
    }
    assert mocked.bodies("DeleteAccountRequest")[0] == {"_jsns": NS_ADMIN, "id": UID}
    assert [e["action"] for e in audit.entries()] == ["account.rename", "account.delete"]


# --------------------------------------------------------------------------- features
def test_feature_catalogue_has_words_for_everything():
    from diamante.core.i18n import t
    from diamante.modules.accounts import features

    cat = features.catalog()
    assert len(cat) > 500 and len({f.name for f in cat}) == len(cat)
    for f in cat:
        assert t(f"feat.group.{f.group}") != f"feat.group.{f.group}"
        if f.group == "advanced":  # shown under its own name
            assert not f.labelled, f.name
            continue
        assert f.labelled, f.name
        for value in f.values:
            assert t(f"feat.v.{value}") != f"feat.v.{value}", (f.name, value)
    assert sum(f.group != "advanced" for f in cat) > 400
    # what another form of the card edits, secrets and server-written values stay out
    names = features.names()
    assert not names & api.EDITABLE_ATTRS
    for out in ("userPassword", "zimbraAuthTokens", "zimbraPasswordLockoutLockedTime"):
        assert out not in names
    assert not [n for n in names if n.endswith(("Secret", "PrivateKey", "TokenKey"))]
    # profile data, policies and limits are there, where they may be set
    assert {"telephoneNumber", "company", "zimbraPasswordMinLength"} <= names
    cos = features.names(features.COS)
    assert "zimbraPasswordMinUpperCaseChars" in cos and "telephoneNumber" not in cos
    assert "zimbraPasswordMinLength" not in cos  # on the Policies form of the card
    calendar = next(f for f in cat if f.name == "zimbraFeatureCalendarEnabled")
    assert calendar.type == "boolean" and calendar.default == ("TRUE",)
    # the catalogue's attributes may be changed with ModifyAccount, other ones not
    assert api.attr_list({"zimbraFeatureCalendarEnabled": []}) == [
        {"n": "zimbraFeatureCalendarEnabled", "_content": ""}
    ]
    with pytest.raises(ValueError):
        api.attr_list({"zimbraIsAdminAccount": "TRUE"})


def test_feature_catalogue_follows_the_attribute_table_5_5_0():
    from diamante.modules.accounts import features

    cat = {f.name: f for f in features.catalog()}
    # deprecated since 26.3.0 (the chats are carbonioFeatureWscEnabled now)
    for gone in (
        "carbonioFeatureChatsEnabled",
        "carbonioFeatureChatsAppEnabled",
        "carbonioFeatureMeetingEnabled",
        "carbonioFeatureTeamEnabled",
        "zimbraPrefChatEnabled",
    ):
        assert gone not in cat
    assert cat["carbonioFeatureStoragesEnabled"].default == ("TRUE",)
    assert cat["carbonioOtpWizardFromUntrusted"].type == "boolean"
    assert cat["carbonioPrefTimeFormat"].values == ("12h", "24h")
    # documented in megabytes; 0 = never and -1 = at the time of the event
    assert "(MB)" in cat["carbonioWscMaxAttachmentSize"].label
    assert "(MB)" in cat["carbonioWscMaxRoomPictureSize"].label
    assert "0 mai" in cat["zimbraPrefCalendarApptReminderWarningTime"].label
    end = cat["carbonioOtpGracePeriodEndingTime"]
    assert end.type == "gentime"
    assert end.words("20270115120000Z").startswith("2027-01-15 ")
    assert end.words("not a date") == "not a date"


def test_read_features_in_effect_and_own(admin_profile, mocked):
    from diamante.modules.accounts import features

    mocked.on(
        "GetAccountRequest",
        account_env(zimbraFeatureCalendarEnabled="TRUE", zimbraPrefLocale="it"),
    )
    mocked.on("GetAccountRequest", account_env(zimbraPrefLocale="it"))
    values = features.read(client(admin_profile), USER)
    assert values.effective["zimbraFeatureCalendarEnabled"] == ["TRUE"]
    assert "zimbraFeatureCalendarEnabled" not in values.own
    sent = mocked.bodies("GetAccountRequest")
    assert [b["applyCos"] for b in sent] == [1, 0]
    assert "zimbraFeatureCalendarEnabled" in sent[0]["attrs"].split(",")


# ------------------------------------------------------------- maintenance
def test_mailbox_maintenance(admin_profile, mocked, tmp_path):
    from diamante.core.audit import AuditLog
    from diamante.core.i18n import t
    from diamante.modules.accounts import maintenance

    c = client(admin_profile)
    mocked.on("GetMailboxRequest", env("GetMailboxResponse", {"mbox": [{"mbxid": 7, "s": 2048}]}))
    assert maintenance.mailbox_size(c, UID) == (7, 2048)
    assert mocked.bodies("GetMailboxRequest")[0] == {"_jsns": NS_ADMIN, "mbox": {"id": UID}}
    assert "2 KB" in maintenance.size_words(2048)
    running = {
        "status": "running",
        "progress": [{"numSucceeded": 10, "numFailed": 1, "numRemaining": 5}],
    }
    mocked.on("ReIndexRequest", env("ReIndexResponse", running))
    state = maintenance.reindex(c, UID, "status")
    assert state.remaining == 5 and t("maint.index.running") in state.words()
    assert "5" in state.words()
    assert maintenance.IndexState("odd").words() == t("maint.index.other", status="odd")
    with pytest.raises(ValueError):
        maintenance.reindex(c, UID, "delete")

    account = api.Account("user@example.org", UID, {})
    writable = admin_profile.model_copy(update={"write_mode_enabled": True})
    mocked.on(
        "RecalculateMailboxCountsRequest",
        env("RecalculateMailboxCountsResponse", {"mbox": [{"id": UID, "used": 4096}]}),
    )
    mocked.on("ReIndexRequest", env("ReIndexResponse", {"status": "started"}))
    mocked.on("ReIndexRequest", env("ReIndexResponse", {"status": "cancelled"}))
    audit = AuditLog(tmp_path / "a.jsonl")
    w = client(writable)
    for plan in (
        maintenance.plan_recalculate(account),
        maintenance.plan_reindex(account),
        maintenance.plan_cancel_reindex(account),
    ):
        assert plans.plan_succeeded(plans.run_plan(w, writable, plan, dry_run=False, audit=audit))
    assert [b["action"] for b in mocked.bodies("ReIndexRequest")] == ["status", "start", "cancel"]
    assert mocked.bodies("ReIndexRequest")[1]["mbox"] == {"id": UID}
    assert [e["action"] for e in audit.entries()] == [
        "mailbox.recalculate", "mailbox.reindex", "mailbox.reindex_cancel",
    ]  # fmt: skip
