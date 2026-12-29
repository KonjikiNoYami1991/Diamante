"""Snapshots: an object as read today, saved locally to be compared with it later.

A snapshot is the :class:`~diamante.modules.compare.diff.Entity` of an account, a COS, a
list or a calendar's permissions, written as JSON under
``<config>/snapshots/<profile id>/<kind>/<object>/<timestamp>.json``. It holds no secret:
secret attributes are already keyed digests (key in the OS keyring), so they can be
compared with a later reading but not read back. Calendar events are never saved
(mailbox content stays on the server).
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from diamante.core import paths
from diamante.core.i18n import tr
from diamante.core.profiles import Profile
from diamante.modules.compare.diff import Entity

SCHEMA = 1
KINDS = ("account", "cos", "dl", "resource", "domain", "calendar")
LATEST = "latest"


class SnapshotError(ValueError):
    pass


@dataclass(frozen=True)
class SnapshotInfo:
    path: Path
    kind: str
    name: str
    profile: str
    taken_at: datetime


def root() -> Path:
    return paths.config_dir() / "snapshots"


def _object_dir(profile: Profile, kind: str, name: str) -> Path:
    safe = re.sub(r"[^A-Za-z0-9._@-]+", "_", name.lower())[:80] or "object"
    digest = hashlib.sha256(name.lower().encode()).hexdigest()[:8]
    return root() / profile.id / kind / f"{safe}-{digest}"


def save(entity: Entity, profile: Profile, *, now: datetime | None = None) -> Path:
    """Write ``entity`` as a new snapshot (atomic); returns the file."""
    if entity.kind not in KINDS:
        raise SnapshotError(
            tr("Objects of kind '{kind}' are not saved as snapshots.", kind=entity.kind)
        )
    taken = (now or datetime.now(UTC)).astimezone(UTC)
    folder = _object_dir(profile, entity.kind, entity.name)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{taken:%Y%m%dT%H%M%S%fZ}.json"
    data = {
        "schema": SCHEMA,
        "kind": entity.kind,
        "name": entity.name,
        "profile": profile.name,
        "host": profile.host,
        "taken_at": taken.isoformat(),
        "sections": entity.sections,
    }
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), "utf-8")
    os.replace(tmp, path)
    return path


def _info(path: Path, data: dict[str, Any]) -> SnapshotInfo:
    return SnapshotInfo(
        path=path,
        kind=str(data["kind"]),
        name=str(data["name"]),
        profile=str(data.get("profile", "")),
        taken_at=datetime.fromisoformat(str(data["taken_at"])),
    )


def _read(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text("utf-8"))
    except (OSError, ValueError) as exc:
        raise SnapshotError(
            tr("Unreadable snapshot {name}: {exc}", name=path.name, exc=exc)
        ) from exc
    if not isinstance(data, dict) or data.get("schema") != SCHEMA:
        raise SnapshotError(tr("Unsupported snapshot format: {name}", name=path.name))
    if data.get("kind") not in KINDS or not isinstance(data.get("sections"), dict):
        raise SnapshotError(tr("Invalid snapshot: {name}", name=path.name))
    return data


def list_snapshots(
    profile: Profile, kind: str | None = None, name: str | None = None
) -> list[SnapshotInfo]:
    """Snapshots of a profile, newest first (optionally of one kind / object)."""
    base = root() / profile.id
    if kind and name:
        files = sorted(_object_dir(profile, kind, name).glob("*.json"))
    elif kind:
        files = sorted((base / kind).glob("*/*.json"))
    else:
        files = sorted(base.glob("*/*/*.json"))
    out = []
    for path in files:
        try:
            out.append(_info(path, _read(path)))
        except (SnapshotError, KeyError, ValueError):
            continue  # skipped, never fatal for the list
    return sorted(out, key=lambda i: i.taken_at, reverse=True)


def load(path: Path, *, label: str = "snapshot") -> Entity:
    """The entity stored in ``path``; its source reads "<label> <local date time>"."""
    data = _read(path)
    taken = datetime.fromisoformat(str(data["taken_at"])).astimezone()
    sections = {
        str(sid): {str(k): [str(v) for v in vals] for k, vals in section.items()}
        for sid, section in data["sections"].items()
        if isinstance(section, dict)
    }
    return Entity(str(data["kind"]), str(data["name"]), f"{label} {taken:%Y-%m-%d %H:%M}", sections)


def find(profile: Profile, kind: str, name: str, which: str = LATEST) -> Path:
    """The newest snapshot of an object, or the one whose file name starts with ``which``."""
    found = list_snapshots(profile, kind, name)
    if not found:
        raise SnapshotError(
            tr(
                "No snapshot of {name} ({kind}) for profile {name2}.",
                name=name,
                kind=kind,
                name2=profile.name,
            )
        )
    if which == LATEST:
        return found[0].path
    for info in found:
        if info.path.name.startswith(which) or str(info.path) == which:
            return info.path
    raise SnapshotError(tr("Snapshot not found: {which}", which=which))
