"""Per-watch checkpoint: guarantees that no message is processed twice, also after a
crash or restart.

Message IDs of a mailbox only grow, so the state is a high-water mark plus the ID being
processed. Before the rules run, the ID is written as ``in_progress``; afterwards the
high-water mark moves past it. A message found ``in_progress`` at start-up was
interrupted: it is reported and **not** processed again (at most once).
Files live in ``<config>/watcher/`` and contain only IDs and timestamps.
"""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from diamante.core import paths


def watch_key(profile_id: str, account: str, folder: str) -> str:
    raw = f"{profile_id}|{account.lower()}|{folder}".encode()
    return hashlib.sha256(raw).hexdigest()[:20]


@dataclass
class State:
    account: str
    folder: str
    high_water: int | None = None  # None: never started (baseline not taken yet)
    in_progress: int | None = None
    processed: int = 0
    interrupted: list[int] = field(default_factory=list)
    updated: str = ""


class CheckpointStore:
    def __init__(self, key: str, account: str, folder: str, base: Path | None = None) -> None:
        self.path = (base or paths.config_dir() / "watcher") / f"{key}.json"
        self.state = self._load(account, folder)

    def _load(self, account: str, folder: str) -> State:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            known = {k: data[k] for k in State.__dataclass_fields__ if k in data}
            return State(**known)
        except (OSError, ValueError, TypeError):
            return State(account, folder)

    def save(self) -> None:
        self.state.updated = datetime.now(UTC).isoformat()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(asdict(self.state), indent=2), encoding="utf-8")
        os.replace(tmp, self.path)  # atomic on Windows and POSIX

    # -- lifecycle --------------------------------------------------------------
    def recover(self) -> int | None:
        """An ID left ``in_progress`` by a crash: mark it done without reprocessing."""
        stuck = self.state.in_progress
        if stuck is None:
            return None
        self.state.interrupted = [*self.state.interrupted[-99:], stuck]
        self.state.high_water = max(self.state.high_water or 0, stuck)
        self.state.in_progress = None
        self.save()
        return stuck

    def set_baseline(self, high_water: int) -> None:
        self.state.high_water = high_water
        self.save()

    def begin(self, msg_id: int) -> None:
        self.state.in_progress = msg_id
        self.save()

    def done(self, msg_id: int) -> None:
        self.state.high_water = max(self.state.high_water or 0, msg_id)
        self.state.in_progress = None
        self.state.processed += 1
        self.save()
