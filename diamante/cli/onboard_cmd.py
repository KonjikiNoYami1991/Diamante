"""`diamante onboard ...`: onboarding templates (kept per profile on this computer) and a
new employee from a template, as one plan (write mode, confirmation, dry run, audit)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

import typer

from diamante.cli.accounts_cmd import DryRunOpt, ProfileOpt, YesOpt, _apply, _fail, _profile
from diamante.core.i18n import t
from diamante.core.soap import SoapClient
from diamante.modules.accounts.plans import Plan, generate_password
from diamante.modules.onboarding import plans, templates

onboard_app = typer.Typer(
    help="Onboarding: a new employee from a template (changes need write mode).",
    no_args_is_help=True,
)


def _store(profile: str | None) -> templates.TemplateStore:
    return templates.TemplateStore(_profile(profile).id)


def _template(store: templates.TemplateStore, name: str) -> templates.OnboardingTemplate:
    try:
        return store.get(name)
    except KeyError:
        _fail(t("onb.cli.no_template", name=name), 2)
    except templates.TemplateFileError as exc:
        _fail(str(exc), 2)
    raise AssertionError("unreachable")


@onboard_app.command("example")
def example() -> None:
    """Print an example template file (example.org) to start from."""
    typer.echo(json.dumps(templates.to_json([templates.example()]), indent=2, ensure_ascii=False))


@onboard_app.command("list")
def list_templates(profile: ProfileOpt = None) -> None:
    """Templates of the profile."""
    try:
        found = _store(profile).all()
    except templates.TemplateFileError as exc:
        _fail(str(exc), 2)
    if not found:
        typer.echo(t("onb.cli.none"))
    for tpl in found:
        typer.echo(f"{tpl.name}\t@{tpl.domain}\t{tpl.description}")


@onboard_app.command("show")
def show(name: str, profile: ProfileOpt = None) -> None:
    """A template as JSON."""
    tpl = _template(_store(profile), name)
    typer.echo(json.dumps(tpl.model_dump(exclude_none=True), indent=2, ensure_ascii=False))


@onboard_app.command("import")
def import_file(file: Path, profile: ProfileOpt = None) -> None:
    """Add the templates of a file (same name: replaced)."""
    try:
        names = _store(profile).import_file(file)
    except templates.TemplateFileError as exc:
        _fail(str(exc), 2)
    typer.echo(t("onb.imported", count=len(names), names=", ".join(names)))


@onboard_app.command("export")
def export(
    file: Path,
    profile: ProfileOpt = None,
    name: Annotated[list[str] | None, typer.Option("--name", help="Only these templates.")] = None,
) -> None:
    """Write templates to a file to share them (they hold no secrets)."""
    try:
        count = _store(profile).export(file, name)
    except (templates.TemplateFileError, OSError) as exc:
        _fail(str(exc), 2)
    typer.echo(t("onb.exported", count=count, file=str(file)))


@onboard_app.command("remove")
def remove(name: str, profile: ProfileOpt = None, yes: YesOpt = False) -> None:
    """Remove a template from this computer (nothing changes on the server)."""
    store = _store(profile)
    _template(store, name)
    if not yes:
        typer.confirm(t("onb.confirm_remove", name=name), abort=True)
    store.remove(name)
    typer.echo(t("onb.removed", name=name))


@onboard_app.command("run")
def run(
    template: str,
    given: Annotated[str, typer.Option("--given", help="Given name.")],
    surname: Annotated[str, typer.Option("--surname", help="Surname.")],
    profile: ProfileOpt = None,
    display: Annotated[str, typer.Option(help="Display name (default: given surname).")] = "",
    address: Annotated[str, typer.Option(help="Address (default: template pattern).")] = "",
    title: Annotated[str, typer.Option(help="Job title.")] = "",
    phone: Annotated[str, typer.Option(help="Telephone number.")] = "",
    mobile: Annotated[str, typer.Option(help="Mobile number.")] = "",
    dry_run: DryRunOpt = False,
    yes: YesOpt = False,
) -> None:
    """Create a new employee from a template; the generated password is shown once."""
    prof = _profile(profile)
    tpl = _template(templates.TemplateStore(prof.id), template)
    person = plans.Person(
        given,
        surname,
        display,
        address,
        {"title": title, "telephoneNumber": phone, "mobile": mobile},
    )
    password = generate_password()

    def build(client: SoapClient | None) -> Plan:
        assert client is not None
        return plans.plan_onboard(client, tpl, person, password=password)

    def show_password() -> None:
        typer.secho(t("account.generated_password", password=password), fg=typer.colors.YELLOW)

    _apply(prof, build, dry_run=dry_run, yes=yes, after_first=show_password)
