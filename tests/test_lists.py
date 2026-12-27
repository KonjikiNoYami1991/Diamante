"""Distribution lists (M17c): requests shaped as in the SOAP reference 4.36.3 (mocked),
plans and their dry run / execution."""

from __future__ import annotations

import pytest
import responses

from diamante.core.audit import AuditLog
from diamante.core.auth import NS_ADMIN
from diamante.core.i18n import t
from diamante.core.soap import SoapClient
from diamante.core.writes import WriteModeDisabled
from diamante.modules import all_modules, load_builtin_modules
from diamante.modules.accounts.plans import plan_succeeded, run_plan
from diamante.modules.lists import api, plans
from diamante.modules.lists.api import DistList, Owner
from tests.conftest import HOST, PASSWORD, auth_ok, envelope

ADMIN_URL = f"https://{HOST}:6071/service/admin/soap"
DL = "staff@example.org"
DL_ID = "dl-1"


def env(name: str, body: dict) -> dict:
    return envelope(name, body, NS_ADMIN)


def dl_node(members: list[str], **extra) -> dict:
    return {
        "name": DL,
        "id": DL_ID,
        "dlm": [{"_content": m} for m in members],
        "owners": [{"owner": [{"type": "usr", "id": "o1", "name": "boss@example.org"}]}],
        "a": [
            {"n": "displayName", "_content": "Staff"},
            {"n": "zimbraMailAlias", "_content": DL},
            {"n": "zimbraMailAlias", "_content": "team@example.org"},
            {"n": "zimbraHideInGal", "_content": "TRUE"},
        ],
        **extra,
    }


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


def a_list(members=("a@example.org", "b@example.org"), **kw) -> DistList:
    return DistList(
        DL,
        DL_ID,
        members=list(members),
        owners=[Owner("boss@example.org", "o1", "usr")],
        attrs={"zimbraMailAlias": [DL, "team@example.org"], "displayName": ["Staff"]},
        **kw,
    )


# --------------------------------------------------------------------------- api
def test_get_list_pages_members_and_reads_owners(admin_profile, mocked):
    mocked.on(
        "GetDistributionListRequest",
        env(
            "GetDistributionListResponse",
            {"more": True, "total": 3, "dl": [dl_node(["a@example.org", "b@example.org"])]},
        ),
    )
    mocked.on(
        "GetDistributionListRequest",
        env(
            "GetDistributionListResponse",
            {"more": False, "total": 3, "dl": [dl_node(["c@example.org"])]},
        ),
    )
    with client(admin_profile) as c:
        dl = api.get_list(c, DL)
    assert dl.members == ["a@example.org", "b@example.org", "c@example.org"] and dl.total == 3
    assert dl.owners == [Owner("boss@example.org", "o1", "usr")]
    assert dl.aliases == ["team@example.org"] and dl.get("zimbraHideInGal") == "TRUE"
    first, second = mocked.bodies("GetDistributionListRequest")
    assert first == {
        "_jsns": NS_ADMIN,
        "dl": {"by": "name", "_content": DL},
        "limit": api.PAGE_SIZE,
        "offset": 0,
    }
    assert second["offset"] == 2


def test_get_list_rejects_bad_names(admin_profile):
    with pytest.raises(ValueError):
        api.get_list(client(admin_profile), "not a list")


def test_write_request_shapes(writable, mocked):
    mocked.on(
        "CreateDistributionListRequest",
        env("CreateDistributionListResponse", {"dl": [dl_node([])]}),
    )
    for name in ("Delete", "AddDistributionListAlias", "RemoveDistributionListAlias", "Modify"):
        full = name if "Alias" in name else f"{name}DistributionList"
        mocked.on(f"{full}Request", env(f"{full}Response", {}))
    with client(writable) as c:
        created = api.create_list(c, DL, {"displayName": "Staff", "description": "All staff"})
        api.delete_list(c, DL_ID)
        api.add_alias(c, DL_ID, "team@example.org")
        api.remove_alias(c, DL_ID, "team@example.org")
        api.modify_list(c, DL_ID, {"zimbraNotes": "", "zimbraPrefReplyToEnabled": "TRUE"})
    assert created.id == DL_ID
    (create,) = mocked.bodies("CreateDistributionListRequest")
    assert create["name"] == DL and "dynamic" not in create
    assert create["a"] == [
        {"n": "displayName", "_content": "Staff"},
        {"n": "description", "_content": "All staff"},
    ]
    assert mocked.bodies("DeleteDistributionListRequest")[0] == {"_jsns": NS_ADMIN, "id": DL_ID}
    assert mocked.bodies("AddDistributionListAliasRequest")[0]["alias"] == "team@example.org"
    assert mocked.bodies("RemoveDistributionListAliasRequest")[0]["id"] == DL_ID
    assert mocked.bodies("ModifyDistributionListRequest")[0]["a"] == [
        {"n": "zimbraNotes", "_content": ""},  # empty value removes the attribute
        {"n": "zimbraPrefReplyToEnabled", "_content": "TRUE"},
    ]


def test_only_list_properties_are_sent():
    with pytest.raises(ValueError):
        api.attr_elements({"zimbraMailStatus": "disabled"})
    with pytest.raises(ValueError):
        api.modify_list(None, DL_ID, {})  # type: ignore[arg-type]


def test_parse_addresses():
    text = (
        'Ann Smith <ann@example.org>; bob@example.org, BOB@example.org\n"c@example.org"\n'
        '"Rossi, Mario" <mario@example.org>\nnope x@\n - '
    )
    valid, invalid = api.parse_addresses(text)
    assert valid == ["ann@example.org", "bob@example.org", "c@example.org", "mario@example.org"]
    assert invalid == ["nope", "x@"]


# --------------------------------------------------------------------------- plans
def test_plan_members_skips_and_chunks():
    new = [f"u{i}@example.org" for i in range(api.MEMBERS_PER_REQUEST + 5)]
    plan = plans.plan_members(
        a_list(), [*new, "A@example.org", DL], ["b@example.org", "z@example.org"]
    )
    actions = [s.change.action for s in plan.steps]
    assert actions == ["dl.members.add", "dl.members.add", "dl.members.remove"]
    assert plan.steps[0].change.details["members"] == new[: api.MEMBERS_PER_REQUEST]
    assert plan.steps[2].change.details["members"] == ["b@example.org"]
    assert len(plan.steps[0].change.lines) == plans.SHOWN_LINES + 1  # "... and N more"
    assert any(n.startswith(t("dlp.already_member", address="")) for n in plan.notes)
    assert any(n.startswith(t("dlp.itself", address="")) for n in plan.notes)
    assert any(n.startswith(t("dlp.not_member", address="z@")) for n in plan.notes)


def test_dynamic_lists_are_not_edited():
    with pytest.raises(ValueError):
        plans.plan_members(a_list(dynamic=True), ["c@example.org"], [])


def test_plan_aliases_and_properties():
    plan = plans.plan_aliases(
        a_list(), ["new@example.org", "team@example.org"], ["TEAM@example.org", "x@example.org"]
    )
    assert [s.change.action for s in plan.steps] == ["dl.alias.add", "dl.alias.remove"]
    assert plan.steps[1].change.details["alias"] == "team@example.org" and len(plan.notes) == 2

    plan = plans.plan_properties(
        a_list(), {"displayName": "Staff", "description": "All", "zimbraNotes": ""}
    )
    (step,) = plan.steps
    assert step.change.details["attrs"] == {"description": "All"}
    assert t("dl.prop.description") in step.rollback or t("dl.prop.displayName") in step.rollback
    assert plans.plan_properties(a_list(), {"displayName": " Staff "}).steps == []
    with pytest.raises(ValueError):
        plans.plan_properties(a_list(), {"zimbraPrefReplyToAddress": "not-an-address"})


def test_plan_delete_keeps_everything_needed_to_undo(tmp_path, writable):
    plan = plans.plan_delete(a_list())
    (step,) = plan.steps
    assert step.change.details["members"] == ["a@example.org", "b@example.org"]
    assert step.change.details["aliases"] == ["team@example.org"]
    assert step.rollback == t("dlp.delete.undo", name=step.change.target) and plan.notes
    audit = AuditLog(tmp_path / "a.jsonl")
    (result,) = run_plan(None, writable, plan, dry_run=True, audit=audit)
    assert result.result == "dry-run"
    (entry,) = audit.entries()
    assert entry["action"] == "dl.delete" and entry["dry_run"]


def test_plans_need_write_mode(admin_profile, writable, mocked, tmp_path):
    plan = plans.plan_create(DL, {"displayName": "Staff"})
    with pytest.raises(WriteModeDisabled):
        run_plan(client(admin_profile), admin_profile, plan, dry_run=False)
    mocked.on(
        "CreateDistributionListRequest",
        env("CreateDistributionListResponse", {"dl": [dl_node([])]}),
    )
    results = run_plan(
        client(writable), writable, plan, dry_run=False, audit=AuditLog(tmp_path / "a.jsonl")
    )
    assert plan_succeeded(results)
    with pytest.raises(ValueError):
        plans.plan_create(DL, {"zimbraHideInGal": "TRUE"})


def test_module_registered():
    load_builtin_modules()
    info = {m.id: m for m in all_modules()}["lists"]
    assert info.writes and info.requires_admin and info.qt_factory is not None


def test_rename_plan(admin_profile, mocked, tmp_path):
    from diamante.core.audit import AuditLog
    from diamante.modules.accounts import plans as account_plans
    from diamante.modules.lists import plans as own_plans
    from diamante.modules.lists.api import DistList

    found = DistList("staff@example.org", "dl-1")
    assert own_plans.plan_rename(found, found.name.upper()).steps == []  # the same address
    with pytest.raises(ValueError):
        own_plans.plan_rename(found, "not an address")
    plan = own_plans.plan_rename(found, " New.Name@example.org ")
    writable = admin_profile.model_copy(update={"write_mode_enabled": True})
    mocked.on("RenameDistributionListRequest", env("RenameDistributionListResponse", {}))
    audit = AuditLog(tmp_path / "a.jsonl")
    results = account_plans.run_plan(client(writable), writable, plan, dry_run=False, audit=audit)
    assert account_plans.plan_succeeded(results)
    assert mocked.bodies("RenameDistributionListRequest")[0] == {
        "_jsns": NS_ADMIN,
        "id": found.id,
        "newName": "new.name@example.org",
    }
    assert [e["action"] for e in audit.entries()] == ["dl.rename"]


# ------------------------------------------------------------- dynamic lists
def test_dynamic_list_create_and_rule(admin_profile, mocked, tmp_path):
    rule = "ldap:///??sub?(&(objectClass=zimbraAccount)(ou=Sales))"
    assert api.validate_member_url("??sub?(&(objectClass=zimbraAccount)(ou=Sales))") == rule
    assert api.validate_member_url(f" {rule} ") == rule
    for bad in ("", "  ", "ldap:///", "a\nb"):
        with pytest.raises(ValueError):
            api.validate_member_url(bad)

    writable = admin_profile.model_copy(update={"write_mode_enabled": True})
    mocked.on(
        "CreateDistributionListRequest",
        {"Body": {"CreateDistributionListResponse": {
            "dl": [{"name": "sales@example.org", "id": "d9", "dynamic": True}]}}},
    )  # fmt: skip
    mocked.on("ModifyDistributionListRequest", {"Body": {"ModifyDistributionListResponse": {}}})
    audit = AuditLog(tmp_path / "a.jsonl")
    client = SoapClient(writable, lambda: PASSWORD, retry_backoff_s=0)
    plan = plans.plan_create_dynamic("sales@example.org", rule, {"displayName": "Sales"})
    assert rule in "\n".join(plan.steps[0].change.lines)
    assert plan_succeeded(run_plan(client, writable, plan, dry_run=False, audit=audit))
    body = mocked.bodies("CreateDistributionListRequest")[0]
    assert body["_jsns"] == NS_ADMIN and body["dynamic"] == 1
    assert {"n": "memberURL", "_content": rule} in body["a"]
    assert {"n": "zimbraIsACLGroup", "_content": "FALSE"} in body["a"]

    dl = api.DistList("sales@example.org", "d9", dynamic=True, attrs={"memberURL": [rule]})
    assert not plans.plan_member_url(dl, rule).steps  # nothing changes
    new = "ldap:///??sub?(ou=Marketing)"
    change = plans.plan_member_url(dl, "??sub?(ou=Marketing)")
    assert plan_succeeded(run_plan(client, writable, change, dry_run=False, audit=audit))
    assert mocked.bodies("ModifyDistributionListRequest")[0] == {
        "_jsns": NS_ADMIN, "id": "d9", "a": [{"n": "memberURL", "_content": new}],
    }  # fmt: skip
    with pytest.raises(ValueError):
        plans.plan_member_url(api.DistList("staff@example.org", "d1"), new)
