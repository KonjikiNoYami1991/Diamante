"""`diamante bulk ...`: align objects with a source, clone an account, bulk CSV changes.

Every change is a plan, printed in full, then either recorded as a dry run (``--dry-run``)
or, with write mode enabled in the receiver's profile and after confirmation, executed.
Exit codes: 0 ok (or nothing to do), 1 a step failed, 2 usage or connection error.
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from diamante.cli.compare_cmd import print_comparison
from diamante.core import secrets
from diamante.core.errors import ConfigError, DiamanteError
from diamante.core.i18n import t, tr
from diamante.core.profiles import Profile, ProfileStore
from diamante.core.redact import redact
from diamante.core.tls import TlsMode
from diamante.core.writes import WriteModeDisabled, require_write_mode
from diamante.modules.accounts import plans
from diamante.modules.bulk import align, clone, csvbulk
from diamante.modules.bulk.align import Pick, Sessions, Target

bulk_app = typer.Typer(
    help="Bulk changes (write mode): align with a source, clone an account, CSV.",
    no_args_is_help=True,
)

ProfileOpt = Annotated[str | None, typer.Option("--profile", "-p", help="Profile name.")]
ToOpt = Annotated[
    str | None,
    typer.Option("--to-profile", help="Profile of the receivers (default: --profile)."),
]
DryRunOpt = Annotated[
    bool, typer.Option("--dry-run", help="Show and log the plans; send no change.")
]
YesOpt = Annotated[bool, typer.Option("--yes", "-y", help="Do not ask for confirmation.")]


def _fail(message: str, code: int = 2) -> None:
    typer.secho(message, fg=typer.colors.RED, err=True)
    raise typer.Exit(code)


def _profile(store: ProfileStore, name: str | None) -> Profile:
    if not name:
        _fail(t("cli.missing_profile"))
    try:
        return store.get(name)
    except ConfigError as exc:
        _fail(str(exc))
    raise AssertionError("unreachable")


def _sessions(*profiles: Profile) -> Sessions:
    for p in {p.id: p for p in profiles}.values():
        if p.tls_mode is TlsMode.INSECURE:
            typer.secho(t("tls.insecure_warning"), fg=typer.colors.RED, err=True)
    return Sessions(lambda p: secrets.require_password(p.id))


def _check_write(profile: Profile, dry_run: bool) -> None:
    if dry_run:
        return
    try:
        require_write_mode(profile)
    except WriteModeDisabled:
        _fail(t("write.disabled", name=profile.name), 1)


def _print_plan(plan: plans.Plan) -> None:
    for line in plan.as_change().describe(max_lines=1000):
        typer.echo(line)
    typer.echo("")


def _run(sessions: Sessions, profile: Profile, plan: plans.Plan, *, dry_run: bool) -> bool:
    client = None if dry_run else sessions.get(profile)
    results = plans.run_plan(client, profile, plan, dry_run=dry_run)
    for i, r in enumerate(results, start=1):
        ok = r.result in ("ok", "dry-run")
        typer.secho(
            f"{i}. [{plans.result_text(r.result)}] {r.summary}",
            fg=typer.colors.GREEN if ok else typer.colors.RED,
        )
        if not ok and r.rollback:
            typer.echo(f"   {t('plan.undo')}: {r.rollback}")
    return plans.plan_succeeded(results)


def _confirm(dry_run: bool, yes: bool) -> None:
    if dry_run:
        typer.secho(t("write.dry_run_notice"), fg=typer.colors.YELLOW)
    elif not yes:
        typer.confirm(t("write.confirm"), abort=True)


# --------------------------------------------------------------------------- align
@bulk_app.command("align")
def align_cmd(
    kind: Annotated[str, typer.Argument(help="account, cos, dl or calendar.")],
    source: Annotated[str, typer.Argument(help="The object to copy from.")],
    receivers: Annotated[list[str], typer.Argument(help="One or more objects to change.")],
    profile: ProfileOpt = None,
    to_profile: ToOpt = None,
    pick: Annotated[
        list[str] | None,
        typer.Option(
            "--pick",
            help="section[:key[=value]], repeatable: e.g. attrs:zimbraFeatureCalendarEnabled, "
            "attrs:zimbraZimletAvailableZimlets=com_x, memberships, aliases:a@example.org, "
            "members, shares. Without --pick only the differences are shown.",
        ),
    ] = None,
    show_hidden: Annotated[
        bool, typer.Option("--show-hidden", help="Also show identity attributes.")
    ] = False,
    dry_run: DryRunOpt = False,
    yes: YesOpt = False,
) -> None:
    """Make one or more receivers like a source, for the chosen rows only."""
    if kind not in align.KINDS:
        _fail(t("bulk.bad_kind", valid=", ".join(align.KINDS)))
    store = ProfileStore()
    src_profile = _profile(store, profile)
    dst_profile = _profile(store, to_profile) if to_profile else src_profile
    try:
        picks = [Pick.parse(p) for p in pick or []]
    except ValueError as exc:
        _fail(str(exc))
    if picks:
        _check_write(dst_profile, dry_run)
    failed = False
    with _sessions(src_profile, dst_profile) as sessions:
        try:
            snap, others = align.read_all(
                sessions,
                kind,
                Target(src_profile, source),
                [Target(dst_profile, r) for r in receivers],
            )
            if not picks:
                print_comparison(
                    align.comparison(snap, others, show_hidden=show_hidden),
                    only_differences=True,
                )
                return
            planned = align.plan_all(sessions, snap, others, picks)
        except ValueError as exc:
            _fail(str(exc))
        except DiamanteError as exc:
            _fail(str(redact(str(exc))))
        todo = []
        for item in planned:
            if item.plan is None:
                typer.secho(f"{item.target.name}: {item.error}", fg=typer.colors.RED, err=True)
                failed = True
                continue
            _print_plan(item.plan)
            if item.plan.steps:
                todo.append(item)
        if not todo:
            typer.echo(t("account.nothing_to_do"))
            raise typer.Exit(1 if failed else 0)
        _confirm(dry_run, yes)
        for item in todo:
            assert item.plan is not None
            typer.secho(item.plan.title, bold=True)
            try:
                ok = _run(sessions, item.target.profile, item.plan, dry_run=dry_run)
            except DiamanteError as exc:
                typer.secho(str(redact(str(exc))), fg=typer.colors.RED, err=True)
                ok = False
            failed = failed or not ok
    if failed:
        _fail(t("bulk.some_failed"), 1)


# --------------------------------------------------------------------------- clone
@bulk_app.command("clone")
def clone_cmd(
    source: Annotated[str, typer.Argument(help="The account to copy.")],
    new_name: Annotated[str, typer.Argument(help="Address of the new account.")],
    profile: ProfileOpt = None,
    to_profile: ToOpt = None,
    attr: Annotated[
        list[str] | None,
        typer.Option("--attr", help="Copy only these attributes (repeatable; default all)."),
    ] = None,
    set_: Annotated[
        list[str] | None,
        typer.Option("--set", help="name=value for the new account (e.g. displayName=...)."),
    ] = None,
    no_lists: Annotated[
        bool, typer.Option("--no-lists", help="Do not add the new account to the lists.")
    ] = False,
    generate_password: Annotated[
        bool, typer.Option("--generate-password", help="Random password, shown once.")
    ] = False,
    no_password: Annotated[
        bool, typer.Option("--no-password", help="No password: the account cannot log in.")
    ] = False,
    dry_run: DryRunOpt = False,
    yes: YesOpt = False,
) -> None:
    """Create a new account with the COS, lists and attributes of an existing one."""
    store = ProfileStore()
    src_profile = _profile(store, profile)
    dst_profile = _profile(store, to_profile) if to_profile else src_profile
    _check_write(dst_profile, dry_run)
    own: dict[str, str] = {}
    for item in set_ or []:
        key, sep, value = item.partition("=")
        if not sep or not key.strip():
            _fail(t("bulk.bad_set", item=item))
        own[key.strip()] = value
    password: str | None = None
    if generate_password:
        password = plans.generate_password()
    elif not no_password and not dry_run:
        password = typer.prompt(t("cli.password_prompt"), hide_input=True, confirmation_prompt=True)
    shown = None if no_password else (password or tr("(dry run)"))
    with _sessions(src_profile, dst_profile) as sessions:
        try:
            snap = align.read_snapshot(sessions.get(src_profile), src_profile, "account", source)
            plan = clone.plan_clone(
                sessions.get(dst_profile),
                snap,
                new_name,
                dst_profile,
                password=shown,
                attrs=attr or None,
                lists=not no_lists,
                own=own,
            )
        except ValueError as exc:
            _fail(str(exc))
        except DiamanteError as exc:
            _fail(str(redact(str(exc))))
        _print_plan(plan)
        _confirm(dry_run, yes)
        try:
            ok = _run(sessions, dst_profile, plan, dry_run=dry_run)
        except DiamanteError as exc:
            _fail(str(redact(str(exc))), 1)
    if not ok:
        _fail(t("account.partial_failure"), 1)
    if generate_password and password and not dry_run:
        typer.secho(t("account.generated_password", password=password), fg=typer.colors.YELLOW)


# --------------------------------------------------------------------------- CSV
@bulk_app.command("csv")
def csv_cmd(
    file: Annotated[Path, typer.Argument(exists=True, dir_okay=False, help="CSV file.")],
    profile: ProfileOpt = None,
    dry_run: DryRunOpt = False,
    yes: YesOpt = False,
) -> None:
    """Apply a CSV with one row per account (see `diamante bulk template`)."""
    prof = _profile(ProfileStore(), profile)
    _check_write(prof, dry_run)
    try:
        rows = csvbulk.parse_csv(file.read_text(encoding="utf-8-sig"))
    except (ValueError, UnicodeDecodeError) as exc:
        _fail(str(exc))
    failed = False
    with _sessions(prof) as sessions:
        try:
            previews = csvbulk.preview(sessions.get(prof), rows)
        except DiamanteError as exc:
            _fail(str(redact(str(exc))))
        todo = []
        for item in previews:
            if item.plan is None:
                typer.secho(
                    t("bulk.row_error", line=item.row.line, error=item.error),
                    fg=typer.colors.RED,
                    err=True,
                )
                failed = True
                continue
            _print_plan(item.plan)
            if item.plan.steps:
                todo.append(item)
        typer.echo(t("bulk.csv_summary", rows=len(previews), changes=len(todo)))
        if not todo:
            raise typer.Exit(1 if failed else 0)
        _confirm(dry_run, yes)
        for item in todo:
            assert item.plan is not None
            typer.secho(item.plan.title, bold=True)
            try:
                ok = _run(sessions, prof, item.plan, dry_run=dry_run)
            except DiamanteError as exc:
                typer.secho(str(redact(str(exc))), fg=typer.colors.RED, err=True)
                ok = False
            failed = failed or not ok
    if failed:
        _fail(t("bulk.some_failed"), 1)


@bulk_app.command("template")
def template_cmd(
    attr: Annotated[
        list[str] | None, typer.Option("--attr", help="Attribute columns (repeatable).")
    ] = None,
) -> None:
    """Print an example CSV header for `diamante bulk csv`."""
    typer.echo(csvbulk.template(attr), nl=False)
