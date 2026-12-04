"""Processing rules run on every new message of a watched folder.

Rules are plain classes registered in :data:`RULES` (no plugins are loaded from outside
the package). They only **read** the message and write files under the watch's output
folder: they never change the mailbox. Each rule runs isolated: an exception in one rule
is reported for that message and does not stop the other rules or the watcher.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar

from diamante.modules.mailbox import export, mime
from diamante.modules.mailbox.api import MessageSummary
from diamante.modules.watcher import pec

_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


@dataclass(frozen=True)
class RuleContext:
    account: str
    folder_path: str
    output: Path


@dataclass
class Incoming:
    summary: MessageSummary
    raw: bytes
    parsed: mime.ParsedMessage

    @property
    def id(self) -> str:
        return self.summary.id


def csv_safe(value: object) -> str:
    """A cell that spreadsheet programs will not run as a formula."""
    text = "" if value is None else str(value)
    text = text.replace("\r", " ").replace("\n", " ")
    return "'" + text if text.startswith(_FORMULA_START) else text


def append_csv(root: Path, name: str, header: list[str], row: list[object]) -> Path:
    path = export.inside(root, root / name)
    path.parent.mkdir(parents=True, exist_ok=True)
    new = not path.exists() or path.stat().st_size == 0
    with path.open("a", encoding="utf-8-sig" if new else "utf-8", newline="") as fh:
        writer = csv.writer(fh, delimiter=";")
        if new:
            writer.writerow(header)
        writer.writerow([csv_safe(v) for v in row])
    return path


class Rule:
    id: ClassVar[str] = ""
    title_key: ClassVar[str] = ""

    def handle(self, ctx: RuleContext, msg: Incoming) -> str:
        """Process one message; return a short result line (for the watch log)."""
        raise NotImplementedError


class LogRule(Rule):
    """One CSV line per new message (``messages.csv``)."""

    id = "log"
    title_key = "watch.rule.log"
    HEADER: ClassVar[list[str]] = ["date", "id", "from", "to", "subject", "bytes", "attachments"]

    def handle(self, ctx: RuleContext, msg: Incoming) -> str:
        h = msg.parsed.headers
        date = msg.summary.date.isoformat() if msg.summary.date else h.get("Date", "")
        append_csv(
            ctx.output,
            "messages.csv",
            self.HEADER,
            [
                date,
                msg.id,
                h.get("From", ""),
                h.get("To", ""),
                h.get("Subject", ""),
                len(msg.raw),
                len(msg.parsed.attachments),
            ],
        )
        return "logged"


class ExportRule(Rule):
    """Export like the mailbox module: EML + PDF + attachments (``messages/``)."""

    id = "export"
    title_key = "watch.rule.export"

    def handle(self, ctx: RuleContext, msg: Incoming) -> str:
        result = export.export_message(
            msg.raw,
            export.inside(ctx.output, ctx.output / "messages"),
            msg.id,
            account=ctx.account,
            folder_path=ctx.folder_path,
        )
        return f"exported to {result.folder.name if result.folder else '?'}"


class PecRule(Rule):
    """Italian certified mail (PEC): envelopes and receipts recognised from their
    headers; ``daticert.xml`` and ``postacert.eml`` saved; one line per item in
    ``pec-register.csv``. Other messages are ignored."""

    id = "pec"
    title_key = "watch.rule.pec"
    HEADER: ClassVar[list[str]] = [
        "date",
        "id",
        "kind",
        "transport",
        "receipt",
        "reference",
        "sender",
        "recipients",
        "subject",
        "pec_id",
        "error",
        "files",
    ]

    def handle(self, ctx: RuleContext, msg: Incoming) -> str:
        info = pec.classify(msg.raw)
        if info is None:
            return "not a certified mail message"
        saved: list[str] = []
        folder = export.message_dir_name(msg.parsed.headers, export.safe_name(msg.id, "msg"))
        for att in msg.parsed.attachments:
            if att.filename.lower() in pec.KEEP_FILES:
                path = export.inside(ctx.output, ctx.output / "pec" / folder / att.filename.lower())
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(att.data)
                saved.append(f"pec/{folder}/{att.filename.lower()}")
        data = pec.read_daticert(msg.parsed)
        date = msg.summary.date.isoformat() if msg.summary.date else msg.parsed.headers.get("Date")
        append_csv(
            ctx.output,
            "pec-register.csv",
            self.HEADER,
            [
                date,
                msg.id,
                info.kind,
                info.transport,
                info.receipt,
                info.reference,
                data.get("mittente", ""),
                data.get("destinatari", ""),
                data.get("oggetto", "") or msg.parsed.headers.get("Subject", ""),
                data.get("identificativo", ""),
                data.get("errore", ""),
                " ".join(saved),
            ],
        )
        return f"certified mail: {info.kind}"


RULES: dict[str, type[Rule]] = {r.id: r for r in (LogRule, ExportRule, PecRule)}


def build_rules(ids: list[str]) -> list[Rule]:
    unknown = [i for i in ids if i not in RULES]
    if unknown:
        raise ValueError(f"Unknown rules: {', '.join(unknown)}. Valid: {', '.join(RULES)}")
    if not ids:
        raise ValueError(f"Choose at least one rule: {', '.join(RULES)}")
    return [RULES[i]() for i in dict.fromkeys(ids)]
