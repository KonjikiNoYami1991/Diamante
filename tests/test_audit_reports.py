"""Audit reports: request shapes, paging, report content, errors, writers, CLI."""

from __future__ import annotations

import threading
from datetime import UTC, datetime

import pytest
import responses
from openpyxl import load_workbook
from typer.testing import CliRunner

from diamante.cli.main import app
from diamante.core import secrets
from diamante.core.auth import NS_ADMIN
from diamante.core.errors import PermissionDenied
from diamante.core.i18n import load_catalog
from diamante.core.profiles import ProfileStore
from diamante.core.soap import SoapClient
from diamante.core.values import parse_gentime
from diamante.modules import all_modules, load_builtin_modules
from diamante.modules.audit_reports import api, collectors, default_output_folder
from diamante.modules.audit_reports.model import Cancelled, Column, Report, RunControl, Table
from diamante.modules.audit_reports.writers import write, write_pdf, write_xlsx
from tests.conftest import HOST, PASSWORD, auth_ok, envelope, fault

ADMIN_URL = f"https://{HOST}:6071/service/admin/soap"
NOW = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)
runner = CliRunner()


def env(name: str, body: dict) -> dict:
    return envelope(name, body, NS_ADMIN)


def acc(name: str, **attrs: str) -> dict:
    return {
        "name": name,
        "id": f"id-{name}",
        "a": [{"n": k, "_content": v} for k, v in attrs.items()],
    }


def search_env(accounts: list[dict], more: bool = False) -> dict:
    return env(
        "SearchDirectoryResponse",
        {"num": len(accounts), "more": more, "searchTotal": len(accounts), "account": accounts},
    )


def domains_env(*names: str) -> dict:
    return env("GetAllDomainsResponse", {"domain": [{"name": n, "id": n} for n in names]})


@pytest.fixture
def mocked(router):
    router.on("AuthRequest", auth_ok())
    with responses.RequestsMock(assert_all_requests_are_fired=False) as rsps:
        rsps.add_callback(responses.POST, ADMIN_URL, callback=router)
        yield router


def client(profile) -> SoapClient:
    return SoapClient(profile, lambda: PASSWORD, retry_backoff_s=0)


# --------------------------------------------------------------------------- values
def test_parse_gentime():
    assert parse_gentime("20260115083000Z") == datetime(2026, 1, 15, 8, 30, tzinfo=UTC)
    assert parse_gentime("20260115083000.123Z") == datetime(2026, 1, 15, 8, 30, tzinfo=UTC)
    assert parse_gentime(None) is None
    assert parse_gentime("garbage") is None
    assert parse_gentime("20261399000000Z") is None


# --------------------------------------------------------------------------- api
def test_search_accounts_request_shape_and_paging(admin_profile, mocked):
    mocked.on("SearchDirectoryRequest", search_env([acc("a@example.org")], more=True))
    mocked.on("SearchDirectoryRequest", search_env([acc("b@example.org")]))
    found = list(api.search_accounts(client(admin_profile), domain="example.org"))
    assert [a.name for a in found] == ["a@example.org", "b@example.org"]
    first, second = mocked.bodies("SearchDirectoryRequest")
    assert first["types"] == "accounts" and first["domain"] == "example.org"
    assert first["applyCos"] == 0 and first["limit"] == api.PAGE_SIZE
    assert "zimbraLastLogonTimestamp" in first["attrs"].split(",")
    assert (first["offset"], second["offset"]) == (0, 1)


def test_grants_request_shapes_and_parsing(admin_profile, mocked):
    grant = {
        "target": [{"type": "domain", "id": "d1", "name": "example.org"}],
        "grantee": [{"type": "usr", "id": "u1", "name": "helpdesk@example.org"}],
        "right": [{"_content": "domainAdminRights", "deny": False, "canDelegate": True}],
    }
    mocked.on("GetGrantsRequest", env("GetGrantsResponse", {"grant": [grant]}))
    c = client(admin_profile)
    by_target = api.grants_on_target(c, "domain", "example.org")
    api.grants_for_grantee(c, "helpdesk@example.org")
    assert by_target == [
        api.Grant(
            "domain", "example.org", "usr", "helpdesk@example.org", "domainAdminRights", False, True
        )
    ]
    t_body, g_body = mocked.bodies("GetGrantsRequest")
    assert t_body["target"] == {"type": "domain", "by": "name", "_content": "example.org"}
    assert g_body["grantee"] == {
        "type": "usr",
        "by": "name",
        "all": 1,
        "_content": "helpdesk@example.org",
    }


def test_shares_parsing(admin_profile, mocked):
    mocked.on(
        "GetShareInfoRequest",
        env(
            "GetShareInfoResponse",
            {
                "share": [
                    {
                        "ownerId": "o",
                        "ownerEmail": "a@example.org",
                        "folderId": 7,
                        "folderPath": "/Inbox",
                        "view": "message",
                        "rights": "r",
                        "granteeType": "usr",
                        "granteeId": "g",
                        "granteeName": "b@example.org",
                        "granteeDisplayName": "B",
                        "mid": 300,
                    },
                ]
            },
        ),
    )
    shares = api.shares_of(client(admin_profile), "a@example.org")
    assert shares[0].folder_path == "/Inbox" and shares[0].mounted
    assert mocked.bodies("GetShareInfoRequest")[0]["owner"] == {
        "by": "name",
        "_content": "a@example.org",
    }


def test_dl_members_paging(admin_profile, mocked):
    mocked.on(
        "GetDistributionListRequest",
        env(
            "GetDistributionListResponse",
            {
                "more": True,
                "total": 3,
                "dl": [
                    {
                        "name": "all@example.org",
                        "id": "dl1",
                        "dlm": [{"_content": "a@example.org"}, {"_content": "b@example.org"}],
                    }
                ],
            },
        ),
    )
    mocked.on(
        "GetDistributionListRequest",
        env(
            "GetDistributionListResponse",
            {
                "more": False,
                "total": 3,
                "dl": [
                    {"name": "all@example.org", "id": "dl1", "dlm": [{"_content": "c@example.org"}]}
                ],
            },
        ),
    )
    members = api.dl_members(client(admin_profile), "dl1")
    assert members == ["a@example.org", "b@example.org", "c@example.org"]
    offsets = [b["offset"] for b in mocked.bodies("GetDistributionListRequest")]
    assert offsets == [0, 2]
    assert mocked.bodies("GetDistributionListRequest")[0]["dl"] == {"by": "id", "_content": "dl1"}


# --------------------------------------------------------------------------- reports
def test_inactive_report_cutoff_and_order(admin_profile, mocked):
    mocked.on_call(
        "SearchDirectoryRequest",
        lambda body: (
            (
                200,
                search_env(
                    [
                        acc("recent@example.org", zimbraLastLogonTimestamp="20260520000000Z"),
                        acc(
                            "old@example.org",
                            zimbraLastLogonTimestamp="20251201000000Z",
                            displayName="Old",
                            zimbraPrefMailForwardingAddress="x@example.org",
                        ),
                        acc(
                            "never@example.org",
                            zimbraCreateTimestamp="20250101000000Z",
                            zimbraIsAdminAccount="TRUE",
                        ),
                    ]
                ),
            )
            if body.get("countOnly") is None
            else (200, search_env([]))
        ),
    )
    report = collectors.inactive_accounts(client(admin_profile), days=90, now=NOW)
    rows = report.tables[0].rows
    assert [r["name"] for r in rows] == ["never@example.org", "old@example.org"]
    assert rows[0]["never"] and rows[0]["admin"] and rows[0]["days"] is None
    assert rows[1]["days"] == 182 and rows[1]["forwarding"] == "x@example.org"
    assert report.params == {"days": 90}
    assert "report.inactive.note_estimate" in report.notes


def test_grants_report_dedupes_and_collects_item_errors(admin_profile, mocked):
    mocked.on(
        "SearchDirectoryRequest",
        search_env(
            [
                acc("root@example.org", zimbraIsAdminAccount="TRUE"),
                acc("helpdesk@example.org", zimbraIsDelegatedAdminAccount="TRUE"),
            ]
        ),
    )
    mocked.on("GetAllDomainsRequest", domains_env("example.org", "example.net"))
    grant = {
        "target": [{"type": "domain", "name": "example.org"}],
        "grantee": [{"type": "usr", "name": "helpdesk@example.org"}],
        "right": [{"_content": "domainAdminRights"}],
    }

    def grants(body: dict):
        if body.get("target", {}).get("_content") == "example.net":
            return 500, fault("service.FAILURE", "boom")
        return 200, env("GetGrantsResponse", {"grant": [grant]})

    mocked.on_call("GetGrantsRequest", grants)
    report = collectors.grants_report(client(admin_profile))
    admins, granted, errors = report.tables
    assert [r["name"] for r in admins.rows] == ["root@example.org", "helpdesk@example.org"]
    assert len(granted.rows) == 1  # same grant via grantee and via target: listed once
    assert errors.name_key == "report.sheet.errors"
    assert errors.rows[0]["item"] == "example.net"
    query = mocked.bodies("SearchDirectoryRequest")[0]["query"]
    assert "zimbraIsDelegatedAdminAccount=TRUE" in query


def test_permission_denied_on_first_item_aborts(admin_profile, mocked):
    mocked.on("SearchDirectoryRequest", search_env([acc("a@example.org"), acc("b@example.org")]))
    mocked.on("GetShareInfoRequest", fault("service.PERM_DENIED", "denied"), status=500)
    with pytest.raises(PermissionDenied):
        collectors.shares_report(client(admin_profile))


def test_dl_report_tables(admin_profile, mocked):
    mocked.on(
        "GetAllDistributionListsRequest",
        env(
            "GetAllDistributionListsResponse",
            {
                "dl": [
                    {
                        "name": "staff@example.org",
                        "id": "dl2",
                        "dynamic": False,
                        "owners": [{"owner": [{"name": "boss@example.org", "type": "usr"}]}],
                    },
                    {"name": "all@example.org", "id": "dl1", "dynamic": True},
                ]
            },
        ),
    )

    def members(body: dict):
        dlm = {"dl1": ["a@example.org", "b@example.org"], "dl2": ["a@example.org"]}
        return 200, env(
            "GetDistributionListResponse",
            {
                "more": False,
                "dl": [
                    {
                        "id": body["dl"]["_content"],
                        "dlm": [{"_content": m} for m in dlm[body["dl"]["_content"]]],
                    }
                ],
            },
        )

    mocked.on_call("GetDistributionListRequest", members)
    report = collectors.dl_report(client(admin_profile), domain="example.org")
    membership, by_member = report.tables
    assert membership.rows[0]["list"] == "all@example.org"
    assert membership.rows[-1]["owners"] == "boss@example.org"
    assert by_member.rows[0] == {
        "member": "a@example.org",
        "count": 2,
        "lists": "all@example.org, staff@example.org",
    }
    assert mocked.bodies("GetAllDistributionListsRequest")[0]["domain"] == {
        "by": "name",
        "_content": "example.org",
    }


def test_quota_report(admin_profile, mocked):
    mocked.on("GetAllDomainsRequest", domains_env("example.org"))
    mocked.on(
        "GetQuotaUsageRequest",
        env(
            "GetQuotaUsageResponse",
            {
                "more": False,
                "account": [
                    {"name": "a@example.org", "used": 50, "limit": 100},
                    {"name": "b@example.org", "used": 500, "limit": 0},
                ],
            },
        ),
    )
    rows = collectors.quota_report(client(admin_profile)).tables[0].rows
    assert rows[0]["name"] == "a@example.org" and rows[0]["percent"] == 50
    assert rows[1]["unlimited"] and rows[1]["percent"] is None


def test_cancellation(admin_profile, mocked):
    mocked.on("SearchDirectoryRequest", search_env([acc("a@example.org")]))
    control = RunControl()
    control.cancel()
    with pytest.raises(Cancelled):
        collectors.shares_report(client(admin_profile), control=control)


def test_progress_is_reported(admin_profile, mocked):
    mocked.on("SearchDirectoryRequest", search_env([acc("a@example.org"), acc("b@example.org")]))
    mocked.on("GetShareInfoRequest", env("GetShareInfoResponse", {}))
    seen = []
    collectors.shares_report(
        client(admin_profile), control=RunControl(progress=lambda d, n, i: seen.append((d, n, i)))
    )
    assert seen == [(1, 2, "a@example.org"), (2, 2, "b@example.org")]


@pytest.mark.usefixtures("english")
def test_build_ignores_parameters_of_other_reports(admin_profile, mocked):
    mocked.on("GetAllDomainsRequest", domains_env())
    report = collectors.build("quota", client(admin_profile), days=10, include_mailboxes=True)
    assert report.params == {}
    with pytest.raises(ValueError, match="Unknown report"):
        collectors.build("nope", client(admin_profile))


def test_run_report_logs_in_once_with_wrong_password(admin_profile, mocked):
    mocked.script["AuthRequest"] = [(500, fault("account.AUTH_FAILED", "bad"))]
    from diamante.core.errors import AuthFailed

    with pytest.raises(AuthFailed):
        collectors.run_report("quota", admin_profile, lambda: "wrong")
    assert mocked.names() == ["AuthRequest"]


# --------------------------------------------------------------------------- writers
def sample_report() -> Report:
    report = Report(
        "inactive",
        "report.inactive.title",
        "lab admin/1",
        HOST,
        params={"days": 90, "domain": "example.org"},
        notes=["report.inactive.note_estimate"],
        generated_at=NOW,
    )
    report.tables.append(
        Table(
            "report.sheet.inactive",
            [
                Column("name", "report.col.account"),
                Column("last", "report.col.last_logon", "datetime"),
                Column("never", "report.col.never_logged_in", "bool"),
                Column("used", "report.col.used", "bytes"),
                Column("pct", "report.col.percent", "percent"),
            ],
            [
                {
                    "name": '=HYPERLINK("x")',
                    "last": NOW,
                    "never": False,
                    "used": 1024 * 1024,
                    "pct": 50.0,
                },
                {
                    "name": "b@example.org <&>",
                    "last": None,
                    "never": True,
                    "used": None,
                    "pct": None,
                },
            ],
        )
    )
    return report


def test_xlsx_round_trip(tmp_path):
    path = write_xlsx(sample_report(), tmp_path / "r.xlsx")
    wb = load_workbook(path)
    assert len(wb.sheetnames) == 2
    ws = wb.worksheets[1]
    assert ws["A2"].value == '=HYPERLINK("x")' and ws["A2"].data_type == "s"
    assert ws["D1"].value.endswith("(MB)") and ws["D2"].value == 1.0
    assert ws["E2"].value == 0.5 and ws["E2"].number_format == "0.0%"
    assert ws.freeze_panes == "A2" and ws.auto_filter.ref == "A1:E3"
    info = [c.value for c in wb.worksheets[0]["B"] if c.value]
    assert "lab admin/1" in info and HOST in info


def test_pdf_written(tmp_path):
    path = write_pdf(sample_report(), tmp_path / "r.pdf")
    data = path.read_bytes()
    assert data.startswith(b"%PDF") and len(data) > 1000


def test_write_uses_file_stem_and_rejects_unknown_format(tmp_path):
    paths = write(sample_report(), tmp_path / "out")
    assert sorted(p.suffix for p in paths) == [".pdf", ".xlsx"]
    assert all(p.name.startswith("inactive_lab_admin_1_") for p in paths)
    with pytest.raises(ValueError):
        write(sample_report(), tmp_path, ("csv",))


def test_default_output_folder(admin_profile, tmp_path):
    assert default_output_folder(admin_profile).name == "Diamante reports"
    custom = admin_profile.model_copy(update={"report_output_folder": str(tmp_path)})
    assert default_output_folder(custom) == tmp_path


# --------------------------------------------------------------------------- i18n / registry
def test_all_report_i18n_keys_exist(admin_profile):
    keys: set[str] = set()
    for rid in collectors.REPORTS:
        keys |= {f"report.{rid}.title", f"report.{rid}.description"}
        for param in collectors.REPORT_PARAMS[rid]:
            keys.add(f"report.param.{param}")
    import inspect
    import re

    source = inspect.getsource(collectors)
    keys |= set(re.findall(r'"(report\.[a-z_.]+)"', source))
    for lang in ("it", "en"):
        catalog = load_catalog(lang)
        missing = sorted(k for k in keys if k not in catalog)
        assert not missing, (lang, missing)


def test_module_registered_read_only():
    load_builtin_modules()
    info = {m.id: m for m in all_modules()}["audit_reports"]
    assert info.writes is False and info.requires_admin


# --------------------------------------------------------------------------- CLI
def _save(profile) -> None:
    ProfileStore().add(profile)
    secrets.set_password(profile.id, PASSWORD)


def test_cli_report_quota(admin_profile, mocked, tmp_path):
    _save(admin_profile)
    mocked.on("GetAllDomainsRequest", domains_env("example.org"))
    mocked.on(
        "GetQuotaUsageRequest",
        env(
            "GetQuotaUsageResponse",
            {"more": False, "account": [{"name": "a@example.org", "used": 50, "limit": 100}]},
        ),
    )
    result = runner.invoke(
        app, ["report", "quota", "-p", admin_profile.name, "-f", "xlsx", "-o", str(tmp_path)]
    )
    assert result.exit_code == 0, result.output
    files = list(tmp_path.glob("quota_*.xlsx"))
    assert len(files) == 1


def test_cli_report_errors(admin_profile):
    assert runner.invoke(app, ["report", "nope", "-p", "x"]).exit_code == 2
    assert runner.invoke(app, ["report", "quota", "-p", "x", "-f", "csv"]).exit_code == 2
    assert runner.invoke(app, ["report", "quota"]).exit_code == 2
    assert runner.invoke(app, ["report", "quota", "-p", "missing"]).exit_code == 2


def test_report_worker_thread_cancel_event_is_shared():
    control = RunControl()
    t = threading.Thread(target=control.cancel)
    t.start()
    t.join()
    with pytest.raises(Cancelled):
        control.step(1, 1)
