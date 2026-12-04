"""Append-only JSONL audit log of write actions (who / when / what / target / result)."""

from __future__ import annotations

import getpass
import json
from collections.abc import Iterator
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from diamante.core import paths
from diamante.core.redact import redact


@dataclass(frozen=True)
class AuditEntry:
    action: str
    target: str
    result: str
    profile: str
    dry_run: bool
    actor: str = field(default_factory=lambda: _local_user())
    timestamp: str = field(default_factory=lambda: datetime.now(UTC).isoformat())
    details: dict[str, Any] = field(default_factory=dict)


def _local_user() -> str:
    try:
        return getpass.getuser()
    except Exception:
        return "unknown"


class AuditLog:
    """Write-once log: entries are only ever appended, never rewritten."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or paths.audit_log_file()

    def record(self, entry: AuditEntry) -> None:
        line = json.dumps(redact(asdict(entry)), ensure_ascii=False, sort_keys=True)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")

    def entries(self) -> Iterator[dict[str, Any]]:
        if not self.path.exists():
            return
        with self.path.open(encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    yield json.loads(line)
