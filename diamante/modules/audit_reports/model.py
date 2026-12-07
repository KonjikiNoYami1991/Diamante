"""Report data model, independent of the output format."""

from __future__ import annotations

import re
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any


class Cancelled(Exception):
    """The user cancelled the report."""


@dataclass(frozen=True)
class Column:
    key: str
    header_key: str  # i18n key
    kind: str = "text"  # text | int | float | percent | bytes | datetime | bool
    width: int = 20  # approximate width in characters
    label: str = ""  # literal header text, used instead of header_key when set


@dataclass
class Table:
    name_key: str  # i18n key of the sheet / section title
    columns: list[Column]
    rows: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class Report:
    report_id: str
    title_key: str
    profile_name: str
    host: str
    params: dict[str, Any] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)  # i18n keys or plain text
    tables: list[Table] = field(default_factory=list)
    generated_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def file_stem(self) -> str:
        safe = re.sub(r"[^A-Za-z0-9._-]+", "_", self.profile_name).strip("_") or "profile"
        stamp = self.generated_at.astimezone().strftime("%Y%m%d-%H%M")
        return f"{self.report_id}_{safe}_{stamp}"


ProgressFn = Callable[[int, int, str], None]  # (done, total, current item)


@dataclass
class RunControl:
    """Progress reporting and cooperative cancellation for long reports."""

    progress: ProgressFn | None = None
    cancel_event: threading.Event = field(default_factory=threading.Event)

    def step(self, done: int, total: int, item: str = "") -> None:
        if self.cancel_event.is_set():
            raise Cancelled()
        if self.progress is not None:
            self.progress(done, total, item)

    def cancel(self) -> None:
        self.cancel_event.set()
