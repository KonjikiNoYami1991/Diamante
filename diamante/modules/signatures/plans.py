"""Signature campaign: preview (read-only) -> analyse (delegated reads) -> push.

1. :func:`preview` renders the template for every account from directory attributes only
   (no mailbox access). What is previewed is exactly what will be pushed.
2. :func:`analyse` opens a delegated session per account (delegated access: write mode,
   one audit entry per account) and reads its signatures to decide, per account:
   ``create``, ``update``, ``unchanged`` or ``exists`` (a signature with the same name
   exists, differs, and overwriting was not chosen: it is left alone).
3. :func:`push` applies the create/update decisions (dry run: nothing is sent), one
   audit entry per account. Accounts are independent: one failure does not stop the rest.
"""

from __future__ import annotations

import difflib
import re
from dataclasses import dataclass, field
from pathlib import Path

from diamante.core.audit import AuditLog
from diamante.core.errors import DiamanteError
from diamante.core.i18n import t
from diamante.core.profiles import Profile
from diamante.core.redact import redact
from diamante.core.soap import DelegatedClient, SoapClient
from diamante.core.writes import PlannedChange, execute, require_write_mode
from diamante.modules.accounts import api as accounts_api
from diamante.modules.accounts.plans import result_text
from diamante.modules.audit_reports import api as directory
from diamante.modules.audit_reports.model import RunControl
from diamante.modules.signatures import api
from diamante.modules.signatures.template import DIRECTORY_ATTRS, Rendered, Template, render

CREATE, UPDATE, UNCHANGED, EXISTS, ERROR = "create", "update", "unchanged", "exists", "error"


def action_text(action: str) -> str:
    """What happens to an account's signature, in words."""
    return t(f"sgp.action.{action}")


def push_result_text(result: str) -> str:
    """A push result (ok, dry-run, error: ...) in words."""
    return result_text(result)


SKIPPED_STATUSES = ("closed",)
DIFF_LINES = 12


@dataclass
class Target:
    account: str
    rendered: Rendered | None = None
    error: str = ""


@dataclass
class Decision:
    account: str
    action: str
    new: dict[str, str] = field(default_factory=dict)
    current: dict[str, str] = field(default_factory=dict)
    sig_id: str = ""
    set_default: bool = False
    message: str = ""

    def diff_lines(self, limit: int = DIFF_LINES) -> list[str]:
        out: list[str] = []
        for ctype, new in self.new.items():
            old = self.current.get(ctype, "")
            if old == new:
                continue
            diff = difflib.unified_diff(
                old.splitlines(),
                new.splitlines(),
                lineterm="",
                n=0,
                fromfile=t("sgp.now", kind=_kind(ctype)),
                tofile=t("sgp.new", kind=_kind(ctype)),
            )
            out += list(diff)
        if len(out) > limit:
            out = [*out[:limit], t("sgp.more_lines", n=len(out) - limit)]
        return out


def _kind(ctype: str) -> str:
    """text/html -> "HTML", text/plain -> "text" (in words)."""
    return t("sgp.kind.html") if ctype == "text/html" else t("sgp.kind.text")


def _attrs() -> tuple[str, ...]:
    return (*DIRECTORY_ATTRS, "zimbraAccountStatus")


def preview(
    client: SoapClient,
    template: Template,
    *,
    accounts: list[str] | None = None,
    domain: str | None = None,
    control: RunControl | None = None,
) -> list[Target]:
    """Render the template for each account (directory reads only)."""
    control = control or RunControl()
    targets: list[Target] = []
    if accounts:
        names = list(dict.fromkeys(a.strip() for a in accounts if a.strip()))
        for i, name in enumerate(names, start=1):
            control.step(i, len(names), name)
            try:
                acc = accounts_api.get_account(client, name, _attrs())
            except (DiamanteError, ValueError) as exc:
                targets.append(Target(name, error=str(redact(str(exc)))))
                continue
            targets.append(Target(acc.name, render(template, acc.name, acc.attrs)))
        return targets
    if not domain:
        raise ValueError(t("sgp.err.targets"))
    found = list(directory.search_accounts(client, domain=domain, attrs=_attrs()))
    for i, acc in enumerate(found, start=1):
        control.step(i, len(found), acc.name)
        status = (acc.attrs.get("zimbraAccountStatus") or [""])[0]
        if status in SKIPPED_STATUSES:
            continue
        targets.append(Target(acc.name, render(template, acc.name, acc.attrs)))
    return sorted(targets, key=lambda t: t.account)


def _decide(
    target: Target,
    template: Template,
    sigs: list[api.Signature],
    default_id: str,
    *,
    overwrite: bool,
    set_default: bool,
) -> Decision:
    assert target.rendered is not None
    new = target.rendered.contents()
    same = next((s for s in sigs if s.name == template.name), None)
    if same is None:
        return Decision(target.account, CREATE, new, set_default=set_default)
    # Only the content types of the template are compared and written; another type
    # already in the signature (e.g. a text version) is left as it is.
    current = {k: v for k, v in same.contents.items() if k in new}
    needs_default = set_default and default_id != same.id
    if current == new:
        if needs_default:
            return Decision(
                target.account,
                UPDATE,
                new,
                current,
                same.id,
                True,
                t("sgp.only_default"),
            )
        return Decision(target.account, UNCHANGED, new, current, same.id)
    if not overwrite:
        return Decision(
            target.account,
            EXISTS,
            new,
            current,
            same.id,
            message=t("sgp.exists"),
        )
    return Decision(target.account, UPDATE, new, current, same.id, needs_default)


def analyse(
    admin: SoapClient,
    profile: Profile,
    template: Template,
    targets: list[Target],
    *,
    overwrite: bool,
    set_default: bool,
    audit: AuditLog | None = None,
    control: RunControl | None = None,
) -> list[Decision]:
    """Read each mailbox's signatures through delegated access (audited per account)."""
    require_write_mode(profile)
    control = control or RunControl()
    decisions: list[Decision] = []
    for i, target in enumerate(targets, start=1):
        control.step(i, len(targets), target.account)
        if target.rendered is None:
            decisions.append(Decision(target.account, ERROR, message=target.error))
            continue
        found: dict[str, object] = {}

        def read(account: str = target.account, found: dict[str, object] = found) -> None:
            with DelegatedClient(admin, account) as session:
                found["sigs"] = api.get_signatures(session)
                found["prefs"] = api.get_prefs(session, (api.PREF_DEFAULT,))

        change = PlannedChange(
            action="mailbox.delegate",
            target=target.account,
            summary=t("sgp.read_one", name=target.account),
            details={"purpose": "signatures"},
        )
        try:
            execute(profile, change, read, dry_run=False, audit=audit)
        except DiamanteError as exc:
            decisions.append(Decision(target.account, ERROR, message=str(redact(str(exc)))))
            continue
        prefs = found.get("prefs") or {}
        assert isinstance(prefs, dict)
        decisions.append(
            _decide(
                target,
                template,
                found.get("sigs") or [],  # type: ignore[arg-type]
                str(prefs.get(api.PREF_DEFAULT, "")),
                overwrite=overwrite,
                set_default=set_default,
            )
        )
    return decisions


def _change(template: Template, d: Decision) -> PlannedChange:
    verb = "create" if d.action == CREATE else "update"
    lines = d.diff_lines() or [t("sgp.chars", n=len(v), kind=_kind(k)) for k, v in d.new.items()]
    if d.set_default:
        lines.append(t("sgp.set_default"))
    if d.message:
        lines.append(d.message)
    return PlannedChange(
        action=f"signature.{verb}",
        target=d.account,
        summary=t(f"sgp.{verb}", name=template.name, account=d.account),
        lines=tuple(lines),
        details={
            "signature": template.name,
            "signature_id": d.sig_id,
            "set_default": d.set_default,
            "chars": {k: len(v) for k, v in d.new.items()},
        },
    )


def changes(template: Template, decisions: list[Decision]) -> list[PlannedChange]:
    return [_change(template, d) for d in decisions if d.action in (CREATE, UPDATE)]


def push(
    admin: SoapClient | None,
    profile: Profile,
    template: Template,
    decisions: list[Decision],
    *,
    dry_run: bool,
    audit: AuditLog | None = None,
    control: RunControl | None = None,
) -> list[tuple[str, str]]:
    """Apply create/update decisions; returns (account, result) for each of them."""
    if not dry_run:
        require_write_mode(profile)
    control = control or RunControl()
    todo = [d for d in decisions if d.action in (CREATE, UPDATE)]
    results: list[tuple[str, str]] = []
    for i, d in enumerate(todo, start=1):
        control.step(i, len(todo), d.account)

        def apply(d: Decision = d) -> None:
            assert admin is not None
            with DelegatedClient(admin, d.account) as session:
                sig_id = d.sig_id
                if d.action == CREATE:
                    sig_id = api.create_signature(session, template.name, d.new)
                elif d.current != d.new:
                    api.modify_signature(session, sig_id, d.new)
                if d.set_default and sig_id:
                    api.set_default_signature(session, sig_id, reply_too=True)

        try:
            results.append(
                (
                    d.account,
                    execute(profile, _change(template, d), apply, dry_run=dry_run, audit=audit),
                )
            )
        except DiamanteError as exc:
            results.append((d.account, f"error: {redact(str(exc))}"))
    return results


def delegation_change(targets: list[Target]) -> PlannedChange:
    """What the user confirms before :func:`analyse` opens delegated sessions."""
    names = [x.account for x in targets if x.rendered is not None]
    return PlannedChange(
        action="mailbox.delegate",
        target=f"{len(names)} accounts",
        summary=t("sgp.read_many", n=len(names)),
        lines=tuple(names),
    )


def campaign_change(template: Template, todo: list[PlannedChange]) -> PlannedChange:
    """One summary of every per-account change, for the confirmation dialog."""
    lines: list[str] = []
    for change in todo:
        lines.append(change.summary)
        lines += [f"    {line}" for line in change.lines]
    return PlannedChange(
        action="signature.push",
        target=f"{len(todo)} accounts",
        summary=t("sgp.campaign", name=template.name, n=len(todo)),
        lines=tuple(lines),
    )


def save_preview(targets: list[Target], folder: Path) -> list[Path]:
    """Write the rendered signature of each account as <account>.html / .txt."""
    folder.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for target in targets:
        if target.rendered is None:
            continue
        safe = re.sub(r"[^A-Za-z0-9@._-]+", "_", target.account)
        for ext, body in (("html", target.rendered.html), ("txt", target.rendered.text)):
            if body is not None:
                path = folder / f"{safe}.{ext}"
                path.write_text(body, encoding="utf-8")
                written.append(path)
    return written
