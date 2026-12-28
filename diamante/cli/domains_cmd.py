"""`diamante domains ...` and `diamante cos ...`: domains with their accounts, account
limits and settings; classes of service with their policies and who uses them.
Read-only. The monitoring check is ``diamante check domain-limits``."""

from __future__ import annotations

import json
from typing import Annotated, Any

import typer

from diamante.cli.accounts_cmd import ProfileOpt
from diamante.cli.logins_cmd import _read
from diamante.core.i18n import t, tr
from diamante.modules.domains import api, text

domains_app = typer.Typer(
    help="Domains: accounts by class of service, account limits, settings (read-only).",
    no_args_is_help=True,
)
cos_app = typer.Typer(
    help="Classes of service: policies and who uses them (read-only).",
    no_args_is_help=True,
)

JsonOpt = Annotated[bool, typer.Option("--json", help="JSON output.")]


def _emit(rows: list[dict[str, Any]], columns: tuple[str, ...], as_json: bool) -> None:
    if as_json:
        typer.echo(json.dumps(rows, indent=2, ensure_ascii=False, default=str))
        return
    if not rows:
        typer.echo(t("dom.cli.none"))
        return
    for row in rows:
        typer.echo(
            "\t".join(str(row.get(c) if row.get(c) not in (None, "") else "-") for c in columns)
        )


def _limit(used: int, limit: int | None) -> str:
    return f"{used}/{limit}" if limit else str(used)


def _seat_line(name: str, size: str, used: int, limit: api.Limit | None) -> str:
    """``    pro (25.00 GB): 3/1 · 2 over the limit`` (seats by mailbox size)."""
    if limit is None:
        return f"    {name} ({size}): {used} · {t('dom.seats.none')}"
    free = t("dom.seats.over", n=limit.over) if limit.over else t("dom.cli.free", n=limit.free)
    return f"    {name} ({size}): {used}/{limit.max} · {free}"


def domain_row(domain: api.Domain, view: api.Overview) -> dict[str, Any]:
    counts = view.counts.get(domain.name)
    default = view.effective_default(domain)
    return {
        "domain": domain.name,
        "status": domain.status or None,
        "alias_of": domain.alias_of,
        "accounts": None if counts is None or counts.error else counts.total,
        "max_accounts": domain.max_accounts,
        "default_cos": default.name if default else None,
        "error": counts.error if counts and counts.error else None,
    }


@domains_app.command("list")
def domains_list(profile: ProfileOpt = None, as_json: JsonOpt = False) -> None:
    """Every domain: status, accounts (limit), default class of service."""
    view = _read(profile, api.overview)
    rows = [domain_row(d, view) for d in view.domains]
    if not as_json:
        for row, d in zip(rows, view.domains, strict=True):
            row["accounts"] = "?" if row["error"] else _limit(row["accounts"] or 0, d.max_accounts)
            if d.alias_of is not None:
                row["accounts"] = "alias"
    _emit(rows, ("domain", "status", "accounts", "default_cos"), as_json)


@domains_app.command("show")
def domains_show(name: str, profile: ProfileOpt = None, as_json: JsonOpt = False) -> None:
    """One domain: settings, account limits and accounts by class of service."""

    def work(client: Any) -> tuple[api.Domain, api.Overview]:
        domain = api.get_domain(client, name)
        cos = api.all_cos(client)
        counts = {domain.name: api.domain_counts(client, domain.name)}
        return domain, api.Overview([domain], cos, counts)

    domain, view = _read(profile, work)
    counts = view.counts[domain.name]
    default = view.effective_default(domain)
    data = {
        "domain": domain.name,
        "id": domain.id,
        "settings": {k: domain.attrs[k] for k in api.DOMAIN_SETTINGS if k in domain.attrs},
        "effective_default_cos": default.name if default else None,
        "accounts_by_cos": [{"cos": c.cos_name, "accounts": c.count} for c in counts.counts],
        "accounts": None if counts.error else counts.total,
        "count_error": counts.error or None,
        "limits": [
            {
                "cos": x.cos_name or None,
                "used": x.used,
                "max": x.max,
                "free": x.free,
                "over": x.over,
                "size": x.size,
                "percent": round(x.percent, 1),
            }
            for x in view.limits()
        ],
        "deprecated_set": sorted(k for k in domain.attrs if k in api.DEPRECATED),
    }
    if as_json:
        typer.echo(json.dumps(data, indent=2, ensure_ascii=False))
        return
    typer.echo(f"{domain.name}  ({domain.id})")
    rows = text.setting_rows(domain, view)
    if default is None and not domain.default_cos_id:
        rows.append((t("dom.cli.default_cos"), "-"))
    for label, shown in rows:
        typer.echo(f"  {label}: {shown}")
    if counts.error:
        typer.echo(f"  {t('dom.cli.not_counted')}: {counts.error}")
    else:
        typer.echo(f"  {t('dom.cli.accounts')}: {_limit(counts.total, domain.max_accounts)}")
        limits = {x.cos_id: x for x in view.limits_of_domain(domain)}
        typer.echo(f"  {t('dom.cli.seats')}:")
        seen = set()
        for c in counts.counts:
            seen.add(c.cos_id)
            size = text.size_text(view.cos_size(c.cos_id))
            typer.echo(_seat_line(c.cos_name, size, c.count, limits.get(c.cos_id)))
        for cos_id, x in limits.items():
            if cos_id and cos_id not in seen:
                typer.echo(_seat_line(x.cos_name, text.size_text(x.size), 0, x))


@cos_app.command("list")
def cos_list(profile: ProfileOpt = None, as_json: JsonOpt = False) -> None:
    """Every class of service with how many accounts use it."""
    view = _read(profile, api.overview)
    rows = []
    for cos in view.cos:
        usage = view.usage(cos.id)
        rows.append(
            {
                "cos": cos.name,
                "default": cos.default,
                "accounts": sum(n for _d, n in usage),
                "domains": len(usage),
                "default_of": [
                    d.name
                    for d in view.domains
                    if d.alias_of is None and view.effective_default(d) == cos
                ],
            }
        )
    if not as_json:
        for row in rows:
            row["default"] = "default" if row["default"] else ""
            row["default_of"] = ", ".join(row["default_of"])
    _emit(rows, ("cos", "accounts", "domains", "default", "default_of"), as_json)


@cos_app.command("show")
def cos_show(name: str, profile: ProfileOpt = None, as_json: JsonOpt = False) -> None:
    """One class of service: its policies (all attributes with --json)."""

    def work(client: Any) -> tuple[api.Cos, dict[str, str]]:
        cos = api.get_cos(client, name)
        pool = cos.attrs.get("zimbraMailHostPool")
        return cos, api.server_names_by_id(client) if pool else {}

    cos, servers = _read(profile, work)
    if as_json:
        data = {"cos": cos.name, "id": cos.id, "default": cos.default, "attrs": cos.attrs}
        typer.echo(json.dumps(data, indent=2, ensure_ascii=False))
        return
    typer.echo(f"{cos.name}  ({cos.id})" + ("  [default]" if cos.default else ""))
    for label, shown in text.policy_rows(cos, servers):
        typer.echo(f"  {label}: {shown}")


@cos_app.command("usage")
def cos_usage(
    name: str,
    profile: ProfileOpt = None,
    accounts: Annotated[
        bool, typer.Option("--accounts", help="List the accounts too (slower).")
    ] = False,
    as_json: JsonOpt = False,
) -> None:
    """Who uses a class of service: accounts per domain (and the accounts with --accounts)."""

    def work(client: Any) -> tuple[api.Cos, api.Overview, list[api.Member] | None, bool]:
        view = api.overview(client)
        cos = next((c for c in view.cos if c.name.lower() == name.lower()), None)
        if cos is None:
            raise ValueError(tr("Class of service not found: {name}", name=name))
        if not accounts:
            return cos, view, None, False
        members, truncated = api.cos_members(client, cos, view)
        return cos, view, members, truncated

    cos, view, members, truncated = _read(profile, work)
    usage = view.usage(cos.id)
    errors = sorted(c.domain for c in view.counts.values() if c.error)
    if as_json:
        data: dict[str, Any] = {
            "cos": cos.name,
            "domains": [{"domain": d, "accounts": n} for d, n in usage],
            "not_counted": errors,
        }
        if members is not None:
            data["accounts"] = [
                {"account": m.name, "status": m.status or None, "inherited": m.inherited}
                for m in members
            ]
            data["truncated"] = truncated
        typer.echo(json.dumps(data, indent=2, ensure_ascii=False))
        return
    if not usage:
        typer.echo(t("dom.cli.unused", name=cos.name))
    for domain, count in usage:
        typer.echo(f"{domain}\t{count}")
    if errors:
        typer.echo(f"{t('dom.cli.not_counted')}: {', '.join(errors)}")
    if members is not None:
        typer.echo("")
        for m in members:
            how = t("dom.via_default") if m.inherited else ""
            typer.echo("\t".join(x or "-" for x in (m.name, m.status, how)))
        if truncated:
            typer.echo(t("dom.truncated", count=len(members)))
