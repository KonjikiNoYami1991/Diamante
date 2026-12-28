"""`diamante account ...`: account lookup (read-only) and planned account changes.

Every change is built as a plan from the account's current state, printed in full, then
either recorded as a dry run (``--dry-run``: no write request is sent) or, with write
mode enabled in the profile and after confirmation, executed step by step.
"""

from __future__ import annotations

import contextlib
import json
from collections.abc import Callable
from typing import Annotated

import typer

from diamante.core import secrets
from diamante.core.errors import ConfigError, DiamanteError
from diamante.core.i18n import t, tr
from diamante.core.profiles import Profile, ProfileStore
from diamante.core.redact import redact
from diamante.core.soap import SoapClient
from diamante.core.tls import TlsMode
from diamante.core.writes import WriteModeDisabled, require_write_mode
from diamante.modules.accounts import api, plans, text

account_app = typer.Typer(
    help="Accounts: look up (read-only); changes need write mode.", no_args_is_help=True
)

ProfileOpt = Annotated[str | None, typer.Option("--profile", "-p", help="Profile name.")]
DryRunOpt = Annotated[
    bool, typer.Option("--dry-run", help="Show and log the plan; send no change.")
]
YesOpt = Annotated[bool, typer.Option("--yes", "-y", help="Do not ask for confirmation.")]


def _fail(message: str, code: int = 1) -> None:
    typer.secho(message, fg=typer.colors.RED, err=True)
    raise typer.Exit(code)


def _profile(name: str | None) -> Profile:
    if not name:
        _fail(t("cli.missing_profile"), 2)
    try:
        return ProfileStore().get(name)
    except ConfigError as exc:
        _fail(str(exc), 2)
    raise AssertionError("unreachable")


def _client(profile: Profile) -> SoapClient:
    if profile.tls_mode is TlsMode.INSECURE:
        typer.secho(t("tls.insecure_warning"), fg=typer.colors.RED, err=True)
    client = SoapClient(profile, lambda: secrets.require_password(profile.id))
    client.login()
    return client


def _apply(
    profile: Profile,
    build: Callable[[SoapClient | None], plans.Plan],
    *,
    dry_run: bool,
    yes: bool,
    needs_reads: bool = True,
    after: Callable[[], None] | None = None,
    after_first: Callable[[], None] | None = None,
) -> None:
    """Build the plan (read-only calls), show it, then dry-run or execute it.

    ``after`` runs when every step succeeded; ``after_first`` when the first step did,
    even if a later one failed (e.g. to show the password of an account just created)."""
    if not dry_run:
        try:
            require_write_mode(profile)
        except WriteModeDisabled:
            _fail(t("write.disabled", name=profile.name))
    client: SoapClient | None = None
    try:
        if needs_reads or not dry_run:
            client = _client(profile)
        try:
            plan = build(client)
        except ValueError as exc:
            _fail(str(exc), 2)
        for line in plan.as_change().describe(max_lines=1000):
            typer.echo(line)
        if not plan.steps:
            return
        if dry_run:
            typer.secho(t("write.dry_run_notice"), fg=typer.colors.YELLOW)
        elif not yes:
            typer.confirm(t("write.confirm"), abort=True)
        results = plans.run_plan(None if dry_run else client, profile, plan, dry_run=dry_run)
    except DiamanteError as exc:
        _fail(str(redact(str(exc))))
    finally:
        if client is not None:
            client.close()
    for i, r in enumerate(results, start=1):
        ok = r.result in ("ok", "dry-run")
        typer.secho(
            f"{i}. [{plans.result_text(r.result)}] {r.summary}",
            fg=typer.colors.GREEN if ok else typer.colors.RED,
        )
        if r.message:
            typer.secho(f"   {r.message}", fg=typer.colors.YELLOW)
        if not ok and r.rollback:
            typer.echo(f"   {t('plan.undo')}: {r.rollback}")
    if after_first is not None and not dry_run and results and results[0].result == "ok":
        after_first()
    if not plans.plan_succeeded(results):
        _fail(t("account.partial_failure"))
    if after is not None and not dry_run:
        after()


def _find(client: SoapClient | None, name: str) -> api.Account:
    assert client is not None
    return api.get_account(client, name)


# --------------------------------------------------------------------------- read-only
@account_app.command("show")
def show(
    name: str,
    profile: ProfileOpt = None,
    as_json: Annotated[bool, typer.Option("--json", help="JSON output.")] = False,
) -> None:
    """Account attributes in words, aliases and distribution lists (``--json``: raw)."""
    prof = _profile(profile)
    try:
        with _client(prof) as client:
            account = api.get_account(client, name)
            lists = api.account_membership(client, account.name)
            cos_names: dict[str, str] = {}
            # class of service by name, best effort (its id when it cannot be read)
            with contextlib.suppress(DiamanteError):
                cos_names = {} if as_json else {c.id: c.name for c in api.all_cos(client)}
    except ValueError as exc:
        _fail(str(exc), 2)
    except DiamanteError as exc:
        _fail(str(redact(str(exc))))
    if as_json:
        typer.echo(
            json.dumps(
                {
                    "name": account.name,
                    "id": account.id,
                    "attrs": account.attrs,
                    "lists": [m.__dict__ for m in lists],
                },
                indent=2,
            )
        )
        return
    typer.echo(f"{account.name}  ({account.id})")
    for label, value in text.rows(account, cos_names):
        typer.echo(f"  {label}: {value}")
    typer.echo(f"  {t('account.aliases')}: {', '.join(account.aliases) or '-'}")
    for m in lists:
        via = f"  (via {m.via})" if m.via else ""
        typer.echo(f"  {t('account.list')}: {m.name}{via}")


@account_app.command("cos")
def cos_list(profile: ProfileOpt = None) -> None:
    """Classes of service (GetAllCos)."""
    prof = _profile(profile)
    try:
        with _client(prof) as client:
            items = api.all_cos(client)
    except DiamanteError as exc:
        _fail(str(redact(str(exc))))
    for c in items:
        typer.echo(f"{c.name}\t{c.id}{'  (default)' if c.default else ''}")


# --------------------------------------------------------------------------- changes
@account_app.command("create")
def create(
    name: str,
    profile: ProfileOpt = None,
    display_name: Annotated[str | None, typer.Option()] = None,
    given_name: Annotated[str | None, typer.Option()] = None,
    surname: Annotated[str | None, typer.Option()] = None,
    cos: Annotated[str | None, typer.Option(help="COS name.")] = None,
    generate_password: Annotated[
        bool, typer.Option("--generate-password", help="Random password, shown once.")
    ] = False,
    no_password: Annotated[
        bool, typer.Option("--no-password", help="No password: the account cannot log in.")
    ] = False,
    must_change: Annotated[
        bool, typer.Option(help="Ask for a new password at first login.")
    ] = True,
    dry_run: DryRunOpt = False,
    yes: YesOpt = False,
) -> None:
    """Create an account."""
    prof = _profile(profile)
    password: str | None = None
    if generate_password:
        password = plans.generate_password()
    elif not no_password and not dry_run:
        password = typer.prompt(t("cli.password_prompt"), hide_input=True, confirmation_prompt=True)
    attrs: dict[str, api.AttrValue] = {
        k: v
        for k, v in (("displayName", display_name), ("givenName", given_name), ("sn", surname))
        if v
    }
    if not no_password and must_change:
        attrs["zimbraPasswordMustChange"] = "TRUE"

    def build(client: SoapClient | None) -> plans.Plan:
        if cos:
            assert client is not None
            match = [c for c in api.all_cos(client) if c.name == cos]
            if not match:
                raise ValueError(t("account.unknown_cos", name=cos))
            attrs["zimbraCOSId"] = match[0].id
        shown = None if no_password else (password or tr("(dry run)"))
        return plans.plan_create(name, password=shown, attrs=attrs, cos_name=cos)

    def show_password() -> None:
        if generate_password and password:
            typer.secho(t("account.generated_password", password=password), fg=typer.colors.YELLOW)

    _apply(prof, build, dry_run=dry_run, yes=yes, needs_reads=bool(cos), after_first=show_password)


def _parse_attrs(raw: list[str] | None) -> dict[str, api.AttrValue]:
    attrs: dict[str, api.AttrValue] = {}
    for item in raw or []:
        key, sep, value = item.partition("=")
        key = key.strip()
        if not sep or key not in api.EDITABLE_ATTRS:
            _fail(t("account.bad_attr", item=item, valid=", ".join(sorted(api.EDITABLE_ATTRS))), 2)
        attrs[key] = value
    return attrs


@account_app.command("set")
def set_attrs(
    name: str,
    attrs: Annotated[list[str], typer.Option("--attr", help="name=value (empty removes).")],
    profile: ProfileOpt = None,
    dry_run: DryRunOpt = False,
    yes: YesOpt = False,
) -> None:
    """Change account attributes (only a known, documented set)."""
    parsed = _parse_attrs(attrs)
    _apply(
        _profile(profile),
        lambda c: plans.plan_modify(_find(c, name), parsed),
        dry_run=dry_run,
        yes=yes,
    )


@account_app.command("lock")
def lock(
    name: str,
    profile: ProfileOpt = None,
    status: Annotated[str, typer.Option(help="locked | closed | maintenance")] = "locked",
    dry_run: DryRunOpt = False,
    yes: YesOpt = False,
) -> None:
    """Block logins (zimbraAccountStatus)."""
    if status not in plans.LOCK_STATUSES:
        _fail(t("account.bad_status", valid=", ".join(plans.LOCK_STATUSES)), 2)
    _apply(
        _profile(profile),
        lambda c: plans.plan_status(_find(c, name), status),
        dry_run=dry_run,
        yes=yes,
    )


@account_app.command("unlock")
def unlock(
    name: str, profile: ProfileOpt = None, dry_run: DryRunOpt = False, yes: YesOpt = False
) -> None:
    """Status back to active; clears failed logins and the lockout time if recorded."""
    _apply(
        _profile(profile),
        lambda c: plans.plan_unlock(_find(c, name)),
        dry_run=dry_run,
        yes=yes,
    )


@account_app.command("alias")
def alias(
    name: str,
    profile: ProfileOpt = None,
    add: Annotated[list[str] | None, typer.Option("--add")] = None,
    remove: Annotated[list[str] | None, typer.Option("--remove")] = None,
    dry_run: DryRunOpt = False,
    yes: YesOpt = False,
) -> None:
    """Add or remove aliases."""
    _apply(
        _profile(profile),
        lambda c: plans.plan_aliases(_find(c, name), add or [], remove or []),
        dry_run=dry_run,
        yes=yes,
    )


@account_app.command("lists")
def lists(
    name: str,
    profile: ProfileOpt = None,
    add: Annotated[list[str] | None, typer.Option("--add", help="List address.")] = None,
    remove: Annotated[list[str] | None, typer.Option("--remove", help="List address.")] = None,
    dry_run: DryRunOpt = False,
    yes: YesOpt = False,
) -> None:
    """Add the account to, or remove it from, distribution lists."""

    def build(c: SoapClient | None) -> plans.Plan:
        assert c is not None
        return plans.plan_lists(c, _find(c, name), add or [], remove or [])

    _apply(_profile(profile), build, dry_run=dry_run, yes=yes)


@account_app.command("password")
def password(
    name: str,
    profile: ProfileOpt = None,
    generate: Annotated[bool, typer.Option("--generate", help="Random, shown once.")] = False,
    must_change: Annotated[bool, typer.Option(help="Change at next login.")] = True,
    dry_run: DryRunOpt = False,
    yes: YesOpt = False,
) -> None:
    """Reset the password (the old one cannot be restored)."""
    if dry_run:
        new = tr("(dry run)")
    elif generate:
        new = plans.generate_password()
    else:
        new = typer.prompt(t("cli.password_prompt"), hide_input=True, confirmation_prompt=True)

    def show_password() -> None:
        if generate:
            typer.secho(t("account.generated_password", password=new), fg=typer.colors.YELLOW)

    _apply(
        _profile(profile),
        lambda c: plans.plan_password(_find(c, name), new, must_change=must_change),
        dry_run=dry_run,
        yes=yes,
        after_first=show_password,
    )


@account_app.command("offboard")
def offboard(
    name: str,
    profile: ProfileOpt = None,
    status: Annotated[str, typer.Option(help="locked | closed | maintenance | keep")] = "locked",
    hide: Annotated[bool, typer.Option(help="Hide from the address book.")] = True,
    remove_lists: Annotated[bool, typer.Option(help="Remove from distribution lists.")] = True,
    forward_to: Annotated[str | None, typer.Option(help="Forward new mail here.")] = None,
    local_copy: Annotated[bool, typer.Option(help="Keep a copy when forwarding.")] = True,
    auto_reply: Annotated[str | None, typer.Option(help="Automatic reply text.")] = None,
    remove_aliases: Annotated[bool, typer.Option(help="Remove every alias.")] = False,
    note: Annotated[str | None, typer.Option(help="Administrator note (zimbraNotes).")] = None,
    dry_run: DryRunOpt = False,
    yes: YesOpt = False,
) -> None:
    """Offboarding: lock, hide, remove from lists, forward, auto-reply, as one plan."""
    if status != "keep" and status not in plans.LOCK_STATUSES:
        _fail(t("account.bad_status", valid=", ".join((*plans.LOCK_STATUSES, "keep"))), 2)
    options = plans.OffboardingOptions(
        status=None if status == "keep" else status,
        hide_in_gal=hide,
        remove_from_lists=remove_lists,
        forward_to=forward_to,
        keep_local_copy=local_copy,
        auto_reply=auto_reply,
        remove_aliases=remove_aliases,
        note=note,
    )

    def build(c: SoapClient | None) -> plans.Plan:
        assert c is not None
        return plans.plan_offboarding(c, _find(c, name), options)

    _apply(_profile(profile), build, dry_run=dry_run, yes=yes)
