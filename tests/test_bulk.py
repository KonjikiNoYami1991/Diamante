"""Bulk module: deny-list, alignment plans, clone, CSV, request shapes, dry run."""

from __future__ import annotations

import re

import pytest
import responses

from diamante.core.audit import AuditLog
from diamante.core.auth import NS_ADMIN, NS_MAIL
from diamante.core.i18n import t
from diamante.core.soap import SoapClient
from diamante.core.writes import WriteModeDisabled
from diamante.modules.accounts.plans import run_plan
from diamante.modules.bulk import align, clone, csvbulk, rules
from diamante.modules.bulk.align import Pick, Sessions, Target
from tests.conftest import HOST, PASSWORD, auth_ok, envelope, fault

ADMIN_URL = f"https://{HOST}:6071/service/admin/soap"
USER_URL = f"https://{HOST}/service/soap"
SRC, DST, DST2 = "anna@example.org", "bruno@example.org", "carla@example.org"

ACCOUNTS = {
    SRC: (
        "id-a",
        {
            "displayName": ["Anna"],
            "zimbraFeatureMailEnabled": ["TRUE"],
            "zimbraZimletAvailableZimlets": ["z1", "z2"],
            "zimbraCOSId": ["cos-staff"],
            "zimbraMailAlias": ["info@example.org"],
            "userPassword": ["{SSHA}x"],
            "zimbraCreateTimestamp": ["20260101000000Z"],
        },
    ),
    DST: (
        "id-b",
        {
            "displayName": ["Bruno"],
            "zimbraFeatureMailEnabled": ["FALSE"],
            "zimbraZimletAvailableZimlets": ["z1"],
            "zimbraMailAlias": ["old@example.org"],
            "zimbraPrefOutOfOfficeReply": ["away"],
        },
    ),
    DST2: ("id-c", {"zimbraZimletAvailableZimlets": ["z3"]}),
}
MEMBERSHIPS = {
    SRC: [
        {"name": "staff@example.org", "id": "dl-s"},
        {"name": "all@example.org", "id": "dl-a", "via": "staff@example.org"},
    ],
    DST: [{"name": "old-team@example.org", "id": "dl-o"}],
    DST2: [],
}
LISTS = {
    "staff@example.org": ("dl-s", [SRC, "x@example.org"]),
    "old-team@example.org": ("dl-o", [DST]),
    "team-a@example.org": ("dl-ta", ["m1@example.org", "m2@example.org"]),
    "team-b@example.org": ("dl-tb", ["m2@example.org", "m3@example.org"]),
}


def adm(name: str, body: dict) -> dict:
    return envelope(name, body, NS_ADMIN)


def attrs_out(attrs: dict) -> list[dict]:
    return [{"n": k, "_content": v} for k, vs in attrs.items() for v in vs]


@pytest.fixture
def directory(router):
    router.on("AuthRequest", auth_ok())

    def get_account(body):
        name = body["account"]["_content"]
        if name not in ACCOUNTS:
            return 500, fault("account.NO_SUCH_ACCOUNT", name)
        aid, attrs = ACCOUNTS[name]
        return 200, adm(
            "GetAccountResponse", {"account": [{"name": name, "id": aid, "a": attrs_out(attrs)}]}
        )

    def membership(body):
        return 200, adm(
            "GetAccountMembershipResponse", {"dl": MEMBERSHIPS[body["account"]["_content"]]}
        )

    def get_dl(body):
        name = body["dl"]["_content"]
        if name not in LISTS:
            return 500, fault("account.NO_SUCH_DISTRIBUTION_LIST", name)
        dl_id, members = LISTS[name]
        return 200, adm(
            "GetDistributionListResponse",
            {
                "more": False,
                "dl": [
                    {
                        "name": name,
                        "id": dl_id,
                        "dlm": [{"_content": m} for m in members],
                        "owners": [{"owner": [{"name": "boss@example.org", "type": "usr"}]}],
                        "a": [
                            {"n": "description", "_content": name[:6]},
                            {"n": "zimbraMailStatus", "_content": "enabled"},
                        ],
                    }
                ],
            },
        )

    def get_cos(body):
        name = body["cos"]["_content"]
        values = {
            "staff": [("zimbraMailQuota", "100"), ("zimbraFeatureCalendarEnabled", "TRUE")],
            "guests": [("zimbraMailQuota", "50")],
        }[name]
        return 200, adm(
            "GetCosResponse",
            {
                "cos": [
                    {
                        "name": name,
                        "id": f"cos-{name}",
                        "a": [{"n": n, "_content": v} for n, v in values],
                    }
                ]
            },
        )

    router.on_call("GetAccountRequest", get_account)
    router.on_call("GetAccountMembershipRequest", membership)
    router.on_call("GetDistributionListRequest", get_dl)
    router.on_call("GetCosRequest", get_cos)
    router.on(
        "GetAllCosRequest",
        adm(
            "GetAllCosResponse",
            {"cos": [{"name": "staff", "id": "cos-staff"}, {"name": "guests", "id": "cos-guests"}]},
        ),
    )
    for req in (
        "ModifyAccountRequest",
        "ModifyCosRequest",
        "ModifyDistributionListRequest",
        "AddAccountAliasRequest",
        "RemoveAccountAliasRequest",
        "AddDistributionListMemberRequest",
        "RemoveDistributionListMemberRequest",
        "CreateAccountRequest",
    ):
        router.on(req, adm(req.replace("Request", "Response"), {}))
    with responses.RequestsMock(assert_all_requests_are_fired=False) as rsps:
        rsps.add_callback(responses.POST, ADMIN_URL, callback=router)
        rsps.add_callback(responses.POST, USER_URL, callback=router)
        yield router


@pytest.fixture
def writable(admin_profile):
    return admin_profile.model_copy(update={"write_mode_enabled": True})


def factory(profile, password):
    return SoapClient(profile, password, retry_backoff_s=0)


def sessions():
    return Sessions(lambda p: PASSWORD, factory)


# --------------------------------------------------------------------------- rules
def test_deny_list():
    assert rules.is_writable("zimbraFeatureMailEnabled")
    assert rules.is_writable("zimbraPasswordMinLength", kind="cos", copying=True)
    for name in (
        "zimbraId",
        "mail",
        "userPassword",
        "zimbraMailAlias",
        "zimbraMailHost",
        "zimbraLastLogonTimestamp",
        "zimbraAuthTokens",
        "",
    ):
        assert not rules.is_writable(name), name
    assert rules.is_writable("displayName") and not rules.is_writable("displayName", copying=True)
    assert not rules.is_writable("zimbraMailForwardingAddress", kind="dl")
    with pytest.raises(ValueError, match=re.escape(t("blk.reason.secret"))):
        rules.check_writable("zimbraTwoFactorAuthSecret")


def test_pick_parse():
    assert Pick.parse("attrs:zimbraZimletAvailableZimlets=z2") == Pick(
        "attrs", "zimbraZimletAvailableZimlets", "z2"
    )
    assert Pick.parse("memberships") == Pick("memberships", "*")
    assert Pick.parse("attrs:a=") == Pick("attrs", "a", "")
    with pytest.raises(ValueError):
        Pick.parse("bogus:x")


# --------------------------------------------------------------------------- align
def test_account_alignment_granular(admin_profile, writable, directory):
    with sessions() as s:
        src, (dst, dst2) = align.read_all(
            s,
            "account",
            Target(admin_profile, SRC),
            [Target(admin_profile, DST), Target(admin_profile, DST2)],
        )
        assert "userPassword" not in src.sections["attrs"]  # secrets never read in
        assert src.sections["attrs"]["zimbraCOSId"] == ["staff"]  # COS by name
        assert src.sections["memberships"]["all@example.org"] == ["via staff@example.org"]
        bodies = directory.bodies("GetAccountRequest")
        assert all(b["applyCos"] == 0 and "attrs" not in b for b in bodies)  # own values
        cmp = align.comparison(src, [dst, dst2])
        assert cmp.differences > 0
        picks = [
            Pick("attrs", "zimbraFeatureMailEnabled"),
            Pick("attrs", "zimbraZimletAvailableZimlets", "z2"),
            Pick("attrs", "zimbraCOSId"),
            Pick("attrs", "displayName"),  # identity: never copied
            Pick("attrs", "zimbraPrefOutOfOfficeReply"),  # only on the receiver: removed
            Pick("memberships"),
            Pick("aliases", "info@example.org"),
        ]
        plans = align.plan_all(s, src, [dst], picks)
    plan = plans[0].plan
    assert plan is not None and not plans[0].error
    summaries = [st.change.summary for st in plan.steps]
    attrs_step = plan.steps[0]
    assert attrs_step.change.details["attrs"] == {
        "zimbraFeatureMailEnabled": ["TRUE"],
        "zimbraZimletAvailableZimlets": ["z1", "z2"],  # one value added, not replaced
        "zimbraCOSId": ["cos-staff"],
        "zimbraPrefOutOfOfficeReply": [],
    }
    name = t("account.attr.displayName")
    assert any(n.startswith(f"{name}: ") and t("blk.reason.identity") in n for n in plan.notes)
    assert t("blk.alias_move", alias="info@example.org", name="anna@example.org") in summaries
    assert t("blk.alias_add", alias="info@example.org", name="bruno@example.org") in summaries
    assert t("onp.list_add", address="bruno@example.org", list="staff@example.org") in summaries
    assert t("plan.dl.remove", list="old-team@example.org") in summaries
    assert t("blk.list_via", list="all@example.org") in plan.notes

    log = AuditLog()
    dry = run_plan(None, admin_profile, plan, dry_run=True, audit=log)
    assert {r.result for r in dry} == {"dry-run"}
    assert "ModifyAccountRequest" not in directory.names()
    with pytest.raises(WriteModeDisabled):
        run_plan(None, admin_profile, plan, dry_run=False)
    with Sessions(lambda p: PASSWORD, factory) as s:
        results = run_plan(s.get(writable), writable, plan, dry_run=False, audit=log)
    assert {r.result for r in results} == {"ok"}
    (mod,) = directory.bodies("ModifyAccountRequest")
    assert mod["id"] == "id-b"
    assert {"n": "zimbraPrefOutOfOfficeReply", "_content": ""} in mod["a"]
    assert {"n": "zimbraCOSId", "_content": "cos-staff"} in mod["a"]
    assert directory.bodies("RemoveAccountAliasRequest")[0] == {
        "_jsns": NS_ADMIN,
        "id": "id-a",
        "alias": "info@example.org",
    }
    assert directory.bodies("AddAccountAliasRequest")[0]["id"] == "id-b"
    assert directory.bodies("AddDistributionListMemberRequest")[0]["id"] == "dl-s"
    assert {"account.dl.remove", "account.dl.add"} <= {e["action"] for e in log.entries()}


@pytest.mark.usefixtures("english")
def test_alignment_guards(admin_profile, directory):
    with sessions() as s:
        src, rec = align.read_all(
            s,
            "account",
            Target(admin_profile, SRC),
            [Target(admin_profile, DST), Target(admin_profile, DST2)],
        )
        with pytest.raises(ValueError, match=re.escape(t("blk.err.alias_one"))):
            align.plan_all(s, src, rec, [Pick("aliases", "info@example.org")])
        with pytest.raises(ValueError, match=re.escape(t("blk.err.rows"))):
            align.plan_all(s, src, rec, [])
        itself = align.plan_all(s, src, [src], [Pick("attrs")])
        assert itself[0].error == t("blk.err.itself", name="anna@example.org")
        wrong = align.plan_all(s, src, rec[:1], [Pick("members")])
        assert "does not apply" in wrong[0].error
        everything = align.plan_all(s, src, rec[1:], [Pick("attrs")])[0].plan
    assert everything is not None
    changed = everything.steps[0].change.details["attrs"]
    # every difference of the section, without identity, timestamps or secrets
    assert "zimbraFeatureMailEnabled" in changed and "displayName" not in changed
    assert not any(k.endswith("Timestamp") or k == "userPassword" for k in changed)
    with pytest.raises(ValueError):
        align.read_all(sessions(), "bogus", Target(admin_profile, SRC), [])


def test_dl_and_cos_alignment(admin_profile, directory):
    with sessions() as s:
        src, (dst,) = align.read_all(
            s,
            "dl",
            Target(admin_profile, "team-a@example.org"),
            [Target(admin_profile, "team-b@example.org")],
        )
        plan = align.plan_all(s, src, [dst], [Pick("members"), Pick("attrs"), Pick("owners")])[0]
        cos_src, (cos_dst,) = align.read_all(
            s, "cos", Target(admin_profile, "staff"), [Target(admin_profile, "guests")]
        )
        cos_plan = align.plan_all(s, cos_src, [cos_dst], [Pick("attrs", "zimbraMailQuota")])[0]
    assert plan.plan is not None
    steps = {st.change.action: st.change for st in plan.plan.steps}
    assert steps["align.dl.members.add"].lines == ("m1@example.org",)
    assert steps["align.dl.members.remove"].lines == ("m3@example.org",)
    assert steps["align.dl.attrs"].details["attrs"] == {"description": ["team-a"]}
    assert t("blk.owners") in plan.plan.notes
    assert cos_plan.plan is not None
    assert cos_plan.plan.steps[0].change.details["attrs"] == {"zimbraMailQuota": ["100"]}
    writable = admin_profile.model_copy(update={"write_mode_enabled": True})
    with sessions() as s:
        run_plan(s.get(writable), writable, cos_plan.plan, dry_run=False, audit=AuditLog())
        run_plan(s.get(writable), writable, plan.plan, dry_run=False, audit=AuditLog())
    assert directory.bodies("ModifyCosRequest")[0]["id"] == {"_content": "cos-guests"}
    assert directory.bodies("ModifyDistributionListRequest")[0]["id"] == "dl-tb"
    assert directory.bodies("RemoveDistributionListMemberRequest")[0]["dlm"] == [
        {"_content": "m3@example.org"}
    ]


def _share(path, gtype, gname, rights, gid, folder="10"):
    return {
        "ownerId": "o",
        "ownerEmail": "o@example.org",
        "ownerName": "O",
        "folderId": folder,
        "folderUuid": "u",
        "folderPath": path,
        "view": "appointment",
        "rights": rights,
        "granteeType": gtype,
        "granteeId": gid,
        "granteeName": gname,
        "granteeDisplayName": gname,
    }


def test_calendar_alignment(admin_profile, directory):
    shares = {
        SRC: [
            _share("/Calendar", "usr", "x@example.org", "r", "g-x"),
            _share("/Calendar", "usr", "y@example.org", "rwidx", "g-y"),
        ],
        DST: [
            _share("/Calendar", "usr", "y@example.org", "r", "g-y", folder="20"),
            _share("/Calendar", "usr", "z@example.org", "r", "g-z", folder="20"),
        ],
    }
    directory.on_call(
        "GetShareInfoRequest",
        lambda b: (200, adm("GetShareInfoResponse", {"share": shares[b["owner"]["_content"]]})),
    )
    directory.on(
        "DelegateAuthRequest",
        adm(
            "DelegateAuthResponse", {"authToken": [{"_content": "delegated"}], "lifetime": 3600000}
        ),
    )
    directory.on(
        "GetFolderRequest",
        envelope("GetFolderResponse", {"folder": [{"id": "20", "name": "Calendar"}]}, NS_MAIL),
    )
    directory.on(
        "FolderActionRequest",
        envelope("FolderActionResponse", {"action": {"id": "20", "op": "grant"}}, NS_MAIL),
    )
    with sessions() as s:
        src, (dst,) = align.read_all(
            s, "calendar", Target(admin_profile, SRC), [Target(admin_profile, DST)]
        )
        plan = align.plan_all(s, src, [dst], [Pick("shares")])[0].plan
    assert plan is not None
    actions = [st.change.action for st in plan.steps]
    assert actions == ["align.calendar.grant", "align.calendar.grant", "align.calendar.revoke"]
    assert t("shp.delegated", name="bruno@example.org") in plan.steps[0].change.summary
    writable = admin_profile.model_copy(update={"write_mode_enabled": True})
    with sessions() as s:
        results = run_plan(s.get(writable), writable, plan, dry_run=False, audit=AuditLog())
    assert {r.result for r in results} == {"ok"}
    acts = [b["action"] for b in directory.bodies("FolderActionRequest")]
    assert {
        "op": "grant",
        "id": "20",
        "grant": {"perm": "r", "gt": "usr", "d": "x@example.org"},
    } in acts
    assert {"op": "!grant", "id": "20", "zid": "g-y"} in acts  # different right: revoke, grant
    assert {
        "op": "grant",
        "id": "20",
        "grant": {"perm": "rwidx", "gt": "usr", "d": "y@example.org"},
    } in acts
    assert {"op": "!grant", "id": "20", "zid": "g-z"} in acts
    assert directory.bodies("GetFolderRequest")[0]["folder"] == {"path": "/Calendar"}
    user_only = admin_profile.model_copy(update={"use_admin": False})
    dst.profile = user_only
    with sessions() as s:
        err = align.plan_all(s, src, [dst], [Pick("shares")])[0]
    assert err.error == t("blk.err.shares_admin")


# --------------------------------------------------------------------------- clone
def test_clone(admin_profile, writable, directory):
    with sessions() as s:
        src = align.read_snapshot(s.get(admin_profile), admin_profile, "account", SRC)
        plan = clone.plan_clone(
            s.get(admin_profile),
            src,
            "new@example.org",
            admin_profile,
            password="Secret-123",
            own={"displayName": "New"},
        )
        picked = clone.plan_clone(
            s.get(admin_profile),
            src,
            "new2@example.org",
            admin_profile,
            password=None,
            attrs=["zimbraFeatureMailEnabled", "mail", "nothere"],
            lists=False,
        )
    create = plan.steps[0].change
    assert create.details["attrs"] == {
        "zimbraFeatureMailEnabled": ["TRUE"],
        "zimbraZimletAvailableZimlets": ["z1", "z2"],
        "zimbraCOSId": ["cos-staff"],
        "displayName": ["New"],
    }
    assert "Secret-123" not in str(create)
    assert f"{t('account.attr.zimbraCOSId')}: staff" in create.lines
    assert [st.change.summary for st in plan.steps[1:]] == [
        t("onp.list_add", address="new@example.org", list="staff@example.org")
    ]
    assert len(picked.steps) == 1 and any("mail" in n for n in picked.notes)
    assert any(n.startswith("nothere: ") for n in picked.notes)
    with sessions() as s:
        run_plan(s.get(writable), writable, plan, dry_run=False, audit=AuditLog())
    body = directory.bodies("CreateAccountRequest")[0]
    assert body["name"] == "new@example.org" and body["password"] == "Secret-123"
    assert {"n": "displayName", "_content": "New"} in body["a"]
    with pytest.raises(ValueError):
        clone.plan_clone(
            None,
            src,
            "x@example.org",
            admin_profile,
            password=None,  # type: ignore[arg-type]
            own={"zimbraId": "x"},
        )


# --------------------------------------------------------------------------- CSV
CSV = (
    "﻿account;description;zimbraMailForwardingAddress[];cos;+alias;-alias;+liste;-liste\n"
    f'{DST};New text;"a@example.org; b@example.org";guests;n1@example.org;old@example.org;'
    "staff@example.org;old-team@example.org\n"
    f"{DST2};(empty);;;;;;\n"
    "\n"
)


@pytest.mark.usefixtures("english")
def test_csv_parse():
    rows = csvbulk.parse_csv(CSV)
    assert [r.line for r in rows] == [2, 3]
    first = rows[0]
    assert first.attrs == {
        "description": ["New text"],
        "zimbraMailForwardingAddress": ["a@example.org", "b@example.org"],
    }
    assert first.cos == "guests" and first.add_aliases == ["n1@example.org"]
    assert first.remove_lists == ["old-team@example.org"]
    assert rows[1].attrs == {"description": []}
    bad = {
        "user,description\n": re.escape(t("csv.err.first")),
        "account,zimbraId\nx@example.org,1\n": re.escape(t("blk.reason.system")),
        "account,userPassword\n": re.escape(t("blk.reason.secret")),
        "account,zimbraCOSId\n": "cos",
        "account,a,a\n": re.escape(t("csv.err.twice_col")),
        f"account,description\n{DST},x\n{DST},y\n": re.escape(
            t("csv.err.twice_row", line=3, account=DST)
        ),
        "account,description\nnot-an-address,x\n": "Invalid",
        f"account\n{DST},x\n": re.escape(t("csv.err.cells", line=2)),
        "account,description\n": re.escape(t("csv.err.no_rows")),
        "": re.escape(t("csv.err.empty")),
    }
    for text, message in bad.items():
        with pytest.raises(ValueError, match=message):
            csvbulk.parse_csv(text)
    assert csvbulk.template().startswith("account,description,cos,+alias")


def test_csv_preview_and_run(admin_profile, writable, directory):
    rows = csvbulk.parse_csv(CSV + "ghost@example.org;x;;;;;;\n" + f"{SRC};;;staff;;;;\n")
    with sessions() as s:
        previews = csvbulk.preview(s.get(admin_profile), rows)
    first, second, ghost, same = previews
    assert first.plan is not None
    actions = [st.change.action for st in first.plan.steps]
    assert actions == [
        "bulk.account.modify",
        "account.alias.add",
        "account.alias.remove",
        "account.dl.add",
        "account.dl.remove",
    ]
    change = first.plan.steps[0].change
    assert change.details["attrs"]["zimbraCOSId"] == ["cos-guests"]
    assert f"{t('account.attr.zimbraCOSId')}: {t('plan.empty')} → guests" in change.lines
    assert second.plan is not None and second.plan.steps == []  # description not set: no-op
    assert ghost.plan is None and "ghost" in ghost.error
    assert same.plan is not None and same.plan.steps == []
    assert same.plan.notes[0] == t("csv.same")
    with sessions() as s:
        results = run_plan(s.get(writable), writable, first.plan, dry_run=False, audit=AuditLog())
    assert {r.result for r in results} == {"ok"}
    mod = directory.bodies("ModifyAccountRequest")[0]
    assert {"n": "zimbraMailForwardingAddress", "_content": "b@example.org"} in mod["a"]


# --------------------------------------------------------------------------- CLI
def test_cli_bulk(admin_profile, writable, directory, tmp_path):
    from typer.testing import CliRunner

    from diamante.cli.main import app
    from diamante.core import secrets
    from diamante.core.profiles import ProfileStore

    cli = CliRunner()
    store = ProfileStore()
    store.add(admin_profile)
    secrets.set_password(admin_profile.id, PASSWORD)
    name = admin_profile.name
    shown = cli.invoke(app, ["bulk", "align", "account", SRC, DST, "-p", name])
    assert shown.exit_code == 0, shown.output
    assert "zimbraFeatureMailEnabled" in shown.output
    assert cli.invoke(app, ["bulk", "align", "bogus", SRC, DST, "-p", name]).exit_code == 2
    bad = cli.invoke(app, ["bulk", "align", "account", SRC, DST, "-p", name, "--pick", "x:y"])
    assert bad.exit_code == 2
    refused = cli.invoke(app, ["bulk", "align", "account", SRC, DST, "-p", name, "--pick", "attrs"])
    assert refused.exit_code == 1 and "lab-admin" in refused.output
    dry = cli.invoke(
        app,
        [
            "bulk",
            "align",
            "account",
            SRC,
            DST,
            DST2,
            "-p",
            name,
            "--dry-run",
            "--pick",
            "attrs:zimbraFeatureMailEnabled",
        ],
    )
    assert dry.exit_code == 0, dry.output
    assert f"[{t('plan.result.dry-run')}]" in dry.output
    assert "ModifyAccountRequest" not in directory.names()
    clone_dry = cli.invoke(
        app,
        [
            "bulk",
            "clone",
            SRC,
            "new@example.org",
            "-p",
            name,
            "--dry-run",
            "--set",
            "displayName=New",
        ],
    )
    assert clone_dry.exit_code == 0, clone_dry.output
    assert t("blk.clone", name="new@example.org", source="anna@example.org") in clone_dry.output
    assert (
        cli.invoke(
            app, ["bulk", "clone", SRC, "n@example.org", "-p", name, "--dry-run", "--set", "oops"]
        ).exit_code
        == 2
    )
    csv_file = tmp_path / "bulk.csv"
    csv_file.write_text(
        f"account,description\n{DST},Hello\nghost@example.org,x\n", encoding="utf-8"
    )
    csv_dry = cli.invoke(app, ["bulk", "csv", str(csv_file), "-p", name, "--dry-run"])
    assert csv_dry.exit_code == 1, csv_dry.output  # the ghost row fails
    assert (
        "ghost@example.org" in csv_dry.output and f"[{t('plan.result.dry-run')}]" in csv_dry.output
    )
    template = cli.invoke(app, ["bulk", "template", "--attr", "zimbraNotes"])
    assert template.output.startswith("account,zimbraNotes,cos")
