"""Helpers to read JSON SOAP values and directory attributes."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from diamante.core.auth import scalar


def as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def as_bool(value: Any) -> bool:
    value = scalar(value)
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in ("1", "true")


def as_int(value: Any, default: int = 0) -> int:
    value = scalar(value)
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def attrs_dict(item: dict[str, Any]) -> dict[str, list[str]]:
    """``a`` children (``{"n": name, "_content": value}``) -> {name: [values]}."""
    result: dict[str, list[str]] = {}
    for a in as_list(item.get("a")):
        if isinstance(a, dict) and a.get("n"):
            value = a.get("_content")
            result.setdefault(str(a["n"]), []).append("" if value is None else str(value))
    return result


def first(attrs: dict[str, list[str]], name: str) -> str | None:
    values = attrs.get(name)
    return values[0] if values else None


def parse_gentime(value: str | None) -> datetime | None:
    """LDAP generalized time (``YYYYMMDDHHMMSS[.fff]Z``) -> aware UTC datetime."""
    if not value:
        return None
    digits = value.strip()[:14]
    if len(digits) != 14 or not digits.isdigit():
        return None
    try:
        return datetime.strptime(digits, "%Y%m%d%H%M%S").replace(tzinfo=UTC)
    except ValueError:
        return None


def human_size(n: int) -> str:
    """Bytes in words: "512 B", "12 KB", "3.4 MB", "1.20 GB" (powers of 1024)."""
    if n < 1024:
        return f"{n} B"
    if n < 1024**2:
        return f"{n / 1024:.0f} KB"
    if n < 1024**3:
        return f"{n / 1024**2:.1f} MB"
    return f"{n / 1024**3:.2f} GB"
