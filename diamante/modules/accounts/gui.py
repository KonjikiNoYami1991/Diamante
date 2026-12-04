"""Accounts tab (CustomTkinter).

Looking an account up is read-only. Every change is built as a plan in a worker thread
(read-only calls), confirmed in a dialog that lists every step, then run (or dry-run)
in a worker thread; per-step results are shown and the account is reloaded.
"""

from __future__ import annotations

import contextlib
from collections.abc import Callable
from typing import Any

import customtkinter as ctk

from diamante.core import secrets
from diamante.core.i18n import t
from diamante.core.redact import redact
from diamante.core.soap import SoapClient
from diamante.gui import themes
from diamante.gui.confirm import ask_confirmation
from diamante.gui.dialog import Dialog
from diamante.gui.util import center_on, run_in_background, set_window_icon
from diamante.modules.accounts import api, plans


def _text(box: ctk.CTkTextbox, lines: list[str]) -> None:
    box.configure(state="normal")
    box.delete("1.0", "end")
    box.insert("end", "\n".join(lines))
    box.configure(state="disabled")


class AccountsTab(ctk.CTkFrame):
    def __init__(self, master: Any, app: Any) -> None:
        super().__init__(master, fg_color="transparent")
        self.app = app
        self.profile = app.current
        self._client: SoapClient | None = None
        self._busy = False
        self.account: api.Account | None = None
        self.lists: list[api.Membership] = []
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 6))
        ctk.CTkLabel(bar, text=t("account.account")).pack(side="left")
        self.name = ctk.CTkEntry(bar, width=320, placeholder_text="user@example.org")
        self.name.pack(side="left", padx=6)
        self.name.bind("<Return>", lambda _e: self.load())
        self.load_btn = ctk.CTkButton(bar, text=t("account.load"), width=90, command=self.load)
        self.load_btn.pack(side="left")
        self.new_btn = ctk.CTkButton(bar, text=t("account.new"), width=120, command=self._new)
        self.new_btn.pack(side="left", padx=6)
        self.status = ctk.CTkLabel(bar, text="")
        self.status.pack(side="left", padx=8)

        self.info = ctk.CTkTextbox(self, wrap="word")
        self.info.grid(row=1, column=0, sticky="nsew", padx=(0, 6))
        _text(self.info, [t("account.press_load")])

        side = ctk.CTkFrame(self)
        side.grid(row=1, column=1, sticky="ns")
        writable = bool(self.profile and self.profile.write_mode_enabled)
        self.dry_run = ctk.BooleanVar(value=not writable)
        ctk.CTkSwitch(
            side,
            text=t("write.dry_run"),
            variable=self.dry_run,
            state="normal" if writable else "disabled",
        ).pack(anchor="w", padx=8, pady=(8, 2))
        if not writable:
            ctk.CTkLabel(
                side,
                text=t("queue.read_only_hint"),
                text_color=themes.WARNING,
                wraplength=240,
                justify="left",
            ).pack(anchor="w", padx=8)

        self.buttons: list[ctk.CTkButton] = [self.load_btn, self.new_btn]

        def button(text_key: str, command: Callable[[], None], **kw: Any) -> None:
            b = ctk.CTkButton(side, text=t(text_key), command=command, **kw)
            b.pack(fill="x", padx=8, pady=3)
            self.buttons.append(b)

        self.lock_status = ctk.StringVar(value=plans.LOCK_STATUSES[0])
        ctk.CTkOptionMenu(side, values=list(plans.LOCK_STATUSES), variable=self.lock_status).pack(
            fill="x", padx=8, pady=(10, 3)
        )
        button(
            "account.lock",
            lambda: self._plan(lambda c, a: plans.plan_status(a, self.lock_status.get())),
        )
        button("account.unlock", lambda: self._plan(lambda c, a: plans.plan_status(a, "active")))
        button("account.reset_password", self._reset_password)

        self.alias = ctk.CTkEntry(side, placeholder_text=t("account.alias_hint"))
        self.alias.pack(fill="x", padx=8, pady=(10, 3))
        button(
            "account.alias_add",
            lambda: self._plan(lambda c, a: plans.plan_aliases(a, [self.alias.get()], [])),
        )
        button(
            "account.alias_remove",
            lambda: self._plan(lambda c, a: plans.plan_aliases(a, [], [self.alias.get()])),
        )

        self.dl = ctk.CTkEntry(side, placeholder_text=t("account.list_hint"))
        self.dl.pack(fill="x", padx=8, pady=(10, 3))
        button(
            "account.list_add",
            lambda: self._plan(lambda c, a: plans.plan_lists(c, a, [self.dl.get()], [])),
        )
        button(
            "account.list_remove",
            lambda: self._plan(lambda c, a: plans.plan_lists(c, a, [], [self.dl.get()])),
        )

        button("account.offboard", self._offboard, fg_color=themes.DANGER)

        self.results = ctk.CTkTextbox(self, height=130, wrap="word")
        self.results.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        _text(self.results, [])

    # -- worker plumbing ------------------------------------------------------
    def _get_client(self) -> SoapClient:
        """Only used from the single worker thread; one login reused by the tab."""
        if self._client is None:
            profile = self.profile
            self._client = SoapClient(profile, lambda: secrets.require_password(profile.id))
            self._client.login()
        return self._client

    def _set_busy(self, busy: bool, text: str = "") -> None:
        self._busy = busy
        for b in self.buttons:
            b.configure(state="disabled" if busy else "normal")
        if text:
            self.status.configure(text=text)

    def _error(self, error: BaseException) -> None:
        self._client = None
        self._set_busy(False, t("queue.error", detail=str(redact(str(error)))))

    # -- load ----------------------------------------------------------------
    def load(self, name: str | None = None) -> None:
        name = (name or self.name.get()).strip()
        if self._busy or self.profile is None or not name:
            return
        self._set_busy(True, t("queue.loading"))

        def work() -> tuple[api.Account, list[api.Membership], list[api.Cos]]:
            client = self._get_client()
            account = api.get_account(client, name)
            return account, api.account_membership(client, account.name), api.all_cos(client)

        run_in_background(self, work, self._loaded)

    def _loaded(self, result: Any, error: BaseException | None) -> None:
        if not self.winfo_exists():
            return
        if error is not None:
            self._error(error)
            return
        self.account, self.lists, cos = result
        cos_names = {c.id: c.name for c in cos}
        a = self.account
        lines = [f"{a.name}", f"ID: {a.id}", ""]
        for key in api.ACCOUNT_ATTRS:
            values = a.values(key)
            if not values or key == "zimbraMailAlias":
                continue
            shown = [cos_names.get(v, v) for v in values] if key == "zimbraCOSId" else values
            lines.append(f"{key}: {', '.join(shown)}")
        lines += ["", f"{t('account.aliases')}: {', '.join(a.aliases) or '-'}", ""]
        lines.append(t("account.lists_header", count=len(self.lists)))
        lines += [f"  {m.name}" + (f"  (via {m.via})" if m.via else "") for m in self.lists]
        _text(self.info, lines)
        self._set_busy(False, t("account.loaded", name=a.name))

    # -- plans ---------------------------------------------------------------
    def _plan(
        self,
        build: Callable[[SoapClient, api.Account], plans.Plan],
        *,
        after: Callable[[], None] | None = None,
    ) -> None:
        if self._busy or self.profile is None:
            return
        if self.account is None:
            self.status.configure(text=t("account.press_load"))
            return
        account = self.account
        self._set_busy(True, t("account.planning"))

        def work() -> plans.Plan:
            return build(self._get_client(), account)

        def planned(plan: Any, error: BaseException | None) -> None:
            if not self.winfo_exists():
                return
            if error is not None:
                if isinstance(error, ValueError):
                    self._set_busy(False, str(error))
                else:
                    self._error(error)
                return
            self._set_busy(False)
            self._confirm_and_run(plan, after)

        run_in_background(self, work, planned)

    def _confirm_and_run(self, plan: plans.Plan, after: Callable[[], None] | None) -> None:
        if not plan.steps:
            _text(self.results, [plan.title, *plan.notes])
            self.status.configure(text=t("account.nothing_to_do"))
            return
        dry_run = bool(self.dry_run.get()) or not self.profile.write_mode_enabled
        if not ask_confirmation(self, plan.as_change(), dry_run=dry_run):
            return
        profile = self.profile
        self._set_busy(True, t("queue.working"))

        def work() -> list[plans.StepResult]:
            client = None if dry_run else self._get_client()
            return plans.run_plan(client, profile, plan, dry_run=dry_run)

        def done(results: Any, error: BaseException | None) -> None:
            if not self.winfo_exists():
                return
            if error is not None:
                self._error(error)
                return
            lines = [plan.title]
            for i, r in enumerate(results, start=1):
                lines.append(f"{i}. [{r.result}] {r.summary}")
                if r.message:
                    lines.append(f"     {r.message}")
                if r.result not in ("ok", "dry-run") and r.rollback:
                    lines.append(f"     undo: {r.rollback}")
            lines += [f"note: {n}" for n in plan.notes]
            _text(self.results, lines)
            ok = plans.plan_succeeded(results)
            self._set_busy(False, t("account.done") if ok else t("account.partial_failure"))
            if hasattr(self.app, "log_line"):
                self.app.log_line(
                    f"[{profile.name}] {plan.title}: "
                    f"{'ok' if ok else 'failed'}{' (dry run)' if dry_run else ''}"
                )
            if ok and not dry_run and after is not None:
                after()
            if not dry_run and plan.account and "@" in plan.account:
                self.load(plan.account)

        run_in_background(self, work, done)

    # -- specific actions -------------------------------------------------------
    def _reset_password(self) -> None:
        new = plans.generate_password()
        self._plan(
            lambda c, a: plans.plan_password(a, new, must_change=True),
            after=lambda: PasswordDialog(self, new),
        )

    def _offboard(self) -> None:
        if self.account is None:
            self.status.configure(text=t("account.press_load"))
            return
        dialog = OffboardingDialog(self, self.account.name)
        self.wait_window(dialog)
        if dialog.options is not None:
            options = dialog.options
            self._plan(lambda c, a: plans.plan_offboarding(c, a, options))

    def _new(self) -> None:
        if self._busy or self.profile is None:
            return
        dialog = NewAccountDialog(self)
        self.wait_window(dialog)
        if dialog.values is None:
            return
        name, attrs, cos = dialog.values
        password = plans.generate_password()
        attrs["zimbraPasswordMustChange"] = "TRUE"
        self._set_busy(True, t("account.planning"))

        def work() -> plans.Plan:
            if cos:
                match = [c for c in api.all_cos(self._get_client()) if c.name == cos]
                if not match:
                    raise ValueError(t("account.unknown_cos", name=cos))
                attrs["zimbraCOSId"] = match[0].id
            return plans.plan_create(name, password=password, attrs=attrs, cos_name=cos)

        def planned(plan: Any, error: BaseException | None) -> None:
            if not self.winfo_exists():
                return
            if error is not None:
                self._set_busy(False, str(redact(str(error))))
                return
            self._set_busy(False)
            self._confirm_and_run(plan, lambda: PasswordDialog(self, password))

        run_in_background(self, work, planned)


class _Modal(Dialog):
    def __init__(self, master: Any, title: str, size: str) -> None:
        super().__init__(master)
        self.title(title)
        set_window_icon(self)
        self.geometry(size)
        self.grid_columnconfigure(1, weight=1)
        self.bind("<Escape>", lambda _e: self.destroy())
        self.transient(master.winfo_toplevel())
        center_on(self, master)
        self.after(50, self._grab)

    def _grab(self) -> None:
        # The window may not be viewable yet, or may already be closed.
        with contextlib.suppress(Exception):
            self.grab_set()

    def _buttons(self, row: int, ok_key: str, ok: Callable[[], None]) -> None:
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.grid(row=row, column=0, columnspan=2, sticky="e", padx=12, pady=12)
        ctk.CTkButton(bar, text=t("dialog.cancel"), command=self.destroy).pack(
            side="right", padx=(6, 0)
        )
        ctk.CTkButton(bar, text=t(ok_key), command=ok).pack(side="right")


class OffboardingDialog(_Modal):
    """Collects the offboarding options; ``options`` is None if cancelled."""

    def __init__(self, master: Any, account: str) -> None:
        super().__init__(master, t("account.offboard_title", name=account), "560x470")
        self.options: plans.OffboardingOptions | None = None
        self.status = ctk.StringVar(value=plans.LOCK_STATUSES[0])
        self.hide = ctk.BooleanVar(value=True)
        self.lists = ctk.BooleanVar(value=True)
        self.local_copy = ctk.BooleanVar(value=True)
        self.aliases = ctk.BooleanVar(value=False)
        row = 0
        ctk.CTkLabel(self, text=t("account.off.status")).grid(
            row=row, column=0, sticky="w", padx=12, pady=4
        )
        ctk.CTkOptionMenu(self, values=[*plans.LOCK_STATUSES, "keep"], variable=self.status).grid(
            row=row, column=1, sticky="w", pady=4
        )
        for var, key in (
            (self.hide, "account.off.hide"),
            (self.lists, "account.off.lists"),
            (self.aliases, "account.off.aliases"),
        ):
            row += 1
            ctk.CTkCheckBox(self, text=t(key), variable=var).grid(
                row=row, column=0, columnspan=2, sticky="w", padx=12, pady=4
            )
        row += 1
        ctk.CTkLabel(self, text=t("account.off.forward")).grid(
            row=row, column=0, sticky="w", padx=12, pady=4
        )
        self.forward = ctk.CTkEntry(self, placeholder_text="colleague@example.org")
        self.forward.grid(row=row, column=1, sticky="ew", padx=(0, 12), pady=4)
        row += 1
        ctk.CTkCheckBox(self, text=t("account.off.local_copy"), variable=self.local_copy).grid(
            row=row, column=1, sticky="w", pady=4
        )
        row += 1
        ctk.CTkLabel(self, text=t("account.off.auto_reply")).grid(
            row=row, column=0, sticky="nw", padx=12, pady=4
        )
        self.reply = ctk.CTkTextbox(self, height=90)
        self.reply.grid(row=row, column=1, sticky="ew", padx=(0, 12), pady=4)
        row += 1
        ctk.CTkLabel(self, text=t("account.off.note")).grid(
            row=row, column=0, sticky="w", padx=12, pady=4
        )
        self.note = ctk.CTkEntry(self)
        self.note.grid(row=row, column=1, sticky="ew", padx=(0, 12), pady=4)
        self._buttons(row + 1, "account.off.build", self._ok)

    def _ok(self) -> None:
        status = self.status.get()
        self.options = plans.OffboardingOptions(
            status=None if status == "keep" else status,
            hide_in_gal=bool(self.hide.get()),
            remove_from_lists=bool(self.lists.get()),
            forward_to=self.forward.get().strip() or None,
            keep_local_copy=bool(self.local_copy.get()),
            auto_reply=self.reply.get("1.0", "end").strip() or None,
            remove_aliases=bool(self.aliases.get()),
            note=self.note.get().strip() or None,
        )
        self.destroy()


class NewAccountDialog(_Modal):
    """``values`` = (name, attrs, cos name or None), or None if cancelled."""

    FIELDS = (
        ("name", "account.f.name"),
        ("displayName", "account.f.display_name"),
        ("givenName", "account.f.given_name"),
        ("sn", "account.f.surname"),
        ("cos", "account.f.cos"),
    )

    def __init__(self, master: Any) -> None:
        super().__init__(master, t("account.new"), "520x330")
        self.values: tuple[str, dict[str, api.AttrValue], str | None] | None = None
        self.entries: dict[str, ctk.CTkEntry] = {}
        for row, (key, label) in enumerate(self.FIELDS):
            ctk.CTkLabel(self, text=t(label)).grid(row=row, column=0, sticky="w", padx=12, pady=4)
            entry = ctk.CTkEntry(self)
            entry.grid(row=row, column=1, sticky="ew", padx=(0, 12), pady=4)
            self.entries[key] = entry
        ctk.CTkLabel(self, text=t("account.f.password_note"), wraplength=480, justify="left").grid(
            row=len(self.FIELDS), column=0, columnspan=2, sticky="w", padx=12, pady=4
        )
        self.error = ctk.CTkLabel(self, text="", text_color=themes.DANGER)
        self.error.grid(row=len(self.FIELDS) + 1, column=0, columnspan=2, sticky="w", padx=12)
        self._buttons(len(self.FIELDS) + 2, "account.f.build", self._ok)

    def _ok(self) -> None:
        get = {k: e.get().strip() for k, e in self.entries.items()}
        try:
            name = api.validate_email(get["name"], "account")
        except ValueError as exc:
            self.error.configure(text=str(exc))
            return
        attrs: dict[str, api.AttrValue] = {
            k: get[k] for k in ("displayName", "givenName", "sn") if get[k]
        }
        self.values = (name, attrs, get["cos"] or None)
        self.destroy()


class PasswordDialog(_Modal):
    """Shows a generated password once, selectable for copying; never logged."""

    def __init__(self, master: Any, password: str) -> None:
        super().__init__(master, t("account.password_title"), "460x170")
        ctk.CTkLabel(self, text=t("account.password_once"), wraplength=420, justify="left").grid(
            row=0, column=0, columnspan=2, sticky="w", padx=12, pady=(12, 6)
        )
        entry = ctk.CTkEntry(self, font=ctk.CTkFont(family="Consolas", size=14))
        entry.insert(0, password)
        entry.configure(state="readonly")
        entry.grid(row=1, column=0, columnspan=2, sticky="ew", padx=12)

        def copy() -> None:
            self.clipboard_clear()
            self.clipboard_append(password)

        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.grid(row=2, column=0, columnspan=2, sticky="e", padx=12, pady=12)
        ctk.CTkButton(bar, text=t("dialog.close"), command=self.destroy).pack(
            side="right", padx=(6, 0)
        )
        ctk.CTkButton(bar, text=t("account.copy"), command=copy).pack(side="right")
