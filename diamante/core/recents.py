"""Recently used objects and favourites, per profile, kept on this computer.

Only names are stored (``kind`` + ``name``: e.g. ``account`` / ``alice@example.org``,
``page`` / ``doctor``): no attribute, no secret, no mail content. One JSON file per
profile in ``<config>/recents/<profile id>.json``.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from diamante.core import paths
from diamante.core.i18n import tr
from diamante.core.profiles import atomic_write_json

MAX_RECENT = 15
MAX_FAVOURITES = 50
MAX_NAME = 320
_KIND = re.compile(r"^[a-z][a-z0-9_]{0,31}$")


@dataclass(frozen=True)
class Item:
    kind: str
    name: str


def _valid(kind: str, name: str) -> Item:
    name = name.strip()
    if not _KIND.match(kind) or not name or len(name) > MAX_NAME or "\n" in name:
        raise ValueError(tr("Invalid item: {kind} {name!r}", kind=kind, name=name))
    return Item(kind, name)


class Recents:
    def __init__(self, profile_id: str, path: Path | None = None) -> None:
        if not re.fullmatch(r"[A-Za-z0-9-]{1,64}", profile_id):
            raise ValueError(tr("Invalid profile id"))
        self.path = path or paths.config_dir() / "recents" / f"{profile_id}.json"
        self._recent: list[Item] = []
        self._favourites: list[Item] = []
        self._load()

    def _load(self) -> None:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        for key, target in (("recent", self._recent), ("favourites", self._favourites)):
            for raw in data.get(key, []) if isinstance(data, dict) else []:
                try:
                    target.append(_valid(str(raw.get("kind", "")), str(raw.get("name", ""))))
                except (ValueError, AttributeError):
                    continue

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_json(
            self.path,
            {
                "recent": [{"kind": i.kind, "name": i.name} for i in self._recent],
                "favourites": [{"kind": i.kind, "name": i.name} for i in self._favourites],
            },
        )

    @staticmethod
    def _same(a: Item, b: Item) -> bool:
        return a.kind == b.kind and a.name.lower() == b.name.lower()

    def recent(self) -> list[Item]:
        return list(self._recent)

    def favourites(self) -> list[Item]:
        return list(self._favourites)

    def add_recent(self, kind: str, name: str) -> None:
        item = _valid(kind, name)
        self._recent = [item, *(i for i in self._recent if not self._same(i, item))]
        del self._recent[MAX_RECENT:]
        self._save()

    def is_favourite(self, kind: str, name: str) -> bool:
        item = Item(kind, name.strip())
        return any(self._same(i, item) for i in self._favourites)

    def toggle_favourite(self, kind: str, name: str) -> bool:
        """Add or remove; returns True if it is now a favourite."""
        item = _valid(kind, name)
        if self.is_favourite(kind, name):
            self._favourites = [i for i in self._favourites if not self._same(i, item)]
            self._save()
            return False
        if len(self._favourites) >= MAX_FAVOURITES:
            raise ValueError(
                tr("At most {max_favourites} favourites.", max_favourites=MAX_FAVOURITES)
            )
        self._favourites.append(item)
        self._save()
        return True

    def remove_recent(self, kind: str, name: str) -> bool:
        """Take one object out of the recently used list; True if it was there."""
        item = Item(kind, name.strip())
        kept = [i for i in self._recent if not self._same(i, item)]
        if len(kept) == len(self._recent):
            return False
        self._recent = kept
        self._save()
        return True

    def clear_recent(self) -> None:
        self._recent = []
        self._save()
