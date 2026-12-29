"""Plans that change a domain's settings or a class of service's policies (ModifyDomain,
ModifyCos): only the values that really change, shown in words, with the old values
as the way back; and plans that create, duplicate or delete a domain, create, copy,
rename or delete a class of service. Same confirmation, dry run and audit as every other plan.

Deleting is refused here, before any request, while the object is in use: a domain
that still has accounts, a class of service that accounts or domains still use, and
the classes of service every server has. The server has the last word on what else
blocks a deletion (lists, resources, aliases of a domain)."""

from __future__ import annotations

from collections.abc import Callable, Collection, Mapping

from diamante.core.attrcat import Attr
from diamante.core.i18n import t, tr
from diamante.core.writes import PlannedChange
from diamante.modules.accounts.plans import Plan, Step
from diamante.modules.domains import api
from diamante.modules.domains.text import value_text

Wanted = Mapping[str, list[str]]


def _changes(before: Mapping[str, list[str]], wanted: Wanted) -> dict[str, list[str]]:
    return {
        k: [v for v in values if v != ""]
        for k, values in wanted.items()
        if [v for v in values if v != ""] != list(before.get(k, []))
    }


def _plan(
    *,
    title: str,
    target: str,
    action: str,
    summary: str,
    before: Mapping[str, list[str]],
    wanted: Wanted,
    label: Callable[[str], str],
    show: Callable[[str, list[str]], str],
    run: Callable[[object, dict[str, list[str]]], None],
) -> Plan:
    plan = Plan(title=title, account=target)
    changes = _changes(before, wanted)
    if not changes:
        plan.notes.append(t("plan.already_set"))
        return plan
    lines = tuple(
        f"{label(k)}: {show(k, list(before.get(k, [])))} → {show(k, v)}" for k, v in changes.items()
    )
    restore = "; ".join(f"{label(k)} = {show(k, list(before.get(k, [])))}" for k in changes)
    plan.steps.append(
        Step(
            change=PlannedChange(
                action=action,
                target=target,
                summary=summary,
                lines=lines,
                details={"attrs": changes, "previous": {k: before.get(k, []) for k in changes}},
            ),
            run=lambda c: run(c, changes),
            rollback=t("plan.restore", values=restore),
        )
    )
    return plan


def plan_domain(domain: api.Domain, wanted: Wanted, cos_names: Mapping[str, str]) -> Plan:
    def show(attr: str, values: list[str]) -> str:
        if not values:
            return t("plan.empty")
        if attr == "zimbraDomainDefaultCOSId":
            return ", ".join(cos_names.get(v, v) for v in values)
        if attr == "zimbraDomainCOSMaxAccounts":
            parts = (v.rpartition(":") for v in values)
            return ", ".join(f"{cos_names.get(c, c)}: {n}" for c, _s, n in parts)
        return ", ".join(value_text(attr, v) for v in values)

    return _plan(
        title=t("dmp.title", name=domain.name),
        target=domain.name,
        action="domain.modify",
        summary=t("dmp.modify", name=domain.name),
        before=domain.attrs,
        wanted=wanted,
        label=lambda a: t(f"dom.set.{a}"),
        show=show,
        run=lambda c, attrs: api.modify_domain(c, domain.id, attrs),  # type: ignore[arg-type]
    )


def plan_cos(cos: api.Cos, wanted: Wanted, servers: Mapping[str, str]) -> Plan:
    def show(attr: str, values: list[str]) -> str:
        if not values:
            return t("plan.empty")
        return ", ".join(value_text(attr, v, servers) for v in values)

    def label(attr: str) -> str:
        if attr == "zimbraMailHostPool":
            return t("dom.pol.zimbraMailHostPool.named")
        return t(f"dom.pol.{attr}")

    return _plan(
        title=t("cpp.title", name=cos.name),
        target=cos.name,
        action="cos.modify",
        summary=t("cpp.modify", name=cos.name),
        before=cos.attrs,
        wanted=wanted,
        label=label,
        show=show,
        run=lambda c, attrs: api.modify_cos(c, cos.id, attrs),  # type: ignore[arg-type]
    )


def _catalog_plan(
    catalog: tuple[Attr, ...],
    *,
    title: str,
    target: str,
    action: str,
    summary: str,
    before: Mapping[str, list[str]],
    wanted: Wanted,
    run: Callable[[object, dict[str, list[str]]], None],
) -> Plan:
    """A plan for attributes of a catalogue: labels and values in words."""
    attrs = {a.name: a for a in catalog}

    def show(name: str, values: list[str]) -> str:
        if not values:
            return t("plan.empty")
        attr = attrs.get(name)
        return ", ".join(attr.words(v) if attr is not None else v for v in values)

    def label(name: str) -> str:
        attr = attrs.get(name)
        return attr.label if attr is not None else name

    return _plan(
        title=title,
        target=target,
        action=action,
        summary=summary,
        before=before,
        wanted=wanted,
        label=label,
        show=show,
        run=run,
    )


def plan_domain_settings(domain: api.Domain, wanted: Wanted) -> Plan:
    """ "All settings" tab of a domain; removing a value goes back to the global one."""
    return _catalog_plan(
        api.domain_catalog(),
        title=t("dmp.title", name=domain.name),
        target=domain.name,
        action="domain.modify",
        summary=t("dmp.modify", name=domain.name),
        before=domain.attrs,
        wanted=wanted,
        run=lambda c, attrs: api.modify_domain(c, domain.id, attrs),  # type: ignore[arg-type]
    )


def plan_cos_settings(cos: api.Cos, wanted: Wanted) -> Plan:
    """ "All settings" tab of a class of service."""
    return _catalog_plan(
        api.cos_catalog(),
        title=t("cpp.title", name=cos.name),
        target=cos.name,
        action="cos.modify",
        summary=t("cpp.modify", name=cos.name),
        before=cos.attrs,
        wanted=wanted,
        run=lambda c, attrs: api.modify_cos(c, cos.id, attrs),  # type: ignore[arg-type]
    )


def _one(
    title: str,
    target: str,
    action: str,
    summary: str,
    lines: tuple[str, ...],
    details: dict[str, object],
    run: Callable[[object], object],
    rollback: str,
) -> Plan:
    plan = Plan(title=title, account=target)
    plan.steps.append(
        Step(
            change=PlannedChange(
                action=action, target=target, summary=summary, lines=lines, details=details
            ),
            run=run,  # type: ignore[arg-type]
            rollback=rollback,
        )
    )
    return plan


def plan_create_domain(
    name: str, attrs: Wanted, existing: Collection[str], cos_names: Mapping[str, str]
) -> Plan:
    name = api.validate_domain_name(name)
    if name in {e.lower() for e in existing}:
        raise ValueError(t("dnew.err.exists", name=name))
    wanted = {k: [v for v in values if v != ""] for k, values in attrs.items()}
    wanted = {k: v for k, v in wanted.items() if v}
    lines = []
    for attr, values in wanted.items():
        shown = (
            ", ".join(cos_names.get(v, v) for v in values)
            if attr == "zimbraDomainDefaultCOSId"
            else ", ".join(value_text(attr, v) for v in values)
        )
        lines.append(f"{t(f'dom.set.{attr}')}: {shown}")
    return _one(
        t("dnew.title", name=name),
        name,
        "domain.create",
        t("dnew.create", name=name),
        tuple(lines),
        {"attrs": wanted},
        lambda c: api.create_domain(c, name, wanted),  # type: ignore[arg-type]
        t("dnew.undo", name=name),
    )


# What a copy of a domain never brings along: what belongs to the original alone (its
# state, host names, the addresses it is reached at, links to outside services) and
# anything that is or holds a certificate, a key or a password.
DUPLICATE_NEVER_GROUPS = frozenset({"access", "external", "calendar"})
# Connections to an outside directory: copied only when asked, and without passwords.
DUPLICATE_DIRECTORY_GROUPS = frozenset({"auth", "gal", "galsync", "autoprov"})
DUPLICATE_NEVER = frozenset(
    {
        "zimbraDomainStatus",
        "zimbraDomainType",
        "zimbraDomainAliasTargetId",
        "zimbraVirtualHostname",
        "zimbraPublicServiceHostname",
        "description",
        "zimbraNotes",
        "zimbraForeignName",
        "zimbraForeignNameHandler",
        "zimbraReverseProxyClientCertCA",
        "zimbraGalInternalSearchBase",
        "zimbraGalSyncInternalSearchBase",
        "zimbraHierarchicalAddressBookRoot",
        "zimbraSpamTrashAlias",
        "carbonioNotificationFrom",
        "carbonioNotificationRecipients",
    }
)
_SECRET_WORDS = ("password", "secret", "privatekey", "certificate", "preauthkey", "dkim")


def duplicate_split(
    domain: api.Domain, *, directory: bool = False
) -> tuple[dict[str, list[str]], list[str]]:
    """What a copy of ``domain`` gets (only values set on the domain itself, among the
    settings Diamante can write) and the names of the settings it has but that stay
    behind. ``directory``: bring the connections to an outside directory too."""
    groups = {a.name: a.group for a in api.domain_catalog()}
    copied: dict[str, list[str]] = {}
    left: list[str] = []
    for attr, values in domain.attrs.items():
        values = [v for v in values if v != ""]
        if not values or attr not in api.domain_allowed():
            continue  # identity, bookkeeping and what Diamante does not write
        group = groups.get(attr, "")
        if (
            attr in DUPLICATE_NEVER
            or group in DUPLICATE_NEVER_GROUPS
            or any(word in attr.lower() for word in _SECRET_WORDS)
            or (group in DUPLICATE_DIRECTORY_GROUPS and not directory)
        ):
            left.append(attr)
        else:
            copied[attr] = values
    return copied, left


def plan_duplicate_domain(
    domain: api.Domain,
    name: str,
    existing: Collection[str],
    cos_names: Mapping[str, str],
    *,
    description: str = "",
    directory: bool = False,
) -> Plan:
    """A new domain with the settings of ``domain``: one CreateDomain. The plan lists
    every setting copied, in words, and says what is not copied."""
    from diamante.modules.compare import words  # labels and values as on the cards

    name = api.validate_domain_name(name)
    title = t("ddup.title", name=name, source=domain.name)
    if name in {e.lower() for e in existing}:
        raise ValueError(t("dnew.err.exists", name=name))
    if domain.alias_of is not None:
        plan = Plan(title=title, account=name)
        plan.notes.append(t("ddup.alias", name=domain.name))
        return plan
    copied, left = duplicate_split(domain, directory=directory)
    if description:
        copied = {"description": [description], **copied}

    def shown(attr: str, values: list[str]) -> str:
        if attr in ("zimbraDomainDefaultCOSId", "zimbraDomainDefaultExternalUserCOSId"):
            return ", ".join(cos_names.get(v, v) for v in values)
        if attr == "zimbraDomainCOSMaxAccounts":
            pairs = (v.rpartition(":") for v in values)
            return ", ".join(f"{cos_names.get(c, c)}: {n}" for c, _sep, n in pairs)
        return ", ".join(words.value("domain", attr, v) for v in values)

    lines = [f"{words.label('domain', a)}: {shown(a, v)}" for a, v in copied.items()]
    plan = _one(
        title,
        name,
        "domain.duplicate",
        t("ddup.create", name=name, source=domain.name, count=len(copied)),
        tuple(lines),
        {"source": domain.name, "attrs": copied, "not_copied": sorted(left)},
        lambda c: api.create_domain(c, name, copied),  # type: ignore[arg-type]
        t("dnew.undo", name=name),
    )
    # one short note each: a long sentence would be cut in the confirmation
    for shown_name in sorted(words.label("domain", a) for a in left):
        plan.notes.append(t("ddup.left", name=shown_name))
    plan.notes += [t("ddup.never"), t("ddup.starts")]
    if directory:
        plan.notes.append(t("ddup.directory_note"))
    return plan


def plan_delete_domain(domain: api.Domain, counts: api.DomainCounts | None) -> Plan:
    """Delete an empty domain. Cannot be undone."""
    plan = Plan(title=t("ddel.title", name=domain.name), account=domain.name)
    if domain.alias_of is None:
        if counts is None or counts.error:
            plan.notes.append(t("ddel.not_counted", name=domain.name))
            return plan
        if counts.total:
            plan.notes.append(t("ddel.has_accounts", name=domain.name, count=counts.total))
            return plan
    done = _one(
        plan.title,
        domain.name,
        "domain.delete",
        t("ddel.delete", name=domain.name),
        (t("ddel.line"),),
        {"domain_id": domain.id, "attrs": dict(domain.attrs)},
        lambda c: api.delete_domain(c, domain.id),  # type: ignore[arg-type]
        t("ddel.undo"),
    )
    done.notes.append(t("ddel.note"))
    return done


def _new_cos_name(name: str, existing: Collection[str]) -> str:
    name = api.validate_cos_name(name)
    if name.lower() in {e.lower() for e in existing}:
        raise ValueError(t("cnew.err.exists", name=name))
    return name


def plan_create_cos(name: str, existing: Collection[str], description: str = "") -> Plan:
    name = _new_cos_name(name, existing)
    attrs = {"description": [description.strip()]} if description.strip() else {}
    return _one(
        t("cnew.title", name=name),
        name,
        "cos.create",
        t("cnew.create", name=name),
        tuple(f"{t('dom.pol.description')}: {v}" for v in attrs.get("description", [])),
        {"attrs": attrs},
        lambda c: api.create_cos(c, name, attrs),  # type: ignore[arg-type]
        t("cnew.undo", name=name),
    )


def plan_copy_cos(cos: api.Cos, name: str, existing: Collection[str]) -> Plan:
    name = _new_cos_name(name, existing)
    return _one(
        t("cnew.title", name=name),
        name,
        "cos.copy",
        t("cnew.copy", name=name, source=cos.name),
        (t("cnew.copy.line", source=cos.name),),
        {"source_id": cos.id, "source": cos.name},
        lambda c: api.copy_cos(c, cos.id, name),  # type: ignore[arg-type]
        t("cnew.undo", name=name),
    )


def plan_rename_cos(cos: api.Cos, name: str, existing: Collection[str]) -> Plan:
    if cos.name in api.BUILT_IN_COS or cos.default:
        raise ValueError(t("cren.err.built_in", name=cos.name))
    name = _new_cos_name(name, existing)
    return _one(
        t("cren.title", name=cos.name),
        cos.name,
        "cos.rename",
        t("cren.rename", old=cos.name, new=name),
        (t("cren.line"),),
        {"cos_id": cos.id, "old": cos.name, "new": name},
        lambda c: api.rename_cos(c, cos.id, name),  # type: ignore[arg-type]
        t("cren.undo", old=cos.name),
    )


def plan_delete_cos(cos: api.Cos, view: api.Overview) -> Plan:
    """Delete a class of service nothing uses. Cannot be undone."""
    plan = Plan(title=t("cdel.title", name=cos.name), account=cos.name)
    if cos.name in api.BUILT_IN_COS or cos.default:
        plan.notes.append(t("cdel.built_in", name=cos.name))
        return plan
    not_counted = sorted(c.domain for c in view.counts.values() if c.error)
    if not_counted:
        plan.notes.append(t("cdel.not_counted", names=", ".join(not_counted)))
        return plan
    usage = view.usage(cos.id)
    if usage:
        total = sum(n for _d, n in usage)
        plan.notes.append(t("cdel.in_use", name=cos.name, count=total, domains=len(usage)))
        return plan
    named = sorted(
        d.name for d in view.domains if d.default_cos_id == cos.id or cos.id in d.cos_max
    )
    if named:
        plan.notes.append(t("cdel.named", name=cos.name, domains=", ".join(named)))
        return plan
    return _one(
        plan.title,
        cos.name,
        "cos.delete",
        t("cdel.delete", name=cos.name),
        (t("cdel.line"),),
        {"cos_id": cos.id, "attrs": dict(cos.attrs)},
        lambda c: api.delete_cos(c, cos.id),  # type: ignore[arg-type]
        t("cdel.undo"),
    )


# ------------------------------------------------------ GAL synchronisation accounts
def plan_gal_create(
    domain: str, source: str, account: str, gal_type: str, server: str, folder: str = ""
) -> Plan:
    from diamante.modules.accounts.api import validate_email
    from diamante.modules.domains import directory

    account = validate_email(account, "account")
    if gal_type not in directory.GAL_TYPES:
        raise ValueError(tr("Unknown GAL type: {gal_type}", gal_type=gal_type))
    lines = [
        f"{t('dir.sync.source')}: {source.strip()}",
        f"{t('dir.sync.type')}: {t(f'dir.sync.type.{gal_type}')}",
        f"{t('dir.sync.server')}: {server.strip()}",
    ]
    if folder.strip():
        lines.append(f"{t('dir.sync.folder')}: {folder.strip()}")
    plan = _one(
        t("galp.create.title", name=account),
        account,
        "gal.create",
        t("galp.create", name=account, domain=domain),
        tuple(lines),
        {"domain": domain, "source": source.strip(), "type": gal_type, "server": server.strip()},
        lambda c: directory.create_gal_account(  # type: ignore[arg-type]
            c, domain, source, account, gal_type, server, folder
        ),
        t("galp.create.undo", name=account),
    )
    plan.notes.append(t("galp.create.note"))
    return plan


def plan_gal_sync(account: object, *, reset: bool = False) -> Plan:
    from diamante.modules.domains import directory

    assert isinstance(account, directory.GalAccount)
    plan = Plan(title=t("galp.sync.title", name=account.name), account=account.name)
    names = [s.name for s in account.sources if s.name]
    if not names:
        plan.notes.append(t("galp.sync.none", name=account.name))
        return plan
    done = _one(
        plan.title,
        account.name,
        "gal.reset" if reset else "gal.sync",
        t("galp.reset" if reset else "galp.sync", name=account.name),
        tuple(f"{t('dir.sync.source')}: {n}" for n in names),
        {"account_id": account.id, "sources": names, "reset": reset},
        lambda c: directory.sync_gal_account(c, account.id, names, reset=reset),  # type: ignore[arg-type]
        t("galp.sync.undo"),
    )
    return done


def plan_gal_delete(account: object) -> Plan:
    from diamante.modules.domains import directory

    assert isinstance(account, directory.GalAccount)
    return _one(
        t("galp.delete.title", name=account.name),
        account.name,
        "gal.delete",
        t("galp.delete", name=account.name),
        (t("galp.delete.line"),),
        {"account_id": account.id, "sources": [s.name for s in account.sources]},
        lambda c: directory.delete_gal_account(c, account.id),  # type: ignore[arg-type]
        t("galp.delete.undo"),
    )


def plan_cert_upload(domain: api.Domain, files: object) -> Plan:
    """Verify on the server, then save certificate and key on the domain. The plan
    and the audit log name the files, never their content."""
    from diamante.modules.domains import directory

    assert isinstance(files, directory.CertFiles)
    cert_name, key_name, chain_name = files.names
    plan = Plan(title=t("certp.title", name=domain.name), account=domain.name)
    plan.steps.append(
        Step(
            change=PlannedChange(
                action="domain.cert_verify",
                target=domain.name,
                summary=t("certp.verify", name=domain.name),
                lines=(t("certp.verify.line"),),
                details={"cert_file": cert_name, "chain_file": chain_name},
            ),
            run=lambda c: directory.verify_or_refuse(c, files),
            rollback=t("certp.verify.undo"),
        )
    )
    lines = [
        t("certp.file.cert", file=cert_name),
        t("certp.file.chain", file=chain_name or t("certp.none")),
        t("certp.file.key", file=key_name),
    ]
    if directory.has_own_cert(domain):
        lines.append(t("certp.replaces"))
    plan.steps.append(
        Step(
            change=PlannedChange(
                action="domain.cert_save",
                target=domain.name,
                summary=t("certp.save", name=domain.name),
                lines=tuple(lines),
                details={
                    "domain_id": domain.id,
                    "cert_file": cert_name,
                    "chain_file": chain_name,
                    "key_file": key_name,
                },
            ),
            run=lambda c: directory.save_cert(c, domain.id, files),
            rollback=t("certp.save.undo"),
        )
    )
    plan.notes.append(t("certp.note.proxy"))
    plan.notes.append(t("certp.note.undo"))
    return plan


def plan_cert_remove(domain: api.Domain) -> Plan:
    from diamante.modules.domains import directory

    if not directory.has_own_cert(domain):
        plan = Plan(title=t("certp.remove.title", name=domain.name), account=domain.name)
        plan.notes.append(t("certp.remove.nothing"))
        return plan
    plan = _one(
        t("certp.remove.title", name=domain.name),
        domain.name,
        "domain.cert_remove",
        t("certp.remove", name=domain.name),
        (t("certp.remove.line"),),
        {"domain_id": domain.id},
        lambda c: directory.remove_cert(c, domain.id),  # type: ignore[arg-type]
        t("certp.remove.undo"),
    )
    plan.notes.append(t("certp.note.proxy"))
    return plan
