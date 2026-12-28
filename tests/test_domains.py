"""Domains and classes of service (M17h): reads from mocked GetAllDomains / GetDomain /
GetAllCos / GetCos / CountAccount / SearchDirectory / GetQuotaUsage, account limits, who
uses a class of service, the ``check domain-limits`` monitoring check and the CLI.
Not yet verified on a real server."""

from __future__ import annotations

import json

import pytest
import responses
from typer.testing import CliRunner

from diamante.core.auth import NS_ADMIN
from diamante.core.soap import SoapClient
from diamante.modules import all_modules, load_builtin_modules
from diamante.modules.domains import api, checks
from diamante.modules.health.checks import Status
from tests.conftest import HOST, PASSWORD, auth_ok, envelope, fault

ADMIN_URL = f"https://{HOST}:6071/service/admin/soap"


def env(name: str, body: dict) -> dict:
    return envelope(name, body, NS_ADMIN)


def obj(name: str, obj_id: str, **attrs) -> dict:
    return {
        "name": name,
        "id": obj_id,
        "a": [
            {"n": k, "_content": v}
            for k, vs in attrs.items()
            for v in ([vs] if isinstance(vs, str) else vs)
        ],
    }


DOMAINS = [
    obj(
        "example.org",
        "d1",
        zimbraDomainStatus="active",
        zimbraDomainType="local",
        zimbraDomainDefaultCOSId="c-std",
        zimbraDomainMaxAccounts="100",
        zimbraDomainCOSMaxAccounts=["c-pro:10", "c-bad:x"],
        zimbraVirtualHostname="mail.example.org",
        zimbraMailDomainQuota="0",
    ),
    obj("example.net", "d2", zimbraDomainStatus="maintenance", zimbraDomainType="local"),
    obj("alias.example.org", "d3", zimbraDomainType="alias", zimbraDomainAliasTargetId="d1"),
]
COS = [
    {"id": "c-def", "name": "default", "isDefaultCos": 1, "a": []},
    obj("standard", "c-std", zimbraPasswordMinLength="10", zimbraMailQuota="0"),
    obj("pro", "c-pro"),
]
COUNTS = {
    "example.org": [
        {"id": "c-std", "name": "standard", "_content": "90"},
        {"id": "c-pro", "name": "pro", "_content": "9"},
    ],
    "example.net": [{"id": "c-def", "name": "default", "_content": "3"}],
}


def count_reply(body: dict) -> tuple[int, dict]:
    domain = body["domain"]["_content"]
    return 200, env("CountAccountResponse", {"cos": COUNTS[domain]})


@pytest.fixture
def mocked(router):
    router.on("AuthRequest", auth_ok())
    with responses.RequestsMock(assert_all_requests_are_fired=False) as rsps:
        rsps.add_callback(responses.POST, ADMIN_URL, callback=router)
        yield router


def overview_script(router, repeat: int = 1):
    for _ in range(repeat):
        router.on("GetAllDomainsRequest", env("GetAllDomainsResponse", {"domain": DOMAINS}))
        router.on("GetAllCosRequest", env("GetAllCosResponse", {"cos": COS}))
        for _d in COUNTS:
            router.on_call("CountAccountRequest", count_reply)
    return router


def client(profile) -> SoapClient:
    return SoapClient(profile, lambda: PASSWORD, retry_backoff_s=0)


# --------------------------------------------------------------------------- model
def test_registered():
    load_builtin_modules()
    info = next(m for m in all_modules() if m.id == "domains")
    assert info.requires_admin and info.writes  # settings and policies (ModifyDomain/Cos)


def test_domain_attributes():
    d = api._domain(DOMAINS[0])
    assert d.status == "active" and d.alias_of is None
    assert d.default_cos_id == "c-std" and d.max_accounts == 100
    assert d.cos_max == {"c-pro": 10}  # malformed value ignored
    assert d.virtual_hosts == ["mail.example.org"]
    alias = api._domain(DOMAINS[2])
    assert alias.alias_of == "d1"
    assert api.Domain("x", "1", {"zimbraDomainMaxAccounts": ["0"]}).max_accounts is None


def test_overview_counts_and_limits(admin_profile, mocked):
    overview_script(mocked)
    with client(admin_profile) as c:
        view = api.overview(c)
    # alias domains are not counted
    assert [b["domain"]["_content"] for b in mocked.bodies("CountAccountRequest")] == [
        "example.net",
        "example.org",
    ]
    assert mocked.bodies("GetAllDomainsRequest")[0]["applyConfig"] == 0
    assert view.counts["example.org"].total == 99
    assert view.default_cos().name == "default"
    by_name = {d.name: d for d in view.domains}
    org, net = by_name["example.org"], by_name["example.net"]
    assert view.domains[0].name == "alias.example.org"
    assert view.effective_default(org).name == "standard"
    assert view.effective_default(net).name == "default"  # server default
    assert view.usage("c-std") == [("example.org", 90)]
    limits = view.limits()
    assert [(x.label, x.used, x.max) for x in limits] == [
        ("example.org", 99, 100),
        ("example.org [pro]", 9, 10),
    ]
    assert limits[0].percent == pytest.approx(99.0)


def test_count_error_is_kept(admin_profile, mocked):
    mocked.on("GetAllDomainsRequest", env("GetAllDomainsResponse", {"domain": DOMAINS[:2]}))
    mocked.on("GetAllCosRequest", env("GetAllCosResponse", {"cos": COS}))
    mocked.on_call("CountAccountRequest", count_reply)
    mocked.on(
        "CountAccountRequest",
        fault("service.PERM_DENIED", "permission denied: example.org"),
        status=500,
    )
    with client(admin_profile) as c:
        view = api.overview(c)
    assert view.counts["example.net"].total == 3  # domains are counted in name order
    assert "PERM_DENIED" in view.counts["example.org"].error
    org = view.domains[1]
    assert org.max_accounts == 100 and view.limits_of_domain(org) == []


def test_get_domain_and_cos(admin_profile, mocked):
    mocked.on("GetDomainRequest", env("GetDomainResponse", {"domain": [DOMAINS[0]]}))
    mocked.on("GetDomainRequest", env("GetDomainResponse", {}))
    mocked.on("GetCosRequest", env("GetCosResponse", {"cos": [COS[1]]}))
    with client(admin_profile) as c:
        domain = api.get_domain(c, "example.org")
        with pytest.raises(ValueError):
            api.get_domain(c, "missing.example.org")
        cos = api.get_cos(c, "standard")
    body = mocked.bodies("GetDomainRequest")[0]
    assert body["domain"] == {"by": "name", "_content": "example.org"}
    assert domain.name == "example.org" and cos.get("zimbraPasswordMinLength") == "10"
    assert mocked.bodies("GetCosRequest")[0]["cos"] == {"by": "name", "_content": "standard"}


def test_cos_members(admin_profile, mocked):
    overview_script(mocked)
    member = obj("anna@example.org", "a1", displayName="Anna", zimbraCOSId="c-std")
    inherited = obj("bob@example.org", "a2", zimbraAccountStatus="locked")
    mocked.on("SearchDirectoryRequest", env("SearchDirectoryResponse", {"account": [member]}))
    mocked.on("SearchDirectoryRequest", env("SearchDirectoryResponse", {"account": [inherited]}))
    with client(admin_profile) as c:
        view = api.overview(c)
        members, truncated = api.cos_members(c, view.cos_by_id("c-std"), view)
    assert not truncated
    assert [(m.name, m.inherited, m.status) for m in members] == [
        ("anna@example.org", False, ""),
        ("bob@example.org", True, "locked"),
    ]
    named, none = mocked.bodies("SearchDirectoryRequest")
    assert named["query"] == "(&(zimbraCOSId=c-std)(!(zimbraIsSystemResource=TRUE)))"
    assert "domain" not in named
    assert none["domain"] == "example.org"
    assert none["query"] == "(&(!(zimbraCOSId=*))(!(zimbraIsSystemResource=TRUE)))"


def test_cos_members_truncated(admin_profile, mocked):
    overview_script(mocked)
    accounts = [obj(f"u{i}@example.org", f"a{i}") for i in range(3)]
    mocked.on("SearchDirectoryRequest", env("SearchDirectoryResponse", {"account": accounts}))
    with client(admin_profile) as c:
        view = api.overview(c)
        members, truncated = api.cos_members(c, view.cos_by_id("c-pro"), view, max_results=2)
    assert truncated and len(members) == 2


def test_fullest_falls_back_to_largest_without_limits(admin_profile, mocked):
    small = {"name": "small@example.org", "used": 1, "limit": 0}
    big = {"name": "big@example.org", "used": 90, "limit": 0}
    mocked.on_call(
        "GetQuotaUsageRequest",
        lambda body: (
            200,
            env(
                "GetQuotaUsageResponse",
                {"account": [big, small] if body["sortBy"] == "totalUsed" else [small, big]},
            ),
        ),
    )
    with client(admin_profile) as c:
        found = api.fullest(c, "example.org")
    assert [e.name for e in found] == ["big@example.org", "small@example.org"]
    assert [b["sortBy"] for b in mocked.bodies("GetQuotaUsageRequest")] == [
        "percentUsed",
        "totalUsed",
    ]


def test_fullest_uses_quota_usage(admin_profile, mocked):
    used = {"name": "full@example.org", "used": 90, "limit": 100}
    mocked.on("GetQuotaUsageRequest", env("GetQuotaUsageResponse", {"account": [used]}))
    with client(admin_profile) as c:
        found = api.fullest(c, "example.org")
    assert found[0].percent == 90.0
    body = mocked.bodies("GetQuotaUsageRequest")[0]
    assert body["domain"] == "example.org" and body["sortBy"] == "percentUsed"


# --------------------------------------------------------------------------- check
@pytest.mark.usefixtures("english")
def test_check_domain_limits(admin_profile, mocked):
    overview_script(mocked, repeat=2)
    with client(admin_profile) as c:
        result = checks.eval_domain_limits(c, 85, 95)
        assert result.status is Status.CRITICAL
        assert "example.org 99/100" in result.line()
        assert "fullest_pct=99;85;95" in result.line()
        relaxed = checks.eval_domain_limits(c, 99.5, 100)
    assert relaxed.status is Status.OK and "2 account limit(s) OK" in relaxed.summary


@pytest.mark.usefixtures("english")
def test_check_no_limits_and_bad_thresholds(admin_profile, mocked):
    mocked.on("GetAllDomainsRequest", env("GetAllDomainsResponse", {"domain": [DOMAINS[1]]}))
    mocked.on("GetAllCosRequest", env("GetAllCosResponse", {"cos": COS}))
    mocked.on_call("CountAccountRequest", count_reply)
    with client(admin_profile) as c:
        result = checks.eval_domain_limits(c, 85, 95)
    assert result.status is Status.OK and "no domain has an account limit" in result.summary
    run = checks.run_domain_limits_check(admin_profile, lambda: PASSWORD, warn=96, crit=90)
    assert run.status is Status.UNKNOWN


@pytest.mark.usefixtures("english")
def test_check_unknown_when_limited_domain_not_counted(admin_profile, mocked):
    mocked.on("GetAllDomainsRequest", env("GetAllDomainsResponse", {"domain": [DOMAINS[0]]}))
    mocked.on("GetAllCosRequest", env("GetAllCosResponse", {"cos": COS}))
    mocked.on(
        "CountAccountRequest",
        fault("account.NO_SUCH_DOMAIN", "no such domain"),
        status=500,
    )
    with client(admin_profile) as c:
        result = checks.eval_domain_limits(c, 85, 95)
    assert result.status is Status.UNKNOWN and "not counted" in result.summary


def test_thresholds():
    from pydantic import ValidationError

    from diamante.core.profiles import Thresholds

    th = Thresholds()
    assert (th.domain_limit_warn_pct, th.domain_limit_crit_pct) == (85, 95)
    with pytest.raises(ValidationError):
        Thresholds(domain_limit_warn_pct=99, domain_limit_crit_pct=90)


# --------------------------------------------------------------------------- CLI
@pytest.fixture
def cli(admin_profile, monkeypatch):
    from diamante.cli import logins_cmd

    monkeypatch.setattr(logins_cmd, "_profile", lambda _name: admin_profile)
    monkeypatch.setattr(logins_cmd, "_client", lambda profile: client(profile))
    return CliRunner()


def test_cli_domains(cli, mocked):
    from diamante.cli.main import app

    overview_script(mocked)
    listed = cli.invoke(app, ["domains", "list", "-p", "x"])
    assert listed.exit_code == 0, listed.output
    assert "example.org\tactive\t99/100\tstandard" in listed.output
    assert "alias.example.org" in listed.output and "alias" in listed.output
    mocked.on("GetDomainRequest", env("GetDomainResponse", {"domain": [DOMAINS[0]]}))
    mocked.on("GetAllCosRequest", env("GetAllCosResponse", {"cos": COS}))
    mocked.on_call("CountAccountRequest", count_reply)
    shown = cli.invoke(app, ["domains", "show", "example.org", "-p", "x", "--json"])
    assert shown.exit_code == 0, shown.output
    data = json.loads(shown.output)
    assert data["accounts"] == 99 and data["effective_default_cos"] == "standard"
    assert data["deprecated_set"] == ["zimbraMailDomainQuota"]
    assert {x["cos"] for x in data["limits"]} == {None, "pro"}
    text_out = cli.invoke(app, ["domains", "show", "example.org", "-p", "x"])
    assert text_out.exit_code == 0, text_out.output
    out = text_out.output
    # names and words, never the raw ids or attribute names
    assert "c-pro" not in out and "zimbraDomain" not in out
    assert "pro: 10" in out and "standard" in out
    assert "Quota massima di una casella del dominio: illimitata - deprecato" in out


def test_cli_cos(cli, mocked):
    from diamante.cli.main import app

    overview_script(mocked, repeat=2)
    listed = cli.invoke(app, ["cos", "list", "-p", "x", "--json"])
    assert listed.exit_code == 0, listed.output
    rows = {r["cos"]: r for r in json.loads(listed.output)}
    assert rows["standard"]["accounts"] == 90 and rows["standard"]["default_of"] == ["example.org"]
    assert rows["default"]["default_of"] == ["example.net"]
    usage = cli.invoke(app, ["cos", "usage", "standard", "-p", "x"])
    assert usage.exit_code == 0 and "example.org\t90" in usage.output
    mocked.on("GetCosRequest", env("GetCosResponse", {"cos": [COS[1]]}))
    shown = cli.invoke(app, ["cos", "show", "standard", "-p", "x"])
    assert shown.exit_code == 0 and "zimbraPasswordMinLength" not in shown.output
    assert "Lunghezza minima della password: 10" in shown.output
    assert "Quota della casella: illimitata - deprecato" in shown.output


@pytest.mark.usefixtures("english")
def test_cli_cos_usage_unknown(cli, mocked):
    from diamante.cli.main import app

    overview_script(mocked)
    result = cli.invoke(app, ["cos", "usage", "missing", "-p", "x"])
    assert result.exit_code == 2 and "not found" in result.output


# --------------------------------------------------------------------------- in words
def test_values_in_words():
    from diamante.modules.domains import text

    assert text.value_text("zimbraPasswordLockoutEnabled", "TRUE") == "Sì"
    assert text.value_text("zimbraFeatureMobileSyncEnabled", "FALSE") == "No"
    assert text.value_text("zimbraMailTrashLifetime", "30d") == "30 giorni"
    assert text.value_text("zimbraMailTrashLifetime", "0") == "conservati (mai svuotato)"
    assert text.value_text("zimbraPasswordLockoutDuration", "0") == (
        "finché un amministratore non lo sblocca"
    )
    assert text.value_text("zimbraPasswordLockoutDuration", "1h") == "1 h"
    assert text.value_text("zimbraMailMessageLifetime", "45") == "45 s"
    assert text.value_text("zimbraPasswordMaxAge", "90") == "90"  # the label says days
    assert text.value_text("zimbraMailQuota", "26843545600") == "25.00 GB"
    assert text.value_text("zimbraMailQuota", "0") == "illimitata"
    assert text.value_text("zimbraGalMode", "both") == "directory interna ed esterna"
    assert text.value_text("zimbraDomainType", "alias") == "alias di un altro dominio"
    assert text.value_text("zimbraDomainStatus", "locked") != "locked"
    # unknown forms stay as they are
    assert text.value_text("zimbraMailTrashLifetime", "soon") == "soon"
    assert text.value_text("zimbraGalMode", "other") == "other"
    assert text.value_text("zimbraMailHostPool", "s1", {"s1": "mbox1.example.org"}) == (
        "mbox1.example.org"
    )
    assert text.value_text("zimbraMailHostPool", "s9", {"s1": "mbox1.example.org"}) == "s9"


def test_policy_rows_name_servers():
    from diamante.modules.domains import text

    cos = api.Cos("pool", "c1", attrs={"zimbraMailHostPool": ["s1"], "zimbraMailQuota": ["0"]})
    rows = dict(text.policy_rows(cos, {"s1": "mbox1.example.org"}))
    assert rows["Server di caselle"] == "mbox1.example.org"
    assert rows["Quota della casella"].startswith("illimitata - ")
    assert dict(text.policy_rows(cos))  # ids shown when the servers are unknown


def test_server_names_by_id(mocked, admin_profile):
    mocked.on(
        "GetAllServersRequest",
        env("GetAllServersResponse", {"server": [{"id": "s1", "name": "mbox1.example.org"}]}),
    )
    assert api.server_names_by_id(client(admin_profile)) == {"s1": "mbox1.example.org"}


def test_server_names_by_id_is_best_effort(mocked, admin_profile):
    mocked.on("GetAllServersRequest", fault("service.PERM_DENIED", "denied"), status=500)
    assert api.server_names_by_id(client(admin_profile)) == {}


# --------------------------------------------------------------------------- seats by size
def seats_view() -> api.Overview:
    """A provider selling seats per mailbox size: a 6 GB and a 25 GB class of service."""
    small = api.Cos("mail-6gb", "c-6", attrs={"zimbraMailQuota": [str(6 * 1024**3)]})
    large = api.Cos("mail-25gb", "c-25", attrs={"zimbraMailQuota": [str(25 * 1024**3)]})
    domain = api.Domain("example.org", "d1", {"zimbraDomainCOSMaxAccounts": ["c-6:20", "c-25:1"]})
    counts = api.DomainCounts(
        "example.org", [api.CosCount("c-6", "mail-6gb", 12), api.CosCount("c-25", "mail-25gb", 3)]
    )
    return api.Overview([domain], [small, large], {"example.org": counts})


def test_seats_by_size():
    view = seats_view()
    assert view.cos_size("c-25") == 25 * 1024**3 and view.cos_size("missing") is None
    by_cos = {x.cos_name: x for x in view.limits()}
    large, small = by_cos["mail-25gb"], by_cos["mail-6gb"]
    assert large.size == 25 * 1024**3 and large.over == 2 and large.free == 0
    assert small.free == 8 and small.over == 0
    assert checks._shown(large) == "example.org [mail-25gb, 25 GB] 3/1 (2 over)"
    assert checks._shown(small) == "example.org [mail-6gb, 6 GB] 12/20"
    from diamante.modules.domains import text

    assert text.free_text(large) == "2 oltre il limite" and text.free_text(small) == "8"
    assert text.size_text(None) == "non indicata" and text.size_text(0) == "illimitata"


def test_cli_domains_show_seats(cli, mocked):
    from diamante.cli.main import app

    view = seats_view()
    mocked.on(
        "GetDomainRequest",
        env("GetDomainResponse", {"domain": [obj("example.org", "d1", **{
            "zimbraDomainCOSMaxAccounts": ["c-6:20", "c-25:1"]})]}),
    )  # fmt: skip
    cos_nodes = [obj(c.name, c.id, zimbraMailQuota=c.attrs["zimbraMailQuota"][0]) for c in view.cos]
    mocked.on("GetAllCosRequest", env("GetAllCosResponse", {"cos": cos_nodes}))
    reply = {"cos": [{"id": "c-6", "name": "mail-6gb", "_content": "12"},
                     {"id": "c-25", "name": "mail-25gb", "_content": "3"}]}  # fmt: skip
    mocked.on("CountAccountRequest", env("CountAccountResponse", reply))
    out = cli.invoke(app, ["domains", "show", "example.org", "-p", "x"])
    assert out.exit_code == 0, out.output
    assert "Posti per taglia:" in out.output
    assert "mail-25gb (25.00 GB): 3/1 · 2 oltre il limite" in out.output
    assert "mail-6gb (6.00 GB): 12/20 · liberi 8" in out.output
    data = json.loads(
        cli.invoke(app, ["domains", "show", "example.org", "-p", "x", "--json"]).output
    )
    large = next(x for x in data["limits"] if x["cos"] == "mail-25gb")
    assert large["over"] == 2 and large["free"] == 0 and large["size"] == 25 * 1024**3


def test_modify_domain_and_cos_plans(admin_profile, mocked, tmp_path):
    from diamante.core.audit import AuditLog
    from diamante.core.i18n import t
    from diamante.modules.accounts import plans as account_plans
    from diamante.modules.domains import plans

    writable = admin_profile.model_copy(update={"write_mode_enabled": True})
    mocked.on("ModifyDomainRequest", env("ModifyDomainResponse", {}))
    mocked.on("ModifyCosRequest", env("ModifyCosResponse", {}))
    domain = api.Domain("example.org", "d1", {"zimbraDomainDefaultCOSId": ["c1"]})
    names = {"c1": "default", "c2": "staff"}
    assert plans.plan_domain(domain, {}, names).steps == []
    plan = plans.plan_domain(
        domain,
        {"zimbraDomainDefaultCOSId": ["c2"], "zimbraDomainCOSMaxAccounts": ["c2:10"]},
        names,
    )
    lines = "\n".join(plan.steps[0].change.lines)
    assert "default → staff" in lines and "staff: 10" in lines  # names, not ids
    with pytest.raises(ValueError):
        api.modify_domain(client(admin_profile), "d1", {"zimbraDomainType": ["alias"]})
    cos = api.Cos("default", "c1", attrs={"zimbraPasswordMinLength": ["6"]})
    cos_plan = plans.plan_cos(
        cos, {"zimbraPasswordMinLength": ["10"], "zimbraMailTrashLifetime": ["30d"]}, {}
    )
    assert t("dom.unit.d", n=30) in "\n".join(cos_plan.steps[0].change.lines)
    audit = AuditLog(tmp_path / "a.jsonl")
    c = client(writable)
    for p in (plan, cos_plan):
        assert account_plans.plan_succeeded(
            account_plans.run_plan(c, writable, p, dry_run=False, audit=audit)
        )
    assert mocked.bodies("ModifyDomainRequest")[0] == {
        "_jsns": NS_ADMIN,
        "id": "d1",
        "a": [
            {"n": "zimbraDomainDefaultCOSId", "_content": "c2"},
            {"n": "zimbraDomainCOSMaxAccounts", "_content": "c2:10"},
        ],
    }
    body = mocked.bodies("ModifyCosRequest")[0]
    assert (
        body["id"] == {"_content": "c1"}
        and {"n": "zimbraPasswordMinLength", "_content": "10"} in body["a"]
    )
    assert [e["action"] for e in audit.entries()] == ["domain.modify", "cos.modify"]


# ----------------------------------------------------------------- all settings
def test_domain_catalogue():
    from diamante.core.i18n import t

    cat = {a.name: a for a in api.domain_catalog()}
    assert len(cat) > 200
    for a in cat.values():
        assert t(f"dmn.group.{a.group}") != f"dmn.group.{a.group}"
        assert a.labelled == (a.group != "advanced"), a.name
    assert sum(a.group != "advanced" for a in cat.values()) > 150
    assert cat["zimbraAuthMech"].group == "auth" and cat["zimbraAutoProvMode"].multi
    # on the Settings form, written by the server, or secret: not here
    assert not set(cat) & api.DOMAIN_EDITABLE
    for out in ("zimbraDomainType", "zimbraAuthLdapSearchBindPassword", "zimbraPreAuthKey"):
        assert out not in cat and out not in api.domain_allowed()
    assert not [n for n in cat if n.endswith("Password")]
    # classes of service: the catalogue of the accounts, where a class may set it
    cos = {a.name for a in api.cos_catalog()}
    assert "zimbraFeatureCalendarEnabled" in cos and not cos & api.COS_EDITABLE


def test_domain_values_and_all_settings_plans(admin_profile, mocked, tmp_path):
    from diamante.core.audit import AuditLog
    from diamante.core.i18n import t
    from diamante.modules.accounts import plans as account_plans
    from diamante.modules.domains import plans

    own = obj("example.org", "d1", zimbraAuthMech="ldap", zimbraAutoProvMode=["LAZY"])
    effective = obj(
        "example.org", "d1", zimbraAuthMech="ldap", zimbraAutoProvMode=["LAZY"],
        zimbraPublicSharingEnabled="TRUE",
    )  # fmt: skip
    mocked.on("GetDomainRequest", env("GetDomainResponse", {"domain": [own]}))
    mocked.on("GetDomainRequest", env("GetDomainResponse", {"domain": [effective]}))
    values = api.domain_values(client(admin_profile), "example.org")
    assert [b["applyConfig"] for b in mocked.bodies("GetDomainRequest")] == [0, 1]
    assert "zimbraPublicSharingEnabled" not in values.own
    assert values.effective["zimbraPublicSharingEnabled"] == ["TRUE"]

    domain = api.Domain("example.org", "d1", values.own)
    assert plans.plan_domain_settings(domain, {"zimbraAuthMech": ["ldap"]}).steps == []
    plan = plans.plan_domain_settings(
        domain,
        {
            "zimbraAuthMech": [],
            "zimbraAutoProvMode": ["LAZY", "EAGER"],
            "zimbraPublicSharingEnabled": ["FALSE"],
        },
    )
    lines = "\n".join(plan.steps[0].change.lines)
    assert t("dmn.zimbraPublicSharingEnabled") in lines and t("report.no") in lines
    assert t("dmn.v.EAGER") in lines and t("plan.empty") in lines
    cos = api.Cos("default", "c1", attrs={"zimbraPasswordMinUpperCaseChars": ["0"]})
    cos_plan = plans.plan_cos_settings(cos, {"zimbraPasswordMinUpperCaseChars": ["1"]})
    assert t("feat.zimbraPasswordMinUpperCaseChars") in cos_plan.steps[0].change.lines[0]

    writable = admin_profile.model_copy(update={"write_mode_enabled": True})
    mocked.on("ModifyDomainRequest", env("ModifyDomainResponse", {}))
    mocked.on("ModifyCosRequest", env("ModifyCosResponse", {}))
    audit = AuditLog(tmp_path / "a.jsonl")
    c = client(writable)
    for p in (plan, cos_plan):
        assert account_plans.plan_succeeded(
            account_plans.run_plan(c, writable, p, dry_run=False, audit=audit)
        )
    assert mocked.bodies("ModifyDomainRequest")[0]["a"] == [
        {"n": "zimbraAuthMech", "_content": ""},  # removed: back to the global value
        {"n": "zimbraAutoProvMode", "_content": "LAZY"},
        {"n": "zimbraAutoProvMode", "_content": "EAGER"},
        {"n": "zimbraPublicSharingEnabled", "_content": "FALSE"},
    ]
    assert mocked.bodies("ModifyCosRequest")[0]["a"] == [
        {"n": "zimbraPasswordMinUpperCaseChars", "_content": "1"}
    ]
    with pytest.raises(ValueError):
        api.modify_domain(c, "d1", {"zimbraAuthLdapSearchBindPassword": ["x"]})
    with pytest.raises(ValueError):
        api.modify_cos(c, "c1", {"zimbraIsAdminAccount": ["TRUE"]})


# ------------------------------------------- create, copy, rename, delete
def test_names_of_new_domains_and_classes():
    assert api.validate_domain_name(" Sub.Example.ORG. ") == "sub.example.org"
    for bad in ("", "example", "-a.example.org", "example..org", "user@example.org", "a b"):
        with pytest.raises(ValueError):
            api.validate_domain_name(bad)
    assert api.validate_cos_name(" mail-25gb ") == "mail-25gb"
    for bad in ("", "a b", "-x", "x/", "x" * 300):
        with pytest.raises(ValueError):
            api.validate_cos_name(bad)


def test_create_and_delete_domain_plans(admin_profile, mocked, tmp_path):
    from diamante.core.audit import AuditLog
    from diamante.core.i18n import t
    from diamante.modules.accounts import plans as account_plans
    from diamante.modules.domains import plans

    names = {"c-std": "standard"}
    with pytest.raises(ValueError):
        plans.plan_create_domain("Example.org", {}, ["example.org"], names)
    create = plans.plan_create_domain(
        "new.example.org",
        {"description": ["Branch"], "zimbraDomainDefaultCOSId": ["c-std"], "zimbraNotes": [""]},
        ["example.org"],
        names,
    )
    assert "standard" in "\n".join(create.steps[0].change.lines)  # the name, not the id

    full = api.Domain("example.org", "d1", {})
    counted = api.DomainCounts("example.org", [api.CosCount("c-std", "standard", 3)])
    refused = plans.plan_delete_domain(full, counted)
    assert refused.steps == [] and "3" in refused.notes[0]
    unknown = plans.plan_delete_domain(full, api.DomainCounts("example.org", error="denied"))
    assert unknown.steps == [] and unknown.notes == [t("ddel.not_counted", name="example.org")]
    empty = api.Domain("old.example.org", "d9", {"description": ["Old"]})
    delete = plans.plan_delete_domain(empty, api.DomainCounts("old.example.org"))
    assert delete.steps[0].change.details["attrs"] == {"description": ["Old"]}
    alias = api.Domain("alias.example.org", "d3", {"zimbraDomainType": ["alias"]})
    assert plans.plan_delete_domain(alias, None).steps  # an alias domain has no accounts

    writable = admin_profile.model_copy(update={"write_mode_enabled": True})
    new = obj("new.example.org", "d5", description="Branch")
    mocked.on("CreateDomainRequest", env("CreateDomainResponse", {"domain": [new]}))
    mocked.on("DeleteDomainRequest", env("DeleteDomainResponse", {}))
    audit = AuditLog(tmp_path / "a.jsonl")
    c = client(writable)
    for p in (create, delete):
        assert account_plans.plan_succeeded(
            account_plans.run_plan(c, writable, p, dry_run=False, audit=audit)
        )
    assert mocked.bodies("CreateDomainRequest")[0] == {
        "_jsns": NS_ADMIN,
        "name": "new.example.org",
        "a": [
            {"n": "description", "_content": "Branch"},
            {"n": "zimbraDomainDefaultCOSId", "_content": "c-std"},
        ],
    }
    assert mocked.bodies("DeleteDomainRequest")[0] == {"_jsns": NS_ADMIN, "id": "d9"}
    assert [e["action"] for e in audit.entries()] == ["domain.create", "domain.delete"]
    # read-only profile: nothing is sent
    from diamante.core.writes import WriteModeDisabled

    with pytest.raises(WriteModeDisabled):
        account_plans.run_plan(client(admin_profile), admin_profile, delete, dry_run=False)
    assert len(mocked.bodies("DeleteDomainRequest")) == 1


def test_class_of_service_create_copy_rename_delete(admin_profile, mocked, tmp_path):
    from diamante.core.audit import AuditLog
    from diamante.modules.accounts import plans as account_plans
    from diamante.modules.domains import plans

    default = api.Cos("default", "c-def", default=True)
    std = api.Cos("standard", "c-std")
    pro = api.Cos("pro", "c-pro")
    spare = api.Cos("spare", "c-sp")
    org = api.Domain("example.org", "d1", {"zimbraDomainCOSMaxAccounts": ["c-pro:10"]})
    counts = {"example.org": api.DomainCounts("example.org", [api.CosCount("c-std", "s", 4)])}
    view = api.Overview([org], [default, std, pro, spare], counts)
    existing = [c.name for c in view.cos]

    with pytest.raises(ValueError):
        plans.plan_create_cos("Standard", existing)  # names differ by more than case
    with pytest.raises(ValueError):
        plans.plan_rename_cos(default, "base", existing)
    with pytest.raises(ValueError):
        plans.plan_copy_cos(std, "pro", existing)
    assert plans.plan_delete_cos(default, view).steps == []  # the server's own
    assert plans.plan_delete_cos(std, view).steps == []  # 4 accounts use it
    assert plans.plan_delete_cos(pro, view).steps == []  # has an account limit in a domain
    broken = api.Overview([org], view.cos, {"example.org": api.DomainCounts("x", error="no")})
    assert plans.plan_delete_cos(spare, broken).steps == []  # nobody counted: not deleted

    todo = [
        plans.plan_create_cos("mail-50gb", existing, " Large "),
        plans.plan_copy_cos(std, "standard-2", existing),
        plans.plan_rename_cos(spare, "reserve", existing),
        plans.plan_delete_cos(spare, view),
    ]
    writable = admin_profile.model_copy(update={"write_mode_enabled": True})
    for name in ("CreateCos", "CopyCos", "RenameCos"):
        mocked.on(f"{name}Request", env(f"{name}Response", {"cos": [obj("x", "c-new")]}))
    mocked.on("DeleteCosRequest", env("DeleteCosResponse", {}))
    audit = AuditLog(tmp_path / "a.jsonl")
    c = client(writable)
    for p in todo:
        assert account_plans.plan_succeeded(
            account_plans.run_plan(c, writable, p, dry_run=False, audit=audit)
        )
    assert mocked.bodies("CreateCosRequest")[0] == {
        "_jsns": NS_ADMIN,
        "name": {"_content": "mail-50gb"},
        "a": [{"n": "description", "_content": "Large"}],
    }
    assert mocked.bodies("CopyCosRequest")[0] == {
        "_jsns": NS_ADMIN,
        "name": {"_content": "standard-2"},
        "cos": {"by": "id", "_content": "c-std"},
    }
    assert mocked.bodies("RenameCosRequest")[0] == {
        "_jsns": NS_ADMIN,
        "id": {"_content": "c-sp"},
        "newName": {"_content": "reserve"},
    }
    assert mocked.bodies("DeleteCosRequest")[0] == {"_jsns": NS_ADMIN, "id": {"_content": "c-sp"}}
    assert [e["action"] for e in audit.entries()] == [
        "cos.create", "cos.copy", "cos.rename", "cos.delete",
    ]  # fmt: skip


# ------------------------------------------------- checks and address book
def test_check_auth_and_gal_config(admin_profile, mocked, caplog):
    import logging

    from diamante.modules.domains import directory

    plain = api.Domain("example.org", "d1", {"zimbraAuthMech": ["zimbra"]})
    assert directory.auth_problem(plain) == "dir.auth.need_mech"
    with pytest.raises(directory.NotConfigured):
        directory.check_auth(client(admin_profile), plain, "u", "p")
    domain = api.Domain(
        "example.org",
        "d1",
        {
            "zimbraAuthMech": ["ad"],
            "zimbraAuthLdapURL": ["ldaps://dc1.example.org", "ldaps://dc2.example.org"],
            "zimbraAuthLdapSearchFilter": ["(sAMAccountName=%u)"],
            "zimbraAuthLdapSearchBindDn": ["cn=reader,dc=example,dc=org"],
            "zimbraAuthLdapSearchBindPassword": ["bind-s3cret"],
            "zimbraGalLdapURL": ["ldap://dc1.example.org"],
            "zimbraGalLdapFilter": ["ad"],
            "zimbraGalMode": ["both"],
        },
    )
    assert directory.auth_problem(domain) is None and directory.gal_problem(domain) is None
    assert directory.gal_problem(plain) == "dir.gal.need_url"
    mocked.on(
        "CheckAuthConfigRequest",
        env(
            "CheckAuthConfigResponse",
            {
                "code": [{"_content": "check.OK"}],
                "message": [{"_content": ""}],
                "bindDn": [{"_content": "cn=jane,dc=example,dc=org"}],
            },
        ),
    )
    mocked.on(
        "CheckGalConfigRequest",
        env(
            "CheckGalConfigResponse",
            {
                "code": [{"_content": "check.AUTH_FAILED"}],
                "message": [{"_content": "invalid credentials"}],
                "cn": [{"id": "x", "a": [{"n": "fullName", "_content": "Jane Doe"}]}],
            },
        ),
    )
    with caplog.at_level(logging.DEBUG):
        auth = directory.check_auth(client(admin_profile), domain, " jane ", "user-s3cret")
        gal = directory.check_gal(client(admin_profile), domain, "jane", "typed-s3cret")
    assert auth.ok and auth.bind_dn == "cn=jane,dc=example,dc=org"
    assert not gal.ok and gal.message == "invalid credentials"
    assert gal.contacts == [{"fullName": ["Jane Doe"]}]
    body = mocked.bodies("CheckAuthConfigRequest")[0]
    assert body["name"] == "jane" and body["password"] == "user-s3cret"
    sent = [(a["n"], a["_content"]) for a in body["a"]]
    assert sent == [
        ("zimbraAuthMech", "ad"),
        ("zimbraAuthLdapURL", "ldaps://dc1.example.org"),
        ("zimbraAuthLdapURL", "ldaps://dc2.example.org"),
        ("zimbraAuthLdapSearchFilter", "(sAMAccountName=%u)"),
        ("zimbraAuthLdapSearchBindDn", "cn=reader,dc=example,dc=org"),
        ("zimbraAuthLdapSearchBindPassword", "bind-s3cret"),
    ]
    gal_body = mocked.bodies("CheckGalConfigRequest")[0]
    assert gal_body["query"] == {"limit": 10, "_content": "jane"}
    assert gal_body["action"] == {"_content": "search"}
    assert gal_body["a"][0] == {"n": "zimbraGalMode", "_content": "ldap"}  # as the page asks
    assert {"n": "zimbraGalLdapBindPassword", "_content": "typed-s3cret"} in gal_body["a"]
    for secret in ("bind-s3cret", "user-s3cret", "typed-s3cret"):
        assert secret not in caplog.text


def test_domain_certificate(admin_profile, mocked):
    from diamante.modules.domains import directory

    cert = {
        "server": "mail.example.org",
        "type": "domain",
        "subject": [{"_content": "CN=mail.example.org"}],
        "issuer": [{"_content": "CN=Example CA"}],
        "notBefore": [{"_content": "Dec  1 00:00:00 2026 GMT"}],
        "notAfter": [{"_content": "Mar  1 00:00:00 2027 GMT"}],
        "SubjectAltName": [{"_content": "mail.example.org, webmail.example.org"}],
    }
    reply = {"domain": "example.org", "cert": [cert]}
    mocked.on("GetDomainCertRequest", env("GetDomainCertResponse", reply))
    found = directory.domain_cert(client(admin_profile), "d1")
    assert mocked.bodies("GetDomainCertRequest")[0] == {"_jsns": NS_ADMIN, "domain": "d1"}
    assert found[0].issuer == "CN=Example CA" and "webmail" in found[0].alt_names


def test_gal_sync_accounts(admin_profile, mocked, tmp_path):
    from diamante.core.audit import AuditLog
    from diamante.modules.accounts import plans as account_plans
    from diamante.modules.domains import directory, plans

    domain = api.Domain("example.org", "d1", {"zimbraGalAccountId": ["g1"]})
    account = obj("galsync@example.org", "g1", zimbraMailHost="mail.example.org")
    mocked.on("GetAccountRequest", env("GetAccountResponse", {"account": [account]}))
    kind = [{"n": "zimbraGalType", "_content": "zimbra"}]
    sources = [
        {"name": "zimbra", "id": "ds1", "type": "gal", "a": kind},
        {"name": "feed", "id": "ds2", "type": "rss", "a": []},
    ]
    mocked.on("GetDataSourcesRequest", env("GetDataSourcesResponse", {"dataSource": sources}))
    found = directory.gal_accounts(client(admin_profile), domain)
    assert mocked.bodies("GetDataSourcesRequest")[0] == {"_jsns": NS_ADMIN, "id": "g1"}
    assert found == [
        directory.GalAccount(
            "g1",
            "galsync@example.org",
            "mail.example.org",
            (directory.GalSource("zimbra", "ds1", "zimbra"),),
        )
    ]
    assert plans.plan_gal_sync(directory.GalAccount("g2", "empty@example.org")).steps == []
    with pytest.raises(ValueError):
        plans.plan_gal_create("example.org", "zimbra", "not an address", "zimbra", "m")
    todo = [
        plans.plan_gal_create(
            "example.org", "ad", "galsync2@example.org", "ldap", "mail.example.org", ""
        ),
        plans.plan_gal_sync(found[0]),
        plans.plan_gal_sync(found[0], reset=True),
        plans.plan_gal_delete(found[0]),
    ]
    writable = admin_profile.model_copy(update={"write_mode_enabled": True})
    for name in (
        "CreateGalSyncAccount",
        "SyncGalAccount",
        "SyncGalAccount",
        "DeleteGalSyncAccount",
    ):
        mocked.on(f"{name}Request", env(f"{name}Response", {}))
    audit = AuditLog(tmp_path / "a.jsonl")
    c = client(writable)
    for p in todo:
        assert account_plans.plan_succeeded(
            account_plans.run_plan(c, writable, p, dry_run=False, audit=audit)
        )
    assert mocked.bodies("CreateGalSyncAccountRequest")[0] == {
        "_jsns": NS_ADMIN,
        "name": "ad",
        "domain": "example.org",
        "type": "ldap",
        "server": "mail.example.org",
        "account": {"by": "name", "_content": "galsync2@example.org"},
    }
    sync, reset = mocked.bodies("SyncGalAccountRequest")
    assert sync["account"] == [
        {"id": "g1", "datasource": [{"by": "name", "fullSync": 1, "_content": "zimbra"}]}
    ]
    assert reset["account"][0]["datasource"][0]["reset"] == 1
    assert mocked.bodies("DeleteGalSyncAccountRequest")[0]["account"] == {
        "by": "id",
        "_content": "g1",
    }
    assert [e["action"] for e in audit.entries()] == [
        "gal.create", "gal.sync", "gal.reset", "gal.delete",
    ]  # fmt: skip


def test_domain_certificate_upload_and_remove(admin_profile, mocked, tmp_path):
    from diamante.core.audit import AuditLog
    from diamante.core.i18n import t
    from diamante.modules.accounts import plans as account_plans
    from diamante.modules.domains import directory, plans

    word = "PRIVATE " + "KEY-----"  # not a real key: split so scanners stay quiet
    cert = "-----BEGIN CERTIFICATE-----\nAAAA\n-----END CERTIFICATE-----"
    key = f"-----BEGIN {word}\nBBBB\n-----END {word}"
    (tmp_path / "site.crt").write_text(cert + "\n\n")
    (tmp_path / "chain.pem").write_text(cert.replace("AAAA", "CCCC"))
    (tmp_path / "site.key").write_text(key)
    (tmp_path / "locked.key").write_text(key.replace("BEGIN ", "BEGIN ENCRYPTED "))
    (tmp_path / "notes.txt").write_text("hello")
    path = lambda name: str(tmp_path / name)  # noqa: E731

    for wrong, kind in (
        ("", "cert"), ("missing.pem", "cert"), ("notes.txt", "cert"),
        ("site.crt", "key"), ("locked.key", "key"), ("site.key", "cert"),
    ):  # fmt: skip
        with pytest.raises(ValueError):
            directory.read_pem(path(wrong) if wrong else "", kind)
    files = directory.read_cert_files(path("site.crt"), path("site.key"), path("chain.pem"))
    assert files.names == ("site.crt", "site.key", "chain.pem")
    assert "BBBB" not in repr(files)

    domain = api.Domain("example.org", "d1", {directory.SSL_CERT: ["old"]})
    plan = plans.plan_cert_upload(domain, files)
    shown = "\n".join(line for s in plan.steps for line in s.change.lines)
    assert "site.key" in shown and "BBBB" not in shown and t("certp.replaces") in shown
    assert "BBBB" not in json.dumps([s.change.details for s in plan.steps])
    assert t("certp.note.proxy") in plan.notes

    writable = admin_profile.model_copy(update={"write_mode_enabled": True})
    audit = AuditLog(tmp_path / "a.jsonl")
    c = client(writable)
    # the server says no: nothing is saved
    mocked.on("VerifyCertKeyRequest", env("VerifyCertKeyResponse", {"verifyResult": "false"}))
    mocked.on("VerifyCertKeyRequest", env("VerifyCertKeyResponse", {"verifyResult": "true"}))
    refused = account_plans.run_plan(c, writable, plan, dry_run=False, audit=audit)
    assert not account_plans.plan_succeeded(refused)
    assert mocked.bodies("ModifyDomainRequest") == []
    # the server says yes
    mocked.on("ModifyDomainRequest", env("ModifyDomainResponse", {}))
    mocked.on("ModifyDomainRequest", env("ModifyDomainResponse", {}))
    plan = plans.plan_cert_upload(domain, files)
    assert account_plans.plan_succeeded(
        account_plans.run_plan(c, writable, plan, dry_run=False, audit=audit)
    )
    sent = mocked.bodies("VerifyCertKeyRequest")[-1]
    assert sent["cert"].startswith("-----BEGIN CERTIFICATE") and "CCCC" in sent["ca"]
    assert "BBBB" in sent["privkey"]
    saved = {a["n"]: a["_content"] for a in mocked.bodies("ModifyDomainRequest")[0]["a"]}
    assert saved[directory.SSL_CERT] == files.cert + files.chain
    assert saved[directory.SSL_CERT].index("AAAA") < saved[directory.SSL_CERT].index("CCCC")
    assert saved[directory.SSL_KEY] == files.key
    assert "BBBB" not in (tmp_path / "a.jsonl").read_text()

    assert account_plans.plan_succeeded(
        account_plans.run_plan(
            c, writable, plans.plan_cert_remove(domain), dry_run=False, audit=audit
        )
    )
    removed = mocked.bodies("ModifyDomainRequest")[1]
    assert removed["id"] == "d1" and all(a["_content"] == "" for a in removed["a"])
    assert plans.plan_cert_remove(api.Domain("example.org", "d1", {})).steps == []
