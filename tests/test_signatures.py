"""Signatures module: templates, delegated sessions, request shapes, decisions, push, CLI."""

from __future__ import annotations

import pytest
import responses
from typer.testing import CliRunner

from diamante.cli.main import app
from diamante.core import secrets
from diamante.core.audit import AuditLog
from diamante.core.auth import NS_ACCOUNT, NS_ADMIN
from diamante.core.i18n import t
from diamante.core.profiles import ProfileStore
from diamante.core.soap import DelegatedClient, SoapClient
from diamante.core.writes import WriteModeDisabled
from diamante.modules import all_modules, load_builtin_modules
from diamante.modules.signatures import api, plans
from diamante.modules.signatures.template import Template, TemplateError, render
from tests.conftest import HOST, PASSWORD, TOKEN, auth_ok, envelope, fault

ADMIN_URL = f"https://{HOST}:6071/service/admin/soap"
USER_URL = f"https://{HOST}/service/soap"
USER = "mario.rossi@example.org"
DELEGATED = "0_delegated-token"
runner = CliRunner()

HTML = "<p>{{displayName}}</p>\n<p>{{title}}</p>\n<p>Tel. {{telephoneNumber}}</p>\n"
TEXT = "{{displayName}}\n{{title}}\nTel. {{telephoneNumber}}\n"
ATTRS = {"displayName": ["Mario <Rossi>"], "title": ["Engineer & co"]}


def adm(name: str, body: dict) -> dict:
    return envelope(name, body, NS_ADMIN)


def acc(name: str, body: dict) -> dict:
    return envelope(name, body, NS_ACCOUNT)


def account_env(name: str = USER, attrs: dict | None = None) -> dict:
    a = [{"n": k, "_content": v[0]} for k, v in (attrs or ATTRS).items()]
    return adm("GetAccountResponse", {"account": [{"name": name, "id": "id1", "a": a}]})


def sigs_env(*sigs: tuple[str, str, dict[str, str]]) -> dict:
    return acc(
        "GetSignaturesResponse",
        {
            "signature": [
                {
                    "id": sid,
                    "name": name,
                    "content": [{"type": k, "_content": v} for k, v in contents.items()],
                }
                for sid, name, contents in sigs
            ]
        },
    )


def prefs_env(default: str = "") -> dict:
    pref = [{"name": api.PREF_DEFAULT, "_content": default}] if default else []
    return acc("GetPrefsResponse", {"pref": pref})


@pytest.fixture
def mocked(router):
    router.on("AuthRequest", auth_ok())
    router.on(
        "DelegateAuthRequest",
        adm("DelegateAuthResponse", {"authToken": [{"_content": DELEGATED}], "lifetime": 3600000}),
    )
    with responses.RequestsMock(assert_all_requests_are_fired=False) as rsps:
        rsps.add_callback(responses.POST, ADMIN_URL, callback=router)
        rsps.add_callback(responses.POST, USER_URL, callback=router)
        yield router, rsps


@pytest.fixture
def writable(admin_profile):
    return admin_profile.model_copy(update={"write_mode_enabled": True})


def client(profile) -> SoapClient:
    return SoapClient(profile, lambda: PASSWORD, retry_backoff_s=0)


def token_of(env: dict) -> str:
    return env["Header"]["context"]["authToken"]


def tmpl(**kw) -> Template:
    return Template(
        name=kw.pop("name", "Institutional"), html=kw.pop("html", HTML), text=kw.pop("text", TEXT)
    )


# --------------------------------------------------------------------------- template
def test_render_escapes_html_and_drops_empty_lines():
    out = render(tmpl(), USER, ATTRS)
    assert out.html == "<p>Mario &lt;Rossi&gt;</p>\n<p>Engineer &amp; co</p>\n"
    assert out.text == "Mario <Rossi>\nEngineer & co\n"
    assert out.missing == ("telephoneNumber",)
    assert out.contents() == {"text/plain": out.text, "text/html": out.html}


def test_render_name_placeholder_and_partial_line():
    t = Template(name="x", text="{{name}} {{mobile}}\n")
    assert render(t, USER, {}).text == f"{USER} \n"  # one value present: line kept


@pytest.mark.parametrize(
    "kwargs",
    [
        {"name": " ", "text": "x"},
        {"name": "x"},
        {"name": "x", "text": "{{zimbraPasswordHash}}"},
        {"name": "x", "html": "a" * (64 * 1024 + 1)},
    ],
)
def test_template_rejects_bad_input(kwargs):
    with pytest.raises(TemplateError):
        Template(**kwargs)


# --------------------------------------------------------------------------- delegated client
def test_delegated_client_shape_and_endpoint(admin_profile, mocked):
    router, _ = mocked
    router.on("GetSignaturesRequest", sigs_env())
    admin = client(admin_profile)
    with DelegatedClient(admin, USER) as session:
        assert api.get_signatures(session) == []
    (body,) = router.bodies("DelegateAuthRequest")
    assert body["duration"] == 3600
    assert body["account"] == {"by": "name", "_content": USER}
    envs = {next(iter(e["Body"])): e for e in router.seen}
    assert token_of(envs["DelegateAuthRequest"]) == TOKEN
    assert token_of(envs["GetSignaturesRequest"]) == DELEGATED
    assert envs["GetSignaturesRequest"]["Body"]["GetSignaturesRequest"]["_jsns"] == NS_ACCOUNT


def test_delegated_client_redelegates_on_expiry(admin_profile, mocked):
    router, _ = mocked
    router.on("GetSignaturesRequest", fault("service.AUTH_EXPIRED"), status=500)
    router.on("GetSignaturesRequest", sigs_env())
    with DelegatedClient(client(admin_profile), USER) as session:
        assert api.get_signatures(session) == []
    assert router.names().count("DelegateAuthRequest") == 2
    assert router.names().count("AuthRequest") == 1  # never with a password


def test_delegated_client_needs_admin(user_profile):
    with pytest.raises(ValueError):
        DelegatedClient(SoapClient(user_profile, lambda: PASSWORD), USER)


# --------------------------------------------------------------------------- api shapes
def test_signature_request_shapes(admin_profile, mocked):
    router, _ = mocked
    router.on("GetSignaturesRequest", sigs_env(("s1", "Old", {"text/plain": "hi"})))
    router.on("GetPrefsRequest", prefs_env("s1"))
    router.on(
        "CreateSignatureRequest",
        acc("CreateSignatureResponse", {"signature": [{"id": "s2", "name": "New"}]}),
    )
    router.on("ModifySignatureRequest", acc("ModifySignatureResponse", {}))
    router.on("ModifyPrefsRequest", acc("ModifyPrefsResponse", {}))
    with DelegatedClient(client(admin_profile), USER) as s:
        assert api.get_signatures(s) == [api.Signature("s1", "Old", {"text/plain": "hi"})]
        assert api.get_prefs(s, (api.PREF_DEFAULT,)) == {api.PREF_DEFAULT: "s1"}
        assert api.create_signature(s, "New", {"text/html": "<b>x</b>"}) == "s2"
        api.modify_signature(s, "s1", {"text/plain": "bye"})
        api.set_default_signature(s, "s2", reply_too=True)
    assert router.bodies("GetPrefsRequest")[0]["pref"] == [{"name": api.PREF_DEFAULT}]
    assert router.bodies("CreateSignatureRequest")[0]["signature"] == {
        "name": "New",
        "content": [{"type": "text/html", "_content": "<b>x</b>"}],
    }
    assert router.bodies("ModifySignatureRequest")[0]["signature"] == {
        "id": "s1",
        "content": [{"type": "text/plain", "_content": "bye"}],
    }
    assert router.bodies("ModifyPrefsRequest")[0]["pref"] == [
        {"name": api.PREF_DEFAULT, "_content": "s2"},
        {"name": api.PREF_REPLY, "_content": "s2"},
    ]


# --------------------------------------------------------------------------- decisions
def _target() -> plans.Target:
    return plans.Target(USER, render(tmpl(), USER, ATTRS))


def test_decide_cases():
    target = _target()
    new = target.rendered.contents()
    t = tmpl()
    same = [api.Signature("s1", "Institutional", dict(new))]
    other = [api.Signature("s1", "Institutional", {"text/plain": "old", "text/html": "old"})]

    def decide(sigs, default="", **kw):
        opts = {"overwrite": False, "set_default": False, **kw}
        return plans._decide(target, t, sigs, default, **opts)

    assert decide([]).action == plans.CREATE
    assert decide(same).action == plans.UNCHANGED
    assert decide(same, "s1", set_default=True).action == plans.UNCHANGED
    only_default = decide(same, "", set_default=True)
    assert only_default.action == plans.UPDATE and only_default.set_default
    assert decide(other).action == plans.EXISTS
    upd = decide(other, overwrite=True)
    assert upd.action == plans.UPDATE and upd.diff_lines()
    # A content type the template does not have is ignored.
    extra = [api.Signature("s1", "Institutional", {**new, "text/enriched": "x"})]
    assert decide(extra).action == plans.UNCHANGED


def test_preview_by_domain_skips_closed(admin_profile, mocked):
    router, _ = mocked
    router.on(
        "SearchDirectoryRequest",
        adm(
            "SearchDirectoryResponse",
            {
                "more": False,
                "account": [
                    {
                        "name": "b@example.org",
                        "id": "2",
                        "a": [{"n": "displayName", "_content": "B"}],
                    },
                    {
                        "name": "a@example.org",
                        "id": "1",
                        "a": [{"n": "zimbraAccountStatus", "_content": "closed"}],
                    },
                    {"name": "c@example.org", "id": "3", "a": []},
                ],
            },
        ),
    )
    targets = plans.preview(client(admin_profile), tmpl(), domain="example.org")
    assert [x.account for x in targets] == ["b@example.org", "c@example.org"]
    assert router.bodies("SearchDirectoryRequest")[0]["domain"] == "example.org"
    assert all("Delegate" not in n for n in router.names())  # directory reads only


def test_preview_reports_missing_accounts(admin_profile, mocked):
    router, _ = mocked
    router.on("GetAccountRequest", fault("account.NO_SUCH_ACCOUNT"), status=500)
    (target,) = plans.preview(client(admin_profile), tmpl(), accounts=[USER])
    assert target.rendered is None and target.error
    with pytest.raises(ValueError):
        plans.preview(client(admin_profile), tmpl())


def test_analyse_needs_write_mode(admin_profile):
    with pytest.raises(WriteModeDisabled):
        plans.analyse(
            client(admin_profile),
            admin_profile,
            tmpl(),
            [_target()],
            overwrite=False,
            set_default=False,
        )


def test_analyse_audits_and_push_creates(writable, mocked):
    router, _ = mocked
    router.on("GetSignaturesRequest", sigs_env())
    router.on("GetPrefsRequest", prefs_env())
    router.on(
        "CreateSignatureRequest", acc("CreateSignatureResponse", {"signature": [{"id": "s9"}]})
    )
    router.on("ModifyPrefsRequest", acc("ModifyPrefsResponse", {}))
    admin = client(writable)
    target = _target()
    (decision,) = plans.analyse(
        admin, writable, tmpl(), [target], overwrite=False, set_default=True
    )
    assert decision.action == plans.CREATE
    assert [e["action"] for e in AuditLog().entries()] == ["mailbox.delegate"]

    before = len(router.seen)
    dry = plans.push(None, writable, tmpl(), [decision], dry_run=True)
    assert dry == [(USER, "dry-run")] and len(router.seen) == before

    assert plans.push(admin, writable, tmpl(), [decision], dry_run=False) == [(USER, "ok")]
    created = router.bodies("CreateSignatureRequest")[0]["signature"]
    # What was previewed is exactly what is pushed.
    assert {c["type"]: c["_content"] for c in created["content"]} == target.rendered.contents()
    assert router.bodies("ModifyPrefsRequest")[0]["pref"][0]["_content"] == "s9"
    actions = [e["action"] for e in AuditLog().entries()]
    assert actions == ["mailbox.delegate", "signature.create", "signature.create"]


def test_push_errors_are_per_account(writable, mocked):
    router, _ = mocked
    router.on("ModifySignatureRequest", fault("service.PERM_DENIED", "password=abc"), status=500)
    d = plans.Decision(USER, plans.UPDATE, {"text/plain": "x"}, {"text/plain": "y"}, "s1")
    d2 = plans.Decision("b@example.org", plans.UNCHANGED)
    (result,) = plans.push(client(writable), writable, tmpl(), [d, d2], dry_run=False)
    assert result[0] == USER and result[1].startswith("error") and "abc" not in result[1]


def test_save_preview(tmp_path):
    written = plans.save_preview([_target(), plans.Target("x@example.org", error="e")], tmp_path)
    assert sorted(p.name for p in written) == [f"{USER}.html", f"{USER}.txt"]


def test_module_registered():
    load_builtin_modules()
    info = next(m for m in all_modules() if m.id == "signatures")
    assert info.writes and info.requires_admin


# --------------------------------------------------------------------------- CLI
def _save(profile) -> None:
    ProfileStore().add(profile)
    secrets.set_password(profile.id, PASSWORD)


def _files(tmp_path):
    (tmp_path / "s.html").write_text(HTML, encoding="utf-8")
    (tmp_path / "s.txt").write_text(TEXT, encoding="utf-8")
    return ["--html", str(tmp_path / "s.html"), "--text", str(tmp_path / "s.txt")]


def test_cli_preview(admin_profile, mocked, tmp_path):
    router, _ = mocked
    _save(admin_profile)
    router.on("GetAccountRequest", account_env())
    out = tmp_path / "out"
    result = runner.invoke(
        app,
        [
            "signature",
            "preview",
            "-p",
            admin_profile.name,
            "-a",
            USER,
            *_files(tmp_path),
            "--out",
            str(out),
        ],
    )
    assert result.exit_code == 0, result.output
    assert (out / f"{USER}.html").read_text(encoding="utf-8").startswith("<p>Mario &lt;")
    assert "Delegate" not in " ".join(router.names())


def test_cli_push_read_only_refused(admin_profile, mocked, tmp_path):
    router, _ = mocked
    _save(admin_profile)
    result = runner.invoke(
        app,
        [
            "signature",
            "push",
            "-n",
            "Inst",
            "-p",
            admin_profile.name,
            "-a",
            USER,
            *_files(tmp_path),
            "--dry-run",
            "--yes",
        ],
    )
    assert result.exit_code == 1 and router.seen == []


def test_cli_push_dry_run_then_apply(writable, mocked, tmp_path):
    router, _ = mocked
    _save(writable)
    router.on("GetAccountRequest", account_env())
    router.on("GetSignaturesRequest", sigs_env())
    router.on("GetPrefsRequest", prefs_env())
    router.on(
        "CreateSignatureRequest", acc("CreateSignatureResponse", {"signature": [{"id": "s9"}]})
    )
    args = ["signature", "push", "-n", "Inst", "-p", writable.name, "-a", USER, *_files(tmp_path)]
    refused = runner.invoke(app, args, input="n\n")
    assert refused.exit_code == 1 and "DelegateAuthRequest" not in router.names()
    dry = runner.invoke(app, [*args, "--dry-run"], input="y\n")
    assert dry.exit_code == 0, dry.output
    assert (
        f"[{t('sgp.action.create')}]" in dry.output
        and "CreateSignatureRequest" not in router.names()
    )
    done = runner.invoke(app, args, input="y\ny\n")
    assert done.exit_code == 0, done.output
    assert router.names().count("CreateSignatureRequest") == 1


def test_cli_placeholders():
    result = runner.invoke(app, ["signature", "placeholders"])
    assert result.exit_code == 0 and "{{displayName}}" in result.output
