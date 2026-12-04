"""Signatures tab (CustomTkinter).

Preview is read-only (directory attributes only). "Check mailboxes" opens delegated
sessions (write mode + confirmation, audited per account) and shows per-account
decisions and diffs. "Apply" confirms every change and pushes it (or dry-runs it).
"""

from __future__ import annotations

from pathlib import Path
from tkinter import filedialog
from typing import Any

import customtkinter as ctk

from diamante.core import secrets
from diamante.core.i18n import t
from diamante.core.redact import redact
from diamante.core.soap import SoapClient
from diamante.gui import themes
from diamante.gui.confirm import ask_confirmation
from diamante.gui.util import run_in_background
from diamante.modules.signatures import plans
from diamante.modules.signatures.template import PLACEHOLDERS, Template, TemplateError


def _text(box: ctk.CTkTextbox, lines: list[str], *, editable: bool = False) -> None:
    box.configure(state="normal")
    box.delete("1.0", "end")
    box.insert("end", "\n".join(lines))
    if not editable:
        box.configure(state="disabled")


def _split(raw: str) -> list[str]:
    return [x for x in raw.replace(",", " ").replace(";", " ").split() if x]


class SignaturesTab(ctk.CTkFrame):
    def __init__(self, master: Any, app: Any) -> None:
        super().__init__(master, fg_color="transparent")
        self.app = app
        self.profile = app.current
        self._client: SoapClient | None = None
        self._busy = False
        self.targets: list[plans.Target] = []
        self.decisions: list[plans.Decision] = []
        self.template: Template | None = None
        self.grid_columnconfigure((0, 1), weight=1)
        self.grid_rowconfigure(2, weight=1)

        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.grid(row=0, column=0, columnspan=3, sticky="ew", pady=(0, 6))
        ctk.CTkLabel(bar, text=t("sig.name")).pack(side="left")
        self.name = ctk.CTkEntry(bar, width=160)
        self.name.insert(0, t("sig.default_name"))
        self.name.pack(side="left", padx=6)
        ctk.CTkLabel(bar, text=t("sig.accounts")).pack(side="left", padx=(8, 0))
        self.accounts = ctk.CTkEntry(bar, width=300, placeholder_text="a@example.org b@example.org")
        self.accounts.pack(side="left", padx=6)
        ctk.CTkLabel(bar, text=t("sig.domain")).pack(side="left", padx=(8, 0))
        self.domain = ctk.CTkEntry(bar, width=160, placeholder_text="example.org")
        self.domain.pack(side="left", padx=6)

        ctk.CTkLabel(
            self,
            text=t("sig.placeholders", names=" ".join("{{" + p + "}}" for p in PLACEHOLDERS)),
            wraplength=900,
            justify="left",
        ).grid(row=1, column=0, columnspan=3, sticky="w", pady=(0, 4))

        self.boxes: dict[str, ctk.CTkTextbox] = {}
        for col, kind in enumerate(("html", "text")):
            frame = ctk.CTkFrame(self, fg_color="transparent")
            frame.grid(row=2, column=col, sticky="nsew", padx=(0, 6))
            frame.grid_columnconfigure(0, weight=1)
            frame.grid_rowconfigure(1, weight=1)
            ctk.CTkLabel(frame, text=t(f"sig.{kind}_template")).grid(row=0, column=0, sticky="w")
            ctk.CTkButton(
                frame, text=t("sig.load_file"), width=110, command=lambda k=kind: self._load(k)
            ).grid(row=0, column=1, sticky="e")
            box = ctk.CTkTextbox(frame, wrap="none", height=160)
            box.grid(row=1, column=0, columnspan=2, sticky="nsew")
            self.boxes[kind] = box

        side = ctk.CTkFrame(self)
        side.grid(row=2, column=2, sticky="ns")
        self.writable = bool(self.profile and self.profile.write_mode_enabled)
        self.dry_run = ctk.BooleanVar(value=not self.writable)
        self.overwrite = ctk.BooleanVar(value=False)
        self.set_default = ctk.BooleanVar(value=False)
        ctk.CTkSwitch(side, text=t("write.dry_run"), variable=self.dry_run).pack(
            anchor="w", padx=8, pady=(8, 2)
        )
        ctk.CTkCheckBox(side, text=t("sig.overwrite"), variable=self.overwrite).pack(
            anchor="w", padx=8, pady=2
        )
        ctk.CTkCheckBox(side, text=t("sig.set_default"), variable=self.set_default).pack(
            anchor="w", padx=8, pady=2
        )
        if not self.writable:
            ctk.CTkLabel(
                side,
                text=t("sig.read_only_hint"),
                text_color=themes.WARNING,
                wraplength=220,
                justify="left",
            ).pack(anchor="w", padx=8, pady=(4, 0))

        self.preview_btn = ctk.CTkButton(side, text=t("sig.preview"), command=self.preview)
        self.save_btn = ctk.CTkButton(side, text=t("sig.save_preview"), command=self._save)
        self.check_btn = ctk.CTkButton(side, text=t("sig.check"), command=self.check)
        self.apply_btn = ctk.CTkButton(
            side, text=t("sig.apply"), command=self.apply, fg_color=themes.DANGER
        )
        for b in (self.preview_btn, self.save_btn, self.check_btn, self.apply_btn):
            b.pack(fill="x", padx=8, pady=3)
        self.status = ctk.CTkLabel(side, text="", wraplength=220, justify="left")
        self.status.pack(anchor="w", padx=8, pady=8)

        self.results = ctk.CTkTextbox(self, height=180, wrap="none")
        self.results.grid(row=3, column=0, columnspan=3, sticky="nsew", pady=(6, 0))
        _text(self.results, [t("sig.hint")])
        self._update_buttons()

    # -- helpers ---------------------------------------------------------------
    def _get_client(self) -> SoapClient:
        """Only used from the single worker thread; one login reused by the tab."""
        if self._client is None:
            profile = self.profile
            self._client = SoapClient(profile, lambda: secrets.require_password(profile.id))
            self._client.login()
        return self._client

    def _update_buttons(self) -> None:
        def state(enabled: bool) -> str:
            return "normal" if enabled and not self._busy else "disabled"

        self.preview_btn.configure(state=state(True))
        self.save_btn.configure(state=state(bool(self.targets)))
        self.check_btn.configure(state=state(self.writable and bool(self.targets)))
        self.apply_btn.configure(
            state=state(
                self.writable
                and any(d.action in (plans.CREATE, plans.UPDATE) for d in self.decisions)
            )
        )

    def _set_busy(self, busy: bool, text: str = "") -> None:
        self._busy = busy
        self._update_buttons()
        if text:
            self.status.configure(text=text)

    def _error(self, error: BaseException) -> None:
        self._client = None
        self._set_busy(False, t("queue.error", detail=str(redact(str(error)))))

    def _template(self) -> Template | None:
        bodies = {k: b.get("1.0", "end-1c") for k, b in self.boxes.items()}
        try:
            return Template(
                name=self.name.get().strip(),
                html=bodies["html"] if bodies["html"].strip() else None,
                text=bodies["text"] if bodies["text"].strip() else None,
            )
        except TemplateError as exc:
            self.status.configure(text=str(exc))
            return None

    def _load(self, kind: str) -> None:
        types = [("HTML", "*.html *.htm")] if kind == "html" else [("Text", "*.txt")]
        path = filedialog.askopenfilename(parent=self, filetypes=[*types, ("*", "*")])
        if not path:
            return
        try:
            body = Path(path).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            self.status.configure(text=str(exc))
            return
        _text(self.boxes[kind], [body], editable=True)

    # -- preview (read-only) -----------------------------------------------------
    def preview(self) -> None:
        if self._busy or self.profile is None:
            return
        template = self._template()
        if template is None:
            return
        accounts, domain = _split(self.accounts.get()), self.domain.get().strip() or None
        if not accounts and not domain:
            self.status.configure(text=t("sig.need_targets"))
            return
        self.decisions = []
        self._set_busy(True, t("queue.loading"))

        def work() -> list[plans.Target]:
            return plans.preview(self._get_client(), template, accounts=accounts, domain=domain)

        def done(result: Any, error: BaseException | None) -> None:
            if not self.winfo_exists():
                return
            if error is not None:
                self._error(error)
                return
            self.template, self.targets = template, result
            lines = [t("sig.previewed", count=len(result)), ""]
            for x in result:
                if x.rendered is None:
                    lines.append(f"[error] {x.account}: {x.error}")
                else:
                    lines.append(
                        f"{x.account}  ({t('sig.missing')}: {', '.join(x.rendered.missing) or '-'})"
                    )
            first = next((x for x in result if x.rendered), None)
            if first and first.rendered:
                for ctype, body in first.rendered.contents().items():
                    lines += ["", f"--- {first.account} ({ctype}) ---", body]
            _text(self.results, lines)
            self._set_busy(False, t("sig.previewed", count=len(result)))

        run_in_background(self, work, done)

    def _save(self) -> None:
        if not self.targets:
            return
        folder = filedialog.askdirectory(parent=self)
        if not folder:
            return
        try:
            written = plans.save_preview(self.targets, Path(folder))
        except OSError as exc:
            self.status.configure(text=str(exc))
            return
        self.status.configure(text=t("sig.saved", count=len(written), folder=folder))

    # -- check mailboxes (delegated reads) ------------------------------------------
    def check(self) -> None:
        if self._busy or not self.writable or not self.targets or self.template is None:
            return
        if not ask_confirmation(self, plans.delegation_change(self.targets), dry_run=False):
            return
        template, targets, profile = self.template, self.targets, self.profile
        overwrite, set_default = bool(self.overwrite.get()), bool(self.set_default.get())
        self._set_busy(True, t("sig.checking"))

        def work() -> list[plans.Decision]:
            return plans.analyse(
                self._get_client(),
                profile,
                template,
                targets,
                overwrite=overwrite,
                set_default=set_default,
            )

        def done(result: Any, error: BaseException | None) -> None:
            if not self.winfo_exists():
                return
            if error is not None:
                self._error(error)
                return
            self.decisions = result
            lines: list[str] = []
            for d in result:
                lines.append(f"[{d.action}] {d.account}" + (f"  {d.message}" if d.message else ""))
                lines += [f"    {line}" for line in d.diff_lines()]
            todo = plans.changes(template, result)
            lines += ["", t("sig.to_change", count=len(todo))]
            _text(self.results, lines)
            self._set_busy(False, t("sig.to_change", count=len(todo)))

        run_in_background(self, work, done)

    # -- apply ---------------------------------------------------------------------
    def apply(self) -> None:
        if self._busy or not self.writable or self.template is None:
            return
        template, decisions, profile = self.template, self.decisions, self.profile
        todo = plans.changes(template, decisions)
        if not todo:
            self.status.configure(text=t("account.nothing_to_do"))
            return
        dry_run = bool(self.dry_run.get())
        if not ask_confirmation(self, plans.campaign_change(template, todo), dry_run=dry_run):
            return
        self._set_busy(True, t("queue.working"))

        def work() -> list[tuple[str, str]]:
            client = None if dry_run else self._get_client()
            return plans.push(client, profile, template, decisions, dry_run=dry_run)

        def done(result: Any, error: BaseException | None) -> None:
            if not self.winfo_exists():
                return
            if error is not None:
                self._error(error)
                return
            failed = [r for r in result if r[1] not in ("ok", "dry-run")]
            _text(self.results, [f"{account}: {res}" for account, res in result])
            if not dry_run:
                self.decisions = []  # the mailboxes changed: check again before re-applying
            self._set_busy(
                False,
                t("sig.some_failed", count=len(failed)) if failed else t("account.done"),
            )
            if hasattr(self.app, "log_line"):
                self.app.log_line(
                    f"[{profile.name}] signature '{template.name}': {len(result)} accounts, "
                    f"{len(failed)} failed{' (dry run)' if dry_run else ''}"
                )

        run_in_background(self, work, done)
