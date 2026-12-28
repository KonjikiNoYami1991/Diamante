"""Export messages: one folder per message under the chosen folder, containing

* ``message.eml``: the original message, byte for byte;
* ``message.pdf``: headers, text body and the list of attachments (size, SHA-256);
* ``attachments/``: every attachment, plus the content extracted from ``.p7m`` files
  (the ``.p7m`` itself is kept; its signature is not verified).

Exports are reproducible (same message -> same file names and bytes: the PDF is written
in reportlab's invariant mode) and nothing is written outside the chosen folder: every
name is sanitised and every path is checked against the folder.
"""

from __future__ import annotations

import contextlib
import re
import unicodedata
from dataclasses import dataclass, field
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import LongTable, Paragraph, SimpleDocTemplate, Spacer, TableStyle

from diamante import APP_NAME, __version__
from diamante.core.i18n import tr
from diamante.modules.mailbox import mime

MAX_NAME = 80
PDF_MAX_BODY_CHARS = 200_000
_RESERVED = re.compile(r'[<>:"/\\|?*\x00-\x1f\x7f]')
_WINDOWS_DEVICES = {"CON", "PRN", "AUX", "NUL"} | {
    f"{p}{i}" for p in ("COM", "LPT") for i in range(1, 10)
}


@dataclass
class ExportResult:
    message_id: str
    folder: Path | None = None
    files: list[Path] = field(default_factory=list)
    error: str = ""


def safe_name(name: str, fallback: str = "file", max_len: int = MAX_NAME) -> str:
    """A file name that is safe on Windows, macOS and Linux (no path parts)."""
    name = unicodedata.normalize("NFC", name or "")
    name = _RESERVED.sub("_", name.replace("\\", "/").split("/")[-1])
    name = " ".join(name.split()).strip(" .")
    if not name or set(name) <= {"_", "."}:
        name = fallback
    stem, dot, ext = name.rpartition(".")
    if not dot or len(ext) > 10:
        stem, ext = name, ""
    if stem.upper() in _WINDOWS_DEVICES:
        stem = f"_{stem}"
    if len(stem) + len(ext) + 1 > max_len:
        stem = stem[: max(1, max_len - len(ext) - 1)].rstrip(" .")
    return f"{stem}.{ext}" if ext else stem


def inside(root: Path, path: Path) -> Path:
    """``path`` resolved, guaranteed to be inside ``root``."""
    root_r = root.resolve()
    path_r = path.resolve()
    if path_r != root_r and root_r not in path_r.parents:
        raise ValueError(tr("Refusing to write outside the export folder: {path}", path=path))
    return path_r


def message_dir_name(headers: dict[str, str], message_id: str) -> str:
    stamp = "nodate"
    with contextlib.suppress(TypeError, ValueError, IndexError):
        stamp = parsedate_to_datetime(headers.get("Date", "")).strftime("%Y-%m-%d_%H%M%S")
    subject = safe_name(headers.get("Subject", ""), "no-subject", 50).replace(".", "_")
    return safe_name(f"{stamp}_{subject}_{message_id}", message_id, MAX_NAME + 30)


def _write(root: Path, path: Path, data: bytes) -> Path:
    target = inside(root, path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    return target


def _unique_names(attachments: list[mime.Attachment]) -> list[str]:
    seen: set[str] = set()
    names = []
    for i, att in enumerate(attachments, start=1):
        name = safe_name(att.filename, f"attachment-{i}")
        candidate = name
        n = 2
        while candidate.lower() in seen or candidate.lower() in ("message.eml", "message.pdf"):
            stem, dot, ext = name.rpartition(".")
            candidate = f"{stem}_{n}.{ext}" if dot else f"{name}_{n}"
            n += 1
        seen.add(candidate.lower())
        names.append(candidate)
    return names


def export_message(
    raw: bytes, root: Path, message_id: str, *, account: str, folder_path: str = ""
) -> ExportResult:
    root.mkdir(parents=True, exist_ok=True)
    parsed = mime.parse(raw)
    base = inside(root, root / message_dir_name(parsed.headers, safe_name(message_id, "msg")))
    files = [_write(root, base / "message.eml", raw)]
    names = _unique_names(parsed.attachments)
    for att, name in zip(parsed.attachments, names, strict=True):
        files.append(_write(root, base / "attachments" / name, att.data))
    pdf = inside(root, base / "message.pdf")
    write_pdf(parsed, names, pdf, account=account, message_id=message_id, folder_path=folder_path)
    files.append(pdf)
    return ExportResult(message_id, base, files)


# --------------------------------------------------------------------------- PDF
def _para(text: str, style: ParagraphStyle) -> Paragraph:
    return Paragraph(escape(text).replace("\n", "<br/>"), style)


def write_pdf(
    parsed: mime.ParsedMessage,
    names: list[str],
    path: Path,
    *,
    account: str,
    message_id: str,
    folder_path: str = "",
) -> Path:
    styles = getSampleStyleSheet()
    small = ParagraphStyle("small", parent=styles["BodyText"], fontSize=8, leading=10)
    body = ParagraphStyle("body", parent=styles["BodyText"], fontSize=9, leading=11.5)
    margin = 15 * mm
    page_w, _ = A4
    usable = page_w - 2 * margin
    subject = parsed.headers.get("Subject") or tr("(no subject)")

    def footer(canvas: Any, doc: Any) -> None:
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.drawString(margin, 8 * mm, f"{APP_NAME} {__version__} - {account} - {message_id}")
        canvas.drawRightString(page_w - margin, 8 * mm, str(doc.page))
        canvas.restoreState()

    rows = [(k, v) for k, v in parsed.headers.items() if v]
    rows += [("Account", account), (tr("Folder"), folder_path), (tr("Item ID"), message_id)]
    head = LongTable(
        [[_para(k, small), _para(v, small)] for k, v in rows if v],
        colWidths=[28 * mm, usable - 28 * mm],
    )
    head.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("BACKGROUND", (0, 0), (0, -1), colors.whitesmoke),
            ]
        )
    )
    story: list[Any] = [Paragraph(escape(subject), styles["Heading2"]), head, Spacer(1, 5 * mm)]
    text = parsed.text
    if len(text) > PDF_MAX_BODY_CHARS:
        text = text[:PDF_MAX_BODY_CHARS] + tr("\n\n[... truncated: see message.eml]")
    for block in re.split(r"\n\s*\n", text):
        if block.strip():
            story.append(_para(block, body))
    if parsed.attachments:
        story += [Spacer(1, 5 * mm), Paragraph(tr("Attachments"), styles["Heading3"])]
        table = [[_para(h, small) for h in (tr("File"), tr("Type"), "Bytes", tr("SHA-256 / note"))]]
        for att, name in zip(parsed.attachments, names, strict=True):
            note = att.sha256
            if att.extracted_from:
                note += tr(
                    "\nextracted from {extracted_from} (signature not verified)",
                    extracted_from=att.extracted_from,
                )
            if att.note:
                note += f"\n{att.note}"
            table.append(
                [
                    _para(f"attachments/{name}", small),
                    _para(att.content_type, small),
                    _para(str(att.size), small),
                    _para(note, small),
                ]
            )
        grid = LongTable(
            table,
            colWidths=[55 * mm, 32 * mm, 18 * mm, usable - 105 * mm],
            repeatRows=1,
        )
        grid.setStyle(
            TableStyle(
                [
                    ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("BACKGROUND", (0, 0), (-1, 0), colors.whitesmoke),
                ]
            )
        )
        story.append(grid)
    doc = SimpleDocTemplate(
        str(path),
        pagesize=A4,
        leftMargin=margin,
        rightMargin=margin,
        topMargin=margin,
        bottomMargin=margin + 4 * mm,
        title=subject,
        author=APP_NAME,
        invariant=1,
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return path
