"""Calendar resources and mailbox access (M17e): requests shaped as in the SOAP reference
4.36.3 (mocked), plans and their dry run / execution."""

from __future__ import annotations

import pytest
import responses

from diamante.core.audit import AuditLog
from diamante.core.auth import NS_ADMIN, NS_MAIL
from diamante.core.i18n import t
from diamante.core.soap import SoapClient
from diamante.core.writes import WriteModeDisabled
from diamante.modules import all_modules, load_builtin_modules
from diamante.modules.accounts import shares
from diamante.modules.accounts.api import Account
from diamante.modules.accounts.plans import plan_succeeded, run_plan
from diamante.modules.audit_reports.api import Share
from diamante.modules.resources import api, plans
from diamante.modules.resources.api import Resource
from tests.conftest import HOST, PASSWORD, auth_ok, envelope

ADMIN_URL = f"https://{HOST}:6071/service/admin/soap"
USER_URL = f"https://{HOST}/service/soap"
ROOM = "room@example.org"
ROOM_ID = "res-1"


def env(name: str, body: dict) -> dict:
    return envelope(name, body, NS_ADMIN)


def node(name: str = ROOM, rid: str = ROOM_ID, **attrs: str) -> dict:
    a = {"displayName": "Meeting room", "zimbraCalResType": "Location", **attrs}
    return {"name": name, "id": rid, "a": [{"n": k, "_content": v} for k, v in a.items()]}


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


def a_room(**attrs: list[str]) -> Resource:
    base = {"displayName": ["Meeting room"], "zimbraCalResType": ["Location"]}
    return Resource(ROOM, ROOM_ID, {**base, **attrs})


# --------------------------------------------------------------------------- api
def test_all_resources_by_domain_sorted(admin_profile, mocked):
    mocked.on(
        "GetAllCalendarResourcesRequest",
        env(
            "GetAllCalendarResourcesResponse",
            {"calresource": [node("van@example.org", "r2"), node(ROOM)]},
        ),
    )
    found = api.all_resources(client(admin_profile), "example.org")
    assert [r.name for r in found] == [ROOM, "van@example.org"]
    assert mocked.bodies("GetAllCalendarResourcesRequest")[0] == {
        "_jsns": NS_ADMIN,
        "domain": {"by": "name", "_content": "example.org"},
    }


def test_get_resource_flags_place_and_defaults(admin_profile, mocked):
    mocked.on(
        "GetCalendarResourceRequest",
        env(
            "GetCalendarResourceResponse",
            {"calresource": node(zimbraCalResBuilding="B", zimbraCalResFloor="2")},
        ),
    )
    room = api.get_resource(client(admin_profile), ROOM)
    body = mocked.bodies("GetCalendarResourceRequest")[0]
    assert body["calresource"] == {"by": "name", "_content": ROOM}
    assert room.type == "Location" and room.place == "B · 2"
    assert room.flag("zimbraCalResAutoAcceptDecline")  # TRUE when not set
    assert not room.flag("zimbraCalResAutoDeclineRecurring")  # FALSE when not set


@pytest.mark.usefixtures("english")
def test_get_resource_not_found(admin_profile, mocked):
    mocked.on("GetCalendarResourceRequest", env("GetCalendarResourceResponse", {}))
    with pytest.raises(ValueError, match="not found"):
        api.get_resource(client(admin_profile), ROOM)


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("zimbraCalResCapacity", "-1"),
        ("zimbraCalResMaxPercentConflictsAllowed", "101"),
        ("zimbraCalResContactEmail", "nobody"),
        ("zimbraCalResAutoAcceptDecline", "yes"),
        ("zimbraPasswordLockoutEnabled", "TRUE"),  # not a resource property here
    ],
)
def test_check_value_refuses(name, value):
    with pytest.raises(ValueError):
        api.check_value(name, value)


def test_create_modify_delete_shapes(admin_profile, mocked):
    mocked.on(
        "CreateCalendarResourceRequest",
        env("CreateCalendarResourceResponse", {"calresource": node()}),
    )
    mocked.on(
        "ModifyCalendarResourceRequest",
        env("ModifyCalendarResourceResponse", {"calresource": node()}),
    )
    mocked.on("DeleteCalendarResourceRequest", env("DeleteCalendarResourceResponse", {}))
    c = client(admin_profile)
    made = api.create_resource(c, ROOM, {"zimbraCalResType": "Location", "displayName": "Room"})
    assert made.id == ROOM_ID
    body = mocked.bodies("CreateCalendarResourceRequest")[0]
    assert body["name"] == ROOM and "password" not in body
    assert {"n": "zimbraCalResType", "_content": "Location"} in body["a"]
    api.modify_resource(c, ROOM_ID, {"zimbraCalResCapacity": "12", "zimbraCalResRoom": ""})
    assert mocked.bodies("ModifyCalendarResourceRequest")[0] == {
        "_jsns": NS_ADMIN,
        "id": ROOM_ID,
        "a": [
            {"n": "zimbraCalResCapacity", "_content": "12"},
            {"n": "zimbraCalResRoom", "_content": ""},
        ],
    }
    api.delete_resource(c, ROOM_ID)
    assert mocked.bodies("DeleteCalendarResourceRequest")[0]["id"] == ROOM_ID
    with pytest.raises(ValueError):
        api.create_resource(c, ROOM, {"zimbraCalResType": "Car", "displayName": "x"})


# --------------------------------------------------------------------------- plans
def test_plan_create_needs_type_and_display_name():
    with pytest.raises(ValueError):
        plans.plan_create(ROOM, "Car", "Room", {})
    with pytest.raises(ValueError):
        plans.plan_create(ROOM, "Location", " ", {})
    plan = plans.plan_create(ROOM, "Location", "Room", {"zimbraCalResCapacity": "8"})
    lines = plan.steps[0].change.lines
    assert f"{t('rsp.type')}: {t('res.type.Location')}" in lines
    assert f"{t('res.prop.zimbraCalResCapacity')}: 8" in lines


def test_plan_properties_only_changes():
    room = a_room(zimbraCalResCapacity=["10"])
    plan = plans.plan_properties(
        room,
        {"displayName": "Meeting room", "zimbraCalResCapacity": "12", "zimbraCalResSite": ""},
    )
    assert len(plan.steps) == 1
    assert plan.steps[0].change.lines == (f"{t('res.prop.zimbraCalResCapacity')}: 10 → 12",)
    assert not plans.plan_properties(room, {"zimbraCalResCapacity": "10"}).steps
    with pytest.raises(ValueError):
        plans.plan_properties(room, {"displayName": ""})


def test_plan_delete_keeps_properties_in_audit_details():
    plan = plans.plan_delete(a_room(zimbraCalResCapacity=["10"], userPassword=["x"]))
    details = plan.steps[0].change.details
    assert details["attrs"]["zimbraCalResCapacity"] == ["10"]
    assert "userPassword" not in details["attrs"]


def test_resource_plans_run_with_write_mode(admin_profile, writable, mocked):
    mocked.on(
        "ModifyCalendarResourceRequest",
        env("ModifyCalendarResourceResponse", {"calresource": node()}),
    )
    plan = plans.plan_properties(a_room(), {"zimbraCalResAutoDeclineIfBusy": "FALSE"})
    with pytest.raises(WriteModeDisabled):
        run_plan(client(admin_profile), admin_profile, plan, dry_run=False, audit=AuditLog())
    dry = run_plan(None, admin_profile, plan, dry_run=True, audit=AuditLog())
    assert [r.result for r in dry] == ["dry-run"]
    assert "ModifyCalendarResourceRequest" not in mocked.names()
    results = run_plan(client(writable), writable, plan, dry_run=False, audit=AuditLog())
    assert plan_succeeded(results)


def test_module_registered():
    load_builtin_modules()
    info = {m.id: m for m in all_modules()}["resources"]
    assert info.requires_admin and info.writes


# --------------------------------------------------------------------------- shares
OFFICE = Account("office@example.org", "acc-1", {"zimbraMailAlias": ["info@example.org"]})


def share(folder: str, who: str, rights: str, gid: str = "g-1", fid: str = "2") -> Share:
    return Share(OFFICE.name, folder, "message", rights, "usr", who, "", False, fid, gid)


def test_normalize_and_levels():
    assert shares.normalize_folder("") == "/" and shares.normalize_folder("Inbox/") == "/Inbox"
    assert shares.level_of("xdiwr") == "edit" and shares.level_of("rw") == ""


def test_plan_shares_refuses_self_and_bad_input():
    with pytest.raises(ValueError):
        shares.plan_shares(OFFICE, [], folder="/Inbox", grantee="info@example.org", level="read")
    with pytest.raises(ValueError):
        shares.plan_shares(OFFICE, [], folder="/Inbox", grantee="a@example.org", level="all")
    with pytest.raises(ValueError):
        shares.plan_shares(OFFICE, [], grantee="a@example.org", grantee_type="pub", level="read")


def test_plan_shares_same_change_and_remove():
    current = [share("/Inbox", "a@example.org", "r")]
    same = shares.plan_shares(
        OFFICE, current, folder="Inbox", grantee="A@example.org", level="read"
    )
    assert not same.steps and t("account.access.level.read") in same.notes[0]
    change = shares.plan_shares(
        OFFICE, current, folder="/Inbox", grantee="a@example.org", level="edit"
    )
    assert change.steps[0].change.lines[0] == t(
        "shp.line.revoke", where="/Inbox", who="a@example.org", level=t("account.access.level.read")
    )
    assert t("shp.delegated", name="office@example.org") in change.steps[0].change.summary
    gone = shares.plan_shares(OFFICE, [], revoke=(current[0],))
    assert not gone.steps and gone.notes[0] == t("shp.gone", who="a@example.org", where="/Inbox")


def test_plan_shares_runs_through_delegated_access(writable, mocked):
    mocked.on(
        "DelegateAuthRequest",
        env(
            "DelegateAuthResponse", {"authToken": [{"_content": "delegated"}], "lifetime": 3600000}
        ),
    )
    mocked.on(
        "FolderActionRequest",
        envelope("FolderActionResponse", {"action": {"id": "1", "op": "grant"}}, NS_MAIL),
    )
    mocked.on(
        "GetFolderRequest",
        envelope("GetFolderResponse", {"folder": [{"id": "2", "name": "Inbox"}]}, NS_MAIL),
    )
    current = [share("/Inbox", "a@example.org", "r")]
    whole = shares.plan_shares(OFFICE, current, folder="/", grantee="b@example.org", level="manage")
    replace = shares.plan_shares(
        OFFICE, current, folder="/Inbox", grantee="a@example.org", level="edit"
    )
    remove = shares.plan_shares(OFFICE, current, revoke=(current[0],))
    c = client(writable)
    for plan in (whole, replace, remove):
        assert plan_succeeded(run_plan(c, writable, plan, dry_run=False, audit=AuditLog()))
    acts = [b["action"] for b in mocked.bodies("FolderActionRequest")]
    assert acts[0] == {
        "op": "grant",
        "id": "1",  # the root folder: the whole mailbox, no GetFolder needed
        "grant": {"perm": "rwidxa", "gt": "usr", "d": "b@example.org"},
    }
    assert acts[1] == {"op": "!grant", "id": "2", "zid": "g-1"}
    assert acts[2]["grant"] == {"perm": "rwidx", "gt": "usr", "d": "a@example.org"}
    assert acts[3] == {"op": "!grant", "id": "2", "zid": "g-1"}
    assert mocked.bodies("GetFolderRequest")[0]["folder"] == {"path": "/Inbox"}
    delegated = mocked.bodies("DelegateAuthRequest")
    assert delegated and delegated[0]["account"]["_content"] == OFFICE.name


def test_rename_plan(admin_profile, mocked, tmp_path):
    from diamante.core.audit import AuditLog
    from diamante.modules.accounts import plans as account_plans
    from diamante.modules.resources import plans as own_plans
    from diamante.modules.resources.api import Resource

    found = Resource("room@example.org", "res-1", {})
    assert own_plans.plan_rename(found, found.name.upper()).steps == []  # the same address
    with pytest.raises(ValueError):
        own_plans.plan_rename(found, "not an address")
    plan = own_plans.plan_rename(found, " New.Name@example.org ")
    writable = admin_profile.model_copy(update={"write_mode_enabled": True})
    mocked.on("RenameCalendarResourceRequest", env("RenameCalendarResourceResponse", {}))
    audit = AuditLog(tmp_path / "a.jsonl")
    results = account_plans.run_plan(client(writable), writable, plan, dry_run=False, audit=audit)
    assert account_plans.plan_succeeded(results)
    assert mocked.bodies("RenameCalendarResourceRequest")[0] == {
        "_jsns": NS_ADMIN,
        "id": found.id,
        "newName": "new.name@example.org",
    }
    assert [e["action"] for e in audit.entries()] == ["resource.rename"]
