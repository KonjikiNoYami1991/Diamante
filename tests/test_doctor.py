"""Doctor: directory consistency, leftover access, TLS certificate, mail DNS."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

import pytest
import responses
from typer.testing import CliRunner

from diamante.cli.main import app
from diamante.core import secrets
from diamante.core.auth import NS_ADMIN
from diamante.core.profiles import Profile, ProfileStore, Thresholds
from diamante.core.soap import SoapClient
from diamante.core.tls import TlsMode
from diamante.modules.doctor import cert, checks, directory, dnscheck, runner
from diamante.modules.doctor.directory import AccountInfo, Directory, ListInfo
from diamante.modules.doctor.export import to_report
from diamante.modules.doctor.model import DoctorReport, Finding, Severity
from tests.conftest import HOST, PASSWORD, auth_ok, envelope

ADMIN_URL = f"https://{HOST}:6071/service/admin/soap"
NOW = datetime(2026, 12, 7, 12, tzinfo=UTC)
ALICE, BOB, CAROL = "alice@example.org", "bob@example.org", "carol@example.org"
STAFF = "staff@example.org"
cli = CliRunner()


def env(name: str, body: dict) -> dict:
    return envelope(name, body, NS_ADMIN)


def gentime(dt: datetime) -> str:
    return dt.strftime("%Y%m%d%H%M%SZ")


def account(name: str, **kw) -> AccountInfo:
    base = dict(
        name=name,
        status="active",
        addresses=frozenset({name}),
        forwards=(),
        no_local_copy=False,
        autoreply=False,
        autoreply_from=None,
        autoreply_until=None,
        password_max_age=0,
        password_changed=None,
        last_logon=NOW - timedelta(days=1),
        created=NOW - timedelta(days=400),
        admin=False,
    )
    base.update(kw)
    return AccountInfo(**base)


def checks_of(findings: list[Finding]) -> dict[str, list[Finding]]:
    out: dict[str, list[Finding]] = {}
    for f in findings:
        out.setdefault(f.check, []).append(f)
    return out


# --------------------------------------------------------------------------- directory
def test_directory_findings():
    d = Directory(
        domains={"example.org"},
        accounts=[
            account(ALICE, forwards=("x@gmail.example", BOB), no_local_copy=True),
            account(BOB, forwards=(ALICE,), addresses=frozenset({BOB, "b@example.org"})),
            account(CAROL, forwards=("ghost@example.org", STAFF), status="closed"),
            account(
                "ooo@example.org",
                autoreply=True,
                autoreply_from=NOW - timedelta(days=90),
                autoreply_until=None,
            ),
            account("fresh@example.org", last_logon=None, created=NOW - timedelta(days=60)),
            account(
                "pw@example.org",
                password_max_age=90,
                password_changed=NOW - timedelta(days=80),
            ),
            account(
                "old@example.org",
                password_max_age=30,
                password_changed=NOW - timedelta(days=40),
            ),
            account("adm@example.org", admin=True, last_logon=NOW - timedelta(days=200)),
        ],
        lists=[
            ListInfo(STAFF, "1", False, (), (ALICE, CAROL)),
            ListInfo("empty@example.org", "2", False, (BOB,), ()),
            ListInfo("dyn@example.org", "3", True, (BOB,), ()),
        ],
        other_addresses={STAFF, "empty@example.org", "dyn@example.org"},
    )
    found = checks_of(directory.directory_findings(d, Thresholds(), now=NOW))
    ext = found["forward_external"][0]
    assert ext.subject == ALICE and ext.detail_key.endswith("nocopy")
    assert ext.params["to"] == "x@gmail.example"
    loop = found["forward_loop"]
    assert len(loop) == 1 and loop[0].severity is Severity.CRITICAL
    assert loop[0].params["chain"] == f"{ALICE} → {BOB} → {ALICE}"
    assert [f.params["to"] for f in found["forward_unknown"]] == ["ghost@example.org"]
    assert [f.subject for f in found["list_empty"]] == ["empty@example.org"]  # not dynamic
    assert [f.subject for f in found["list_no_owner"]] == [STAFF]
    assert "carol@example.org (closed)" in found["locked_in_list"][0].params["members"]
    assert found["autoreply_long"][0].params["days"] == 90
    assert [f.subject for f in found["never_used"]] == ["fresh@example.org"]
    assert found["password_expiring"][0].params["days"] == 10
    assert [f.subject for f in found["password_expired"]] == ["old@example.org"]
    assert found["admin_inactive"][0].params["days"] == 200


def router_for_collect(mocked):
    mocked.on(
        "GetAllDomainsRequest",
        env("GetAllDomainsResponse", {"domain": [{"name": "example.org", "id": "d"}]}),
    )

    def search(body):
        if body["types"] == "accounts":
            assert body["applyCos"] == 1  # inherited password policy
            items = [
                {
                    "name": ALICE,
                    "id": "1",
                    "a": [
                        {
                            "n": "zimbraPrefMailForwardingAddress",
                            "_content": f"{BOB}, x@gmail.example",
                        },
                        {"n": "zimbraPasswordMaxAge", "_content": "90"},
                        {"n": "zimbraPasswordModifiedTime", "_content": gentime(NOW)},
                        {"n": "zimbraIsDelegatedAdminAccount", "_content": "TRUE"},
                    ],
                },
                {
                    "name": CAROL,
                    "id": "3",
                    "a": [{"n": "zimbraAccountStatus", "_content": "closed"}],
                },
            ]
            return 200, env("SearchDirectoryResponse", {"account": items})
        return 200, env("SearchDirectoryResponse", {"dl": [{"name": STAFF, "id": "9"}]})

    mocked.on_call("SearchDirectoryRequest", search)
    mocked.on(
        "GetAllDistributionListsRequest",
        env("GetAllDistributionListsResponse", {"dl": [{"name": STAFF, "id": "9"}]}),
    )
    mocked.on(
        "GetDistributionListRequest",
        env(
            "GetDistributionListResponse",
            {"dl": [{"name": STAFF, "id": "9", "dlm": [{"_content": CAROL}]}]},
        ),
    )


@pytest.fixture
def mocked(router):
    router.on("AuthRequest", auth_ok())
    with responses.RequestsMock(assert_all_requests_are_fired=False) as rsps:
        rsps.add_callback(responses.POST, ADMIN_URL, callback=router)
        yield router


@pytest.fixture
def client(admin_profile, mocked):
    c = SoapClient(admin_profile, lambda: PASSWORD, retry_backoff_s=0)
    c.login()
    return c


def test_collect_reads_directory(client, mocked):
    router_for_collect(mocked)
    d = directory.collect(client)
    alice = next(a for a in d.accounts if a.name == ALICE)
    assert alice.forwards == (BOB, "x@gmail.example")
    assert alice.admin and alice.password_max_age == 90
    assert d.lists[0].members == (CAROL,) and STAFF in d.other_addresses
    assert d.domains == {"example.org"}


def test_access_findings_for_closed_accounts(client, mocked):
    def grants(body):
        if "grantee" in body:
            item = {
                "target": [{"type": "account", "id": "t", "name": ALICE}],
                "grantee": [{"type": "usr", "id": "g", "name": CAROL}],
                "right": [{"_content": "sendAs"}],
            }
            return 200, env("GetGrantsResponse", {"grant": [item]})
        return 200, env("GetGrantsResponse", {})

    mocked.on_call("GetGrantsRequest", grants)
    mocked.on(
        "GetShareInfoRequest",
        env(
            "GetShareInfoResponse",
            {
                "share": [
                    {
                        "ownerEmail": CAROL,
                        "folderPath": "/Calendar",
                        "granteeType": "usr",
                        "granteeName": BOB,
                        "rights": "r",
                    }
                ]
            },
        ),
    )
    d = Directory({"example.org"}, [account(CAROL, status="closed"), account(ALICE)], [], set())
    found, capped = directory.access_findings(client, d)
    assert not capped
    by = checks_of(found)
    assert by["grants_closed"][0].params["rights"] == f"sendAs → {ALICE}"
    assert by["shares_closed"][0].params["shares"] == f"/Calendar → {BOB}"
    assert mocked.names().count("GetShareInfoRequest") == 1  # only the closed account


# --------------------------------------------------------------------------- certificate
def der(tag: int, content: bytes) -> bytes:
    n = len(content)
    length = bytes([n]) if n < 128 else bytes([0x82]) + n.to_bytes(2, "big")
    return bytes([tag]) + length + content


def fake_cert(not_after: str, *, generalized: bool = False) -> bytes:
    validity = der(
        0x30, der(0x17, b"260101000000Z") + der(0x18 if generalized else 0x17, not_after.encode())
    )
    tbs = der(
        0x30,
        der(0xA0, der(0x02, b"\x02"))
        + der(0x02, b"\x01" * 20)
        + der(0x30, b"")  # signature algorithm
        + der(0x30, b"")  # issuer
        + validity
        + der(0x30, b"x" * 200),
    )
    return der(0x30, tbs + der(0x30, b"") + der(0x03, b"\x00"))


def test_der_validity():
    assert cert.validity(fake_cert("270115000000Z"))[1] == datetime(2027, 1, 15, tzinfo=UTC)
    assert cert.validity(fake_cert("20500101000000Z", generalized=True))[1].year == 2050
    with pytest.raises(cert.CertError):
        cert.validity(b"\x30\x05\x30")


def test_cert_findings(admin_profile):
    infos = {
        443: cert.CertInfo(HOST, 443, NOW + timedelta(days=20), True),
        6071: cert.CertInfo(HOST, 6071, NOW - timedelta(days=1), False, "self signed"),
    }
    found = cert.cert_findings(admin_profile, fetcher=lambda p, port: infos[port], now=NOW)
    by = {(f.check, f.subject): f for f in found}
    assert by[("cert_expiry", f"{HOST}:443")].severity is Severity.WARNING  # 20 <= 30 days
    assert by[("cert_expiry", f"{HOST}:6071")].detail_key == "doc.f.cert_expired"
    assert by[("cert_untrusted", f"{HOST}:6071")].severity is Severity.CRITICAL
    insecure = admin_profile.model_copy(update={"tls_mode": TlsMode.INSECURE})
    down = cert.cert_findings(
        insecure, fetcher=lambda p, port: cert.CertInfo(HOST, port, error="refused"), now=NOW
    )
    assert {f.check for f in down} == {"cert_unreachable"}
    ok = cert.cert_findings(
        insecure,
        fetcher=lambda p, port: cert.CertInfo(HOST, port, NOW + timedelta(days=300), None),
        now=NOW,
    )
    assert {(f.check, f.severity) for f in ok} == {
        ("cert_expiry", Severity.OK),
        ("cert_untrusted", Severity.INFO),
    }


# --------------------------------------------------------------------------- DNS
def fake_dns(records: dict[tuple[str, str], list[str]]) -> dnscheck.Lookup:
    def lookup(name: str, rdtype: str) -> list[str]:
        value = records.get((name, rdtype), [])
        if value == ["TIMEOUT"]:
            raise dnscheck.DnsError(f"{name} {rdtype}: timeout")
        return value

    return lookup


GOOD = {
    ("example.org", "MX"): ["10 mx1.example.org", "20 mx2.example.org"],
    ("mx1.example.org", "A"): ["192.0.2.1"],
    ("mx2.example.org", "AAAA"): ["2001:db8::1"],
    ("example.org", "TXT"): ["v=spf1 mx include:_spf.example.net -all", "other"],
    ("_dmarc.example.org", "TXT"): ["v=DMARC1; p=reject; rua=mailto:d@example.org"],
    ("sel1._domainkey.example.org", "TXT"): ["v=DKIM1; k=rsa; p=MIIB"],
}


def test_dns_all_good():
    found = dnscheck.dns_findings("Example.org.", ["sel1", "other.example:sel9"], fake_dns(GOOD))
    assert {f.severity for f in found} == {Severity.OK}
    assert {f.check for f in found} == {"dns_mx", "dns_spf", "dns_dmarc", "dns_dkim"}
    assert dnscheck.selectors_for(
        "example.org", ["sel1", "other.example:sel9", "example.org:s2"]
    ) == ["sel1", "s2"]


@pytest.mark.parametrize(
    ("records", "key", "severity"),
    [
        ({}, "doc.f.mx_missing", Severity.CRITICAL),
        ({("example.org", "MX"): ["0 ."]}, "doc.f.mx_null", Severity.WARNING),
        (
            {("example.org", "MX"): ["10 gone.example.org"]},
            "doc.f.mx_unresolved",
            Severity.CRITICAL,
        ),
    ],
)
def test_dns_mx_problems(records, key, severity):
    found = dnscheck.check_mx("example.org", fake_dns(records))
    assert (found[0].detail_key, found[0].severity) == (key, severity)


@pytest.mark.parametrize(
    ("txt", "key", "severity"),
    [
        ([], "doc.f.spf_missing", Severity.WARNING),
        (["v=spf1 -all", "v=spf1 mx -all"], "doc.f.spf_many", Severity.CRITICAL),
        (["v=spf1 +all"], "doc.f.spf_pass_all", Severity.CRITICAL),
        (["v=spf1 mx ?all"], "doc.f.spf_neutral", Severity.WARNING),
        (["v=spf1 mx"], "doc.f.spf_no_all", Severity.WARNING),
        (
            ["v=spf1 " + " ".join(f"include:s{i}.example.net" for i in range(11)) + " ~all"],
            "doc.f.spf_lookups",
            Severity.WARNING,
        ),
        (["v=spf1 redirect=_spf.example.net"], "doc.f.spf_ok", Severity.OK),
    ],
)
def test_dns_spf(txt, key, severity):
    found = dnscheck.check_spf("example.org", fake_dns({("example.org", "TXT"): txt}))
    assert (found[0].detail_key, found[0].severity) == (key, severity)


def test_dns_dmarc_dkim_and_errors():
    look = fake_dns(
        {
            ("_dmarc.example.org", "TXT"): ["v=DMARC1; p=none"],
            ("s._domainkey.example.org", "TXT"): ["v=DKIM1; p="],
        }
    )
    dmarc = dnscheck.check_dmarc("example.org", look)
    assert [f.detail_key for f in dmarc] == ["doc.f.dmarc_none", "doc.f.dmarc_no_rua"]
    assert dnscheck.check_dkim("example.org", ["s"], look)[0].detail_key == "doc.f.dkim_revoked"
    assert dnscheck.check_dkim("example.org", ["t"], look)[0].detail_key == "doc.f.dkim_missing"
    assert dnscheck.check_dkim("example.org", [], look)[0].severity is Severity.INFO
    broken = dnscheck.dns_findings(
        "example.org", [], fake_dns({("example.org", "MX"): ["TIMEOUT"]})
    )
    assert broken[0].check == "dns_error"  # reported, the other checks still ran
    assert {f.check for f in broken} >= {"dns_spf", "dns_dmarc"}


# --------------------------------------------------------------------------- runner, checks
def test_run_doctor_user_profile_and_sections(user_profile):
    report = runner.run_doctor(
        user_profile,
        lambda: PASSWORD,
        sections=("directory", "dns"),
        domains=["example.org"],
        lookup=fake_dns(GOOD),
    )
    assert report.errors  # directory needs an admin profile
    assert {f.check for f in report.findings} == {"dns_mx", "dns_spf", "dns_dmarc", "dns_dkim"}
    with pytest.raises(ValueError):
        runner.run_doctor(user_profile, lambda: PASSWORD, sections=("nope",))


@pytest.mark.usefixtures("english")
def test_run_doctor_admin_all_sections(admin_profile, mocked):
    router_for_collect(mocked)
    mocked.on("GetGrantsRequest", env("GetGrantsResponse", {}))
    mocked.on("GetShareInfoRequest", env("GetShareInfoResponse", {}))
    report = runner.run_doctor(
        admin_profile,
        lambda: PASSWORD,
        client_factory=lambda p, pw: SoapClient(p, pw, retry_backoff_s=0),
        cert_fetcher=lambda p, port: cert.CertInfo(HOST, port, NOW + timedelta(days=200), True),
        lookup=fake_dns(GOOD),
        dkim_selectors=["sel1"],
        now=NOW,
    )
    assert not report.errors
    assert {"forward_external", "locked_in_list", "list_no_owner", "cert_expiry", "dns_dkim"} <= {
        f.check for f in report.findings
    }
    assert report.worst is Severity.WARNING
    result = checks.to_result("doctor", report)
    assert result.exit_code == 1 and "warning" in result.summary
    exported = to_report(report, host=HOST, profile_name="lab")
    assert len(exported.tables[0].rows) == len(report.findings)
    assert all(row["why"] for row in exported.tables[0].rows)


def test_check_cert_thresholds(admin_profile):
    def fetch(profile, port):
        return cert.CertInfo(HOST, port, datetime.now(UTC) + timedelta(days=10, hours=1), True)

    default = checks.run_doctor_check("cert", admin_profile, lambda: PASSWORD, cert_fetcher=fetch)
    assert default.exit_code == 1  # 10 days <= 30
    loose = checks.run_doctor_check(
        "cert", admin_profile, lambda: PASSWORD, warn=5, crit=2, cert_fetcher=fetch
    )
    assert loose.exit_code == 0 and "days_443=10" in loose.line()
    bad = checks.run_doctor_check(
        "cert", admin_profile, lambda: PASSWORD, warn=2, crit=5, cert_fetcher=fetch
    )
    assert bad.exit_code == 3
    assert checks.run_doctor_check("nope", admin_profile, lambda: PASSWORD).exit_code == 3


def test_report_ordering():
    report = DoctorReport(
        findings=[
            Finding("list_no_owner", Severity.INFO, "b", "doc.f.list_no_owner"),
            Finding("dns_mx", Severity.CRITICAL, "a", "doc.f.mx_missing"),
            Finding("list_empty", Severity.WARNING, "c", "doc.f.list_empty"),
        ]
    )
    assert [f.severity for f in report.sorted()] == [
        Severity.CRITICAL,
        Severity.WARNING,
        Severity.INFO,
    ]
    assert report.worst is Severity.CRITICAL and len(report.problems()) == 2


# --------------------------------------------------------------------------- profile + CLI
def test_profile_dkim_selectors_validated(admin_profile):
    data = admin_profile.model_dump()
    ok = Profile.model_validate(
        {**data, "dkim_selectors": [" Sel1 ", "example.org:s2", "sel1", ""]}
    )
    assert ok.dkim_selectors == ["sel1", "example.org:s2"]
    for bad in ("bad sel", "exa mple:s", "x:"):
        with pytest.raises(ValueError):
            Profile.model_validate({**data, "dkim_selectors": [bad]})


def _save(profile) -> None:
    ProfileStore().add(profile)
    secrets.set_password(profile.id, PASSWORD)


def test_cli_doctor_dns_and_selectors(admin_profile, monkeypatch, tmp_path):
    _save(admin_profile)
    asked: list[list[str]] = []

    def fake_system_lookup(timeout=10.0, servers=()):
        asked.append(list(servers))
        return fake_dns(GOOD)

    monkeypatch.setattr(dnscheck, "system_lookup", fake_system_lookup)
    monkeypatch.setattr(dnscheck, "system_servers", lambda: ["192.0.2.53"])
    saved = cli.invoke(app, ["doctor", "selectors", "sel1", "-p", admin_profile.name])
    assert saved.exit_code == 0 and "sel1" in saved.output
    assert ProfileStore().get(admin_profile.name).dkim_selectors == ["sel1"]
    out = cli.invoke(
        app,
        [
            "doctor",
            "run",
            "-p",
            admin_profile.name,
            "-s",
            "dns",
            "-d",
            "example.org",
            "--explain",
            "--export",
            str(tmp_path),
            "-f",
            "xlsx",
        ],
    )
    assert out.exit_code == 0, out.output
    assert "DKIM" in out.output and list(tmp_path.glob("doctor_*.xlsx"))
    as_json = cli.invoke(
        app, ["doctor", "run", "-p", admin_profile.name, "-s", "dns", "-d", "example.org", "--json"]
    )
    data = json.loads(as_json.stdout)
    assert {f["check"] for f in data["findings"]} == {"dns_mx", "dns_spf", "dns_dmarc", "dns_dkim"}
    assert all(f["why"] for f in data["findings"])
    bad = cli.invoke(app, ["doctor", "run", "-p", admin_profile.name, "-s", "nope"])
    assert bad.exit_code == 2
    check = cli.invoke(app, ["check", "dns", "-p", admin_profile.name, "-d", "example.org"])
    assert check.exit_code == 0 and check.output.startswith("DNS OK")
    cleared = cli.invoke(app, ["doctor", "selectors", "--clear", "-p", admin_profile.name])
    assert cleared.exit_code == 0 and ProfileStore().get(admin_profile.name).dkim_selectors == []


# --------------------------------------------------------------------------- split DNS
SPLIT = {
    **GOOD,
    ("example.org", "SOA"): [
        "dc01.corp.internal. hostmaster.corp.internal. 318 900 600 86400 3600"
    ],
}


def test_split_dns_is_reported():
    found = dnscheck.dns_findings("example.org", ["sel1"], fake_dns(SPLIT))
    split = [f for f in found if f.check == "dns_split"]
    assert len(split) == 1 and split[0].severity is Severity.WARNING
    assert split[0].params == {"mname": "dc01.corp.internal"} and "dc01.corp.internal" in (
        split[0].detail
    )
    assert split[0].explanation and split[0].section == "dns"


def test_split_dns_by_private_address_and_public_zone():
    private = {
        **GOOD,
        ("example.org", "SOA"): ["ns1.example.org. hostmaster.example.org. 1 2 3 4 5"],
        ("ns1.example.org", "A"): ["172.17.100.1"],
    }
    assert [f.check for f in dnscheck.check_split("example.org", fake_dns(private))] == [
        "dns_split"
    ]
    public = {
        **GOOD,
        ("example.org", "SOA"): ["ns1.example.net. hostmaster.example.net. 1 2 3 4 5"],
        ("ns1.example.net", "A"): ["198.51.100.7"],
    }
    assert dnscheck.check_split("example.org", fake_dns(public)) == []
    unreachable = {**public, ("ns1.example.net", "A"): ["TIMEOUT"]}
    assert dnscheck.check_split("example.org", fake_dns(unreachable)) == []
    assert dnscheck.check_split("example.org", fake_dns(GOOD)) == []  # no SOA: nothing
    for host in ("dc01", "ns.corp", "ns.home.arpa", "srv.internal"):
        assert dnscheck.internal_name(host)
    assert not dnscheck.internal_name("ns1.example.net")


def test_profile_dns_servers_are_ip_addresses(admin_profile):
    p = Profile.model_validate(
        {**admin_profile.model_dump(), "dns_servers": [" 192.0.2.53", "2001:db8::53", "192.0.2.53"]}
    )
    assert p.dns_servers == ["192.0.2.53", "2001:db8::53"]
    with pytest.raises(ValueError):
        Profile.model_validate({**admin_profile.model_dump(), "dns_servers": ["dns.example.net"]})


def test_doctor_asks_the_profile_dns_servers(admin_profile, monkeypatch):
    asked: list[list[str]] = []

    def fake_system_lookup(timeout=10.0, servers=()):
        asked.append(list(servers))
        return fake_dns(SPLIT)

    monkeypatch.setattr(dnscheck, "system_lookup", fake_system_lookup)
    monkeypatch.setattr(dnscheck, "system_servers", lambda: ["192.0.2.1"])
    report = runner.run_doctor(
        admin_profile, lambda: "", sections=("dns",), domains=["example.org"]
    )
    assert asked == [[]] and report.dns_source == "system"
    assert report.dns_servers == ("192.0.2.1",) and "192.0.2.1" in report.note_texts()[-1]
    with_servers = admin_profile.model_copy(update={"dns_servers": ["192.0.2.53"]})
    report = runner.run_doctor(with_servers, lambda: "", sections=("dns",), domains=["example.org"])
    assert asked[-1] == ["192.0.2.53"] and report.dns_source == "profile"
    report = runner.run_doctor(
        with_servers, lambda: "", sections=("dns",), domains=["example.org"], dns_servers=[]
    )
    assert asked[-1] == [] and report.dns_source == "system"
    assert DoctorReport().dns_note() is None  # the DNS section did not run


def test_cli_dns_servers(admin_profile, monkeypatch):
    _save(admin_profile)
    asked: list[list[str]] = []

    def fake_system_lookup(timeout=10.0, servers=()):
        asked.append(list(servers))
        return fake_dns(SPLIT)

    monkeypatch.setattr(dnscheck, "system_lookup", fake_system_lookup)
    monkeypatch.setattr(dnscheck, "system_servers", lambda: ["192.0.2.1"])
    shown = cli.invoke(app, ["doctor", "dns-servers", "-p", admin_profile.name])
    assert shown.exit_code == 0 and shown.output.strip()
    saved = cli.invoke(app, ["doctor", "dns-servers", "192.0.2.53", "-p", admin_profile.name])
    assert saved.exit_code == 0 and "192.0.2.53" in saved.output
    assert ProfileStore().get(admin_profile.name).dns_servers == ["192.0.2.53"]
    bad = cli.invoke(app, ["doctor", "dns-servers", "dns.example.net", "-p", admin_profile.name])
    assert bad.exit_code == 2
    run = cli.invoke(
        app, ["doctor", "run", "-p", admin_profile.name, "-s", "dns", "-d", "example.org"]
    )
    assert asked[-1] == ["192.0.2.53"] and "192.0.2.53" in run.output
    assert "dc01.corp.internal" in run.output and run.exit_code == 1  # split DNS: a warning
    once = cli.invoke(
        app,
        [
            "doctor",
            "run",
            "-p",
            admin_profile.name,
            "-s",
            "dns",
            "-d",
            "example.org",
            "--dns-server",
            "198.51.100.53",
            "--json",
        ],
    )
    assert asked[-1] == ["198.51.100.53"]
    assert json.loads(once.stdout)["dns_servers"] == ["198.51.100.53"]
    check = cli.invoke(
        app,
        [
            "check",
            "dns",
            "-p",
            admin_profile.name,
            "-d",
            "example.org",
            "--dns-server",
            "198.51.100.53",
            "--json",
        ],
    )
    data = json.loads(check.stdout)
    assert check.exit_code == 1 and asked[-1] == ["198.51.100.53"]
    assert data["details"]["dns"] == {"source": "profile", "servers": ["198.51.100.53"]}
    assert "dns_split" in data["summary"]
    wrong = cli.invoke(
        app, ["check", "dns", "-p", admin_profile.name, "--dns-server", "nope", "--json"]
    )
    assert wrong.exit_code == 3
    cleared = cli.invoke(app, ["doctor", "dns-servers", "--clear", "-p", admin_profile.name])
    assert cleared.exit_code == 0 and ProfileStore().get(admin_profile.name).dns_servers == []


def test_system_lookup_uses_the_servers_given(monkeypatch):
    import dns.resolver

    made: list = []

    class FakeResolver:
        def __init__(self, configure=True):
            self.configure, self.nameservers = configure, ["192.0.2.1"]
            made.append(self)

    monkeypatch.setattr(dns.resolver, "Resolver", FakeResolver)
    dnscheck.system_lookup(5.0, ["192.0.2.53", "2001:db8::53"])
    assert not made[-1].configure and made[-1].nameservers == ["192.0.2.53", "2001:db8::53"]
    assert made[-1].lifetime == 5.0
    dnscheck.system_lookup()
    assert made[-1].configure and made[-1].nameservers == ["192.0.2.1"]  # this computer's DNS
    assert dnscheck.system_servers() == ["192.0.2.1"]
