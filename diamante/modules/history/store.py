"""Local history of health measures: one SQLite file per profile (standard library).

``<config>/history/<profile id>.sqlite3`` holds rows ``(ts, metric, subject, value)``:

* ``queue``          subject ``server`` or ``server/queue`` -> messages
* ``services_down``  subject ``""``      -> stopped services; ``services_total`` likewise
* ``quota_used``     subject ``account`` -> bytes used; ``quota_limit`` -> bytes (> 0)

Quota rows are kept at most once per account per day (the last reading of the day), the
others at every recording. Nothing secret is stored; quota rows name accounts, so the
file is personal data like the reports. Rows older than the retention are pruned.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from diamante.core import paths
from diamante.core.i18n import tr
from diamante.core.profiles import Profile

METRICS = ("queue", "services_down", "services_total", "quota_used", "quota_limit")
DAILY = ("quota_used", "quota_limit")
SCHEMA = """
CREATE TABLE IF NOT EXISTS points (
    ts INTEGER NOT NULL,
    metric TEXT NOT NULL,
    subject TEXT NOT NULL,
    value REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS points_metric ON points (metric, subject, ts);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""


@dataclass(frozen=True)
class Point:
    ts: datetime
    value: float


def root() -> Path:
    return paths.config_dir() / "history"


def db_path(profile: Profile) -> Path:
    return root() / f"{profile.id}.sqlite3"


def _epoch(dt: datetime) -> int:
    return int(dt.astimezone(UTC).timestamp())


def _day_bounds(dt: datetime) -> tuple[int, int]:
    local = dt.astimezone()
    start = local.replace(hour=0, minute=0, second=0, microsecond=0)
    return _epoch(start), _epoch(start + timedelta(days=1))


class HistoryStore:
    def __init__(self, profile: Profile, path: Path | None = None) -> None:
        self.profile = profile
        self.path = path or db_path(profile)

    @contextmanager
    def _db(self) -> Iterator[sqlite3.Connection]:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.path, timeout=10)
        try:
            conn.executescript(SCHEMA)
            with conn:
                yield conn
        finally:
            conn.close()

    def exists(self) -> bool:
        return self.path.is_file()

    def add(self, rows: Iterable[tuple[str, str, float]], *, at: datetime | None = None) -> int:
        """Store ``(metric, subject, value)`` rows read at ``at`` (default now)."""
        at = at or datetime.now(UTC)
        ts = _epoch(at)
        start, end = _day_bounds(at)
        count = 0
        with self._db() as db:
            for metric, subject, value in rows:
                if metric not in METRICS:
                    raise ValueError(tr("Unknown metric: {metric}", metric=metric))
                if metric in DAILY:
                    db.execute(
                        "DELETE FROM points WHERE metric=? AND subject=? AND ts>=? AND ts<?",
                        (metric, subject, start, end),
                    )
                db.execute(
                    "INSERT INTO points (ts, metric, subject, value) VALUES (?, ?, ?, ?)",
                    (ts, metric, subject, float(value)),
                )
                count += 1
            db.execute(
                "INSERT OR REPLACE INTO meta (key, value) VALUES ('last_recorded', ?)",
                (at.astimezone(UTC).isoformat(),),
            )
        return count

    def series(
        self, metric: str, subject: str = "", *, since: datetime | None = None
    ) -> list[Point]:
        if not self.exists():
            return []
        query = "SELECT ts, value FROM points WHERE metric=? AND subject=?"
        args: list[object] = [metric, subject]
        if since is not None:
            query += " AND ts>=?"
            args.append(_epoch(since))
        with self._db() as db:
            rows = db.execute(query + " ORDER BY ts", args).fetchall()
        return [Point(datetime.fromtimestamp(ts, UTC), value) for ts, value in rows]

    def subjects(self, metric: str) -> list[str]:
        if not self.exists():
            return []
        with self._db() as db:
            rows = db.execute(
                "SELECT DISTINCT subject FROM points WHERE metric=? ORDER BY subject", (metric,)
            ).fetchall()
        return [r[0] for r in rows]

    def latest(self, metric: str) -> dict[str, float]:
        """The last value of every subject of ``metric``."""
        if not self.exists():
            return {}
        with self._db() as db:
            rows = db.execute(
                "SELECT p.subject, p.value FROM points p JOIN ("
                " SELECT subject, MAX(ts) AS ts FROM points WHERE metric=? GROUP BY subject"
                ") m ON p.subject=m.subject AND p.ts=m.ts WHERE p.metric=?",
                (metric, metric),
            ).fetchall()
        return {subject: value for subject, value in rows}

    def last_recorded(self) -> datetime | None:
        if not self.exists():
            return None
        with self._db() as db:
            row = db.execute("SELECT value FROM meta WHERE key='last_recorded'").fetchone()
        return datetime.fromisoformat(row[0]) if row else None

    def prune(self, days: int, *, now: datetime | None = None) -> int:
        """Delete rows older than ``days``; returns how many."""
        if not self.exists():
            return 0
        cutoff = _epoch((now or datetime.now(UTC)) - timedelta(days=days))
        with self._db() as db:
            cur = db.execute("DELETE FROM points WHERE ts<?", (cutoff,))
            return cur.rowcount

    def stats(self) -> dict[str, int]:
        if not self.exists():
            return {}
        with self._db() as db:
            rows = db.execute("SELECT metric, COUNT(*) FROM points GROUP BY metric").fetchall()
        return {metric: n for metric, n in rows}
