"""Compare module: diff engine, fetchers (mocked), cross-profile runs, export, CLI."""

from __future__ import annotations

import json

import pytest
import responses
from openpyxl import load_workbook
from typer.testing import CliRunner

from diamante.cli.compare_cmd import targets_for
from diamante.cli.main import app
from diamante.core import secrets
from diamante.core.auth import NS_ADMIN
from diamante.core.profiles import Profile, ProfileStore
from diamante.core.soap import SoapClient
from diamante.modules import all_modules, load_builtin_modules
from diamante.modules.audit_reports.writers import write
from diamante.modules.compare import diff, sources
from diamante.modules.compare.diff import DIFFERENT, MISSING, SAME, Entity, compare
from diamante.modules.compare.export import to_report
from diamante.modules.compare.sources import Options, Target, run_comparison
from tests.conftest import HOST, PASSWORD, auth_ok, envelope

ADMIN_URL = f"https://{HOST}:6071/service/admin/soap"
OTHER_HOST = "test.example.org"
OTHER_URL = f"https://{OTHER_HOST}:6071/service/admin/soap"
ALICE = "alice@example.org"
BOB = "bob@example.org"
runner = CliRunner()


def env(name: str, body: dict) -> dict:
    return envelope(name, body, NS_ADMIN)


def a_list(**attrs) -> list[dict]:
    out = []
    for k, v in attrs.items():
        for value in v if isinstance(v, list) else [v]:
            out.append({"n": k, "_content": value})
    return out


def account_reply(name: str, **attrs) -> dict:
    return env(
        "GetAccountResponse",
        {"account": [{"name": name, "id": f"id-{name}", "a": a_list(**attrs)}]},
    )


def membership_reply(*dls: tuple[str, str]) -> dict:
    return env(
        "GetAccountMembershipResponse",
        {"dl": [{"name": n, "id": f"dl-{n}", **({"via": via} if via else {})} for n, via in dls]},
    )


COS_REPLY = env(
    "GetAllCosResponse",
    {
        "cos": [
            {"id": "cos-1", "name": "default", "isDefaultCos": True},
            {"id": "cos-2", "name": "vip"},
        ]
    },
)


def entity(name: str, source: str = "p", **attrs) -> Entity:
    return Entity(
        "account",
        name,
        source,
        {"attrs": {k: v if isinstance(v, list) else [v] for k, v in attrs.items()}},
    )


@pytest.fixture
def mocked(router):
    router.on("AuthRequest", auth_ok())
    with responses.RequestsMock(assert_all_requests_are_fired=False) as rsps:
        rsps.add_callback(responses.POST, ADMIN_URL, callback=router)
        yield router


def password(_profile) -> str:
    return PASSWORD


def factory(profile, pw) -> SoapClient:
    return SoapClient(profile, pw, retry_backoff_s=0)


# --------------------------------------------------------------------------- engine
def test_compare_statuses_and_multivalue_order():
    a = entity(ALICE, zimbraFeatureCalendarEnabled="TRUE", zimbraZimletAvailableZimlets=["b", "a"])
    b = entity(BOB, zimbraFeatureCalendarEnabled="FALSE", zimbraZimletAvailableZimlets=["a", "b"])
    c = entity("carol@example.org", zimbraZimletAvailableZimlets=["a", "b"])
    result = compare([a, b, c])
    rows = {r.key: r for r in result.sections[0].rows}
    assert rows["zimbraFeatureCalendarEnabled"].status == DIFFERENT
    assert rows["zimbraZimletAvailableZimlets"].status == SAME  # order does not matter
    assert rows["zimbraFeatureCalendarEnabled"].values[2] is None
    assert result.differences == 1


def test_missing_status_when_equal_where_present():
    result = compare([entity(ALICE, description="x"), entity(BOB)])
    assert result.sections[0].rows[0].status == MISSING


def test_hidden_keys_and_timestamps_are_counted_not_compared():
    a = entity(ALICE, zimbraId="1", zimbraLastLogonTimestamp="2026", zimbraMailQuota="1")
    b = entity(BOB, zimbraId="2", zimbraLastLogonTimestamp="2025", zimbraMailQuota="1")
    section = compare([a, b], hidden={"attrs": {"zimbraId"}}).sections[0]
    assert [r.key for r in section.rows] == ["zimbraMailQuota"]
    assert section.hidden == 2
    shown = compare([a, b]).sections[0]
    assert {r.key for r in shown.rows} == {
        "zimbraId",
        "zimbraLastLogonTimestamp",
        "zimbraMailQuota",
    }


def test_compare_needs_two_objects_of_one_kind():
    with pytest.raises(ValueError):
        compare([entity(ALICE)])
    cos = Entity("cos", "default", "p", {})
    with pytest.raises(ValueError):
        compare([entity(ALICE), cos])


def test_secrets_masked_compared_by_digest_and_never_displayed():
    masked_a = diff.mask_secrets({"userPassword": ["{SSHA}abc"], "zimbraMailQuota": ["5"]})
    masked_b = diff.mask_secrets({"userPassword": ["{SSHA}xyz"]})
    masked_c = diff.mask_secrets({"userPassword": ["{SSHA}abc"]})
    assert "{SSHA}abc" not in json.dumps(masked_a)
    assert masked_a["zimbraMailQuota"] == ["5"]
    ents = [
        Entity("account", n, "p", {"attrs": m})
        for n, m in ((ALICE, masked_a), (BOB, masked_b), ("c@example.org", masked_c))
    ]
    row = next(r for r in compare(ents).sections[0].rows if r.key == "userPassword")
    assert row.secret and row.status == DIFFERENT
    assert diff.display_values(row) == ["••• 1", "••• 2", "••• 1"]
    assert diff.is_secret_attr("zimbraTwoFactorAuthSecret")
    assert not diff.is_secret_attr("zimbraPasswordMinLength")  # a policy, not a secret


def test_sets_display_check_mark_and_detail():
    a = Entity(
        "account", ALICE, "p", {"memberships": {"all@example.org": [], "it@example.org": []}}
    )
    b = Entity("account", BOB, "p", {"memberships": {"all@example.org": ["via staff@example.org"]}})
    rows = {r.key: r for r in compare([a, b]).sections[0].rows}
    assert diff.display_values(rows["all@example.org"]) == ["✓", "via staff@example.org"]
    assert rows["all@example.org"].status == DIFFERENT
    assert rows["it@example.org"].status == MISSING and not rows["it@example.org"].secret


# --------------------------------------------------------------------------- fetchers
def test_account_comparison_request_shapes_and_cos_names(admin_profile, mocked):
    mocked.on("GetAllCosRequest", COS_REPLY)
    mocked.on(
        "GetAccountRequest",
        account_reply(ALICE, zimbraCOSId="cos-1", zimbraMailAlias=["al@example.org"], zimbraId="x"),
    )
    mocked.on("GetAccountRequest", account_reply(BOB, zimbraCOSId="cos-2", zimbraId="y"))
    mocked.on("GetAccountMembershipRequest", membership_reply(("all@example.org", "")))
    mocked.on(
        "GetAccountMembershipRequest", membership_reply(("all@example.org", "staff@example.org"))
    )
    result = run_comparison(
        "account",
        [Target(admin_profile, ALICE), Target(admin_profile, BOB)],
        password,
        Options(effective=False),
        client_factory=factory,
    )
    body = mocked.bodies("GetAccountRequest")[0]
    assert body["applyCos"] == 0 and "attrs" not in body
    assert body["account"] == {"by": "name", "_content": ALICE}
    assert mocked.names().count("AuthRequest") == 1  # one login per profile
    assert mocked.names().count("GetAllCosRequest") == 1
    sections = {s.id: s for s in result.sections}
    cos_row = next(r for r in sections["attrs"].rows if r.key == "zimbraCOSId")
    assert cos_row.values == (("default",), ("vip",))
    assert all(r.key != "zimbraId" for r in sections["attrs"].rows)  # hidden by default
    assert sections["aliases"].rows[0].key == "al@example.org"
    assert sections["memberships"].rows[0].values == ((), ("via staff@example.org",))


def test_cos_comparison_marks_suppressed_values(admin_profile, mocked):
    def cos(name, quota, pd=False):
        attr = {"n": "zimbraMailQuota", "_content": quota}
        if pd:
            attr = {"n": "zimbraMailQuota", "pd": 1}
        return env("GetCosResponse", {"cos": [{"id": f"c-{name}", "name": name, "a": [attr]}]})

    mocked.on("GetCosRequest", cos("default", "100"))
    mocked.on("GetCosRequest", cos("vip", "", pd=True))
    result = run_comparison(
        "cos",
        [Target(admin_profile, "default"), Target(admin_profile, "vip")],
        password,
        client_factory=factory,
    )
    assert mocked.bodies("GetCosRequest")[0] == {
        "_jsns": NS_ADMIN,
        "cos": {"by": "name", "_content": "default"},
    }
    row = result.sections[0].rows[0]
    assert row.values == (("100",), (sources.SUPPRESSED,))


def test_dl_comparison_pages_members_and_owners(admin_profile, mocked):
    def dl(name, members, more=False, owners=()):
        node = {
            "name": name,
            "id": f"id-{name}",
            "dlm": [{"_content": m} for m in members],
            "owners": [{"owner": [{"name": o, "id": "o", "type": "usr"} for o in owners]}],
            "a": a_list(zimbraMailStatus="enabled", zimbraMailForwardingAddress=members),
        }
        return env("GetDistributionListResponse", {"more": more, "dl": [node]})

    mocked.on("GetDistributionListRequest", dl("a@example.org", [ALICE], more=True, owners=[BOB]))
    mocked.on("GetDistributionListRequest", dl("a@example.org", [BOB]))
    mocked.on("GetDistributionListRequest", dl("b@example.org", [BOB]))
    result = run_comparison(
        "dl",
        [Target(admin_profile, "a@example.org"), Target(admin_profile, "b@example.org")],
        password,
        client_factory=factory,
    )
    bodies = mocked.bodies("GetDistributionListRequest")
    assert [b["offset"] for b in bodies] == [0, 1, 0]
    sections = {s.id: s for s in result.sections}
    members = {r.key: r.status for r in sections["members"].rows}
    assert members == {ALICE: MISSING, BOB: SAME}
    assert sections["owners"].rows[0].key == BOB
    assert all(r.key != "zimbraMailForwardingAddress" for r in sections["attrs"].rows)


def test_cross_profile_comparison_logs_in_on_each_server(admin_profile, router):
    other = Profile(
        name="test-admin",
        host=OTHER_HOST,
        user_port=443,
        admin_port=6071,
        use_admin=True,
        username="admin@example.org",
    )
    other_router = type(router)()
    for r in (router, other_router):
        r.on("AuthRequest", auth_ok())
        r.on("GetAllCosRequest", COS_REPLY)
        r.on("GetAccountMembershipRequest", membership_reply())
    router.on("GetAccountRequest", account_reply(ALICE, zimbraMailQuota="1"))
    other_router.on("GetAccountRequest", account_reply(ALICE, zimbraMailQuota="2"))
    with responses.RequestsMock(assert_all_requests_are_fired=False) as rsps:
        rsps.add_callback(responses.POST, ADMIN_URL, callback=router)
        rsps.add_callback(responses.POST, OTHER_URL, callback=other_router)
        result = run_comparison(
            "account",
            targets_for([ALICE], admin_profile, other),
            password,
            client_factory=factory,
        )
    assert result.cross_source
    assert result.labels() == [f"{ALICE} (lab-admin)", f"{ALICE} (test-admin)"]
    assert result.differences == 1


def test_targets_for_rules(admin_profile):
    other = admin_profile.model_copy(update={"name": "other", "id": "other-id"})
    assert [t.name for t in targets_for([ALICE, BOB], admin_profile, None)] == [ALICE, BOB]
    two = targets_for([ALICE, BOB], admin_profile, other)
    assert [(t.profile.name, t.name) for t in two] == [("lab-admin", ALICE), ("other", BOB)]


# --------------------------------------------------------------------------- export
def test_export_xlsx_and_pdf(tmp_path):
    a = Entity(
        "account",
        ALICE,
        "p",
        {
            "attrs": diff.mask_secrets({"userPassword": ["s1"], "q": ["1"], "z": ["x"]}),
            "aliases": {"al@example.org": []},
        },
    )
    b = Entity(
        "account",
        BOB,
        "p",
        {
            "attrs": diff.mask_secrets({"userPassword": ["s2"], "q": ["2"], "z": ["x"]}),
            "aliases": {},
        },
    )
    report = to_report(compare([a, b]), only_differences=True, host=HOST, profile_name="lab")
    paths = write(report, tmp_path)
    assert {p.suffix for p in paths} == {".xlsx", ".pdf"}
    wb = load_workbook(paths[0] if paths[0].suffix == ".xlsx" else paths[1])
    text = json.dumps(
        [[c.value for c in row] for ws in wb for row in ws.iter_rows()],
        default=str,
        ensure_ascii=False,
    )
    assert ALICE in text and "••• 1" in text and "s1" not in text
    assert '"z"' not in text  # same value, only differences exported


# --------------------------------------------------------------------------- registry + CLI
def test_module_registered_read_only():
    load_builtin_modules()
    info = next(m for m in all_modules() if m.id == "compare")
    assert not info.writes and info.requires_admin


def _save(profile) -> None:
    ProfileStore().add(profile)
    secrets.set_password(profile.id, PASSWORD)


def test_cli_compare_accounts_exit_codes_and_json(admin_profile, mocked):
    _save(admin_profile)
    mocked.on("GetAllCosRequest", COS_REPLY)
    mocked.on("GetAccountMembershipRequest", membership_reply())
    quotas = {ALICE: "1", BOB: "2"}

    def get_account(body):
        name = body["account"]["_content"]
        return 200, account_reply(name, zimbraMailQuota=quotas[name], userPassword="h1")

    mocked.on_call("GetAccountRequest", get_account)
    result = runner.invoke(app, ["compare", "account", ALICE, BOB, "-p", admin_profile.name])
    assert result.exit_code == 1, result.output
    assert "zimbraMailQuota" in result.output and "h1" not in result.output
    as_json = runner.invoke(
        app, ["compare", "account", ALICE, BOB, "-p", admin_profile.name, "--json", "--all"]
    )
    data = json.loads(as_json.output)
    rows = {r["key"]: r for r in data["sections"][0]["rows"]}
    assert rows["userPassword"] == {
        "key": "userPassword",
        "status": "same",
        "values": ["••• 1", "••• 1"],
    }
    assert data["differences"] == 1


def test_cli_compare_identical_exits_zero_and_needs_two(admin_profile, mocked):
    _save(admin_profile)
    mocked.on(
        "GetCosRequest",
        env("GetCosResponse", {"cos": [{"id": "1", "name": "a", "a": a_list(q="1")}]}),
    )
    same = runner.invoke(app, ["compare", "cos", "a", "b", "-p", admin_profile.name])
    assert same.exit_code == 0, same.output
    one = runner.invoke(app, ["compare", "cos", "a", "-p", admin_profile.name])
    assert one.exit_code == 2


def test_cli_compare_rejects_bad_export_format(admin_profile, tmp_path):
    _save(admin_profile)
    result = runner.invoke(
        app,
        [
            "compare",
            "dl",
            "a@example.org",
            "b@example.org",
            "-p",
            admin_profile.name,
            "--export",
            str(tmp_path),
            "--format",
            "docx",
        ],
    )
    assert result.exit_code == 2


def test_resource_and_domain_comparison_request_shapes(admin_profile, mocked):
    def room(name, capacity):
        attrs = a_list(zimbraCalResType="Location", zimbraCalResCapacity=capacity, mail=name)
        return env("GetCalendarResourceResponse", {"calresource": [{"name": name, "a": attrs}]})

    mocked.on("GetCalendarResourceRequest", room("a@example.org", "8"))
    mocked.on("GetCalendarResourceRequest", room("b@example.org", "20"))
    result = run_comparison(
        "resource",
        [Target(admin_profile, "a@example.org"), Target(admin_profile, "b@example.org")],
        password,
        client_factory=factory,
    )
    assert mocked.bodies("GetCalendarResourceRequest")[0] == {
        "_jsns": NS_ADMIN,
        "calresource": {"by": "name", "_content": "a@example.org"},
    }
    rows = {r.key: r for r in result.sections[0].rows}
    assert rows["zimbraCalResCapacity"].status == DIFFERENT
    assert rows["zimbraCalResType"].status == SAME and "mail" not in rows  # identity: hidden

    def domain(name, mech, key):
        attrs = a_list(zimbraAuthMech=mech, zimbraDomainName=name, zimbraSSLPrivateKey=key)
        return env("GetDomainResponse", {"domain": [{"name": name, "a": attrs}]})

    mocked.on("GetDomainRequest", domain("example.org", "ldap", "KEY-ONE"))
    mocked.on("GetDomainRequest", domain("example.net", "zimbra", "KEY-TWO"))
    result = run_comparison(
        "domain",
        [Target(admin_profile, "example.org"), Target(admin_profile, "example.net")],
        password,
        Options(effective=False),
        client_factory=factory,
    )
    assert mocked.bodies("GetDomainRequest")[0] == {
        "_jsns": NS_ADMIN,
        "applyConfig": 0,
        "domain": {"by": "name", "_content": "example.org"},
    }
    rows = {r.key: r for r in result.sections[0].rows}
    assert rows["zimbraAuthMech"].values == (("ldap",), ("zimbra",))
    assert "zimbraDomainName" not in rows
    # the private key is compared by digest and never shown
    assert rows["zimbraSSLPrivateKey"].status == DIFFERENT
    assert "KEY-ONE" not in str(diff.display_values(rows["zimbraSSLPrivateKey"]))


def test_comparison_in_words_labels_values_and_technical_names(tmp_path):
    from diamante.core.i18n import t
    from diamante.modules.compare import words

    # the label of the card, then of the catalogue under its group, else the name
    assert words.label("account", "zimbraCOSId") == t("account.attr.zimbraCOSId")
    assert words.label("account", "zimbraMailQuota") == t("dom.dep.zimbraMailQuota")
    grouped = words.label("account", "zimbraPasswordMinLength")
    assert grouped.endswith(t("feat.zimbraPasswordMinLength")) and words.GROUP_SEP in grouped
    assert words.label("domain", "zimbraGalMode") == t("dom.set.zimbraGalMode")
    assert words.label("account", "notAnAttribute") == "notAnAttribute"
    # values: Yes/No, states, sizes, durations; unknown forms stay as they are
    assert words.value("account", "zimbraHideInGal", "TRUE") == t("report.yes")
    assert words.value("account", "zimbraAccountStatus", "locked") == t("account.state.locked")
    assert words.value("account", "zimbraMailQuota", "26843545600") == "25.00 GB"
    assert words.value("cos", "zimbraMailTrashLifetime", "30d") == t("dom.unit.d", n=30)
    assert words.value("account", "notAnAttribute", "FALSE") == t("report.no")
    assert words.value("account", "notAnAttribute", "abc") == "abc"

    a = Entity(
        "account",
        "a@example.org",
        "p",
        {"attrs": {"zimbraHideInGal": ["TRUE"], "userPassword": ["x"], "zzz": ["1"]}},
    )
    b = Entity(
        "account",
        "b@example.org",
        "p",
        {"attrs": {"zimbraHideInGal": ["FALSE"], "userPassword": ["y"], "zzz": ["2"]}},
    )
    comparison = compare([a, b])
    rows = sorted(comparison.sections[0].rows, key=lambda r: words.sort_key("account", "attrs", r))
    assert rows[0].key == "zimbraHideInGal"  # labelled rows first
    hide = rows[0]
    assert words.cells("account", "attrs", hide) == [t("report.yes"), t("report.no")]
    assert words.cells("account", "attrs", hide, technical=True) == ["TRUE", "FALSE"]
    secret = next(r for r in rows if r.key == "userPassword")
    assert words.cells("account", "attrs", secret) == ["••• 1", "••• 2"]  # never shown
    # the report keeps the technical name in its own column
    report = to_report(comparison, only_differences=True, host=HOST, profile_name="p")
    table = report.tables[0]
    assert table.columns[-1].key == "attr"
    first = table.rows[0]
    assert first["key"] == t("account.attr.zimbraHideInGal") and first["attr"] == "zimbraHideInGal"
    assert first["e0"] == t("report.yes")
    assert write(report, tmp_path)
