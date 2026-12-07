"""When will a mailbox reach its quota? A straight line through the recent readings.

The estimate is a least-squares line over the readings of the last ``window_days``; it
needs at least ``MIN_POINTS`` readings spread over ``MIN_SPAN_DAYS`` days. A flat or
shrinking mailbox has no date. It is an estimate: a migration or a cleanup breaks it.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from diamante.modules.history.store import HistoryStore, Point

MIN_POINTS = 3
MIN_SPAN_DAYS = 2.0
DAY = 86400.0


@dataclass(frozen=True)
class Forecast:
    account: str
    used: float  # bytes, last reading
    limit: float  # bytes
    per_day: float  # bytes per day (least squares)
    days_left: float | None  # None: not growing or not enough data
    full_on: datetime | None
    points: int

    @property
    def percent(self) -> float:
        return 100.0 * self.used / self.limit if self.limit > 0 else 0.0


def slope_per_day(points: list[Point]) -> float | None:
    """Least-squares slope (value per day), or None without enough spread."""
    if len(points) < MIN_POINTS:
        return None
    xs = [p.ts.timestamp() / DAY for p in points]
    if xs[-1] - xs[0] < MIN_SPAN_DAYS:
        return None
    ys = [p.value for p in points]
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    den = sum((x - mx) ** 2 for x in xs)
    if den == 0:
        return None
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys, strict=True)) / den


def forecast_account(
    store: HistoryStore,
    account: str,
    *,
    window_days: int = 30,
    now: datetime | None = None,
    limit: float | None = None,
) -> Forecast | None:
    now = now or datetime.now(UTC)
    since = now - timedelta(days=window_days)
    points = store.series("quota_used", account, since=since)
    if not points:
        return None
    if limit is None:
        limits = store.series("quota_limit", account, since=since)
        limit = limits[-1].value if limits else 0.0
    if limit <= 0:
        return None
    used = points[-1].value
    rate = slope_per_day(points)
    days_left = full_on = None
    if rate is not None and rate > 0:
        days_left = max(0.0, (limit - used) / rate)
        full_on = points[-1].ts + timedelta(days=days_left)
    return Forecast(account, used, limit, rate or 0.0, days_left, full_on, len(points))


def forecast_all(
    store: HistoryStore, *, window_days: int = 30, now: datetime | None = None
) -> list[Forecast]:
    """Every account with a finite quota, soonest to fill first (no date last)."""
    limits = store.latest("quota_limit")
    out = []
    for account in store.subjects("quota_used"):
        found = forecast_account(
            store, account, window_days=window_days, now=now, limit=limits.get(account)
        )
        if found is not None:
            out.append(found)
    return sorted(
        out,
        key=lambda f: (f.days_left is None, f.days_left or 0.0, -f.percent, f.account),
    )
