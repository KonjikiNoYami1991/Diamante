"""Storage volumes (urn:zimbraAdmin, API reference 4.36.3): ``GetAllVolumes``,
``CreateVolume``, ``ModifyVolume``, ``DeleteVolume``, ``SetCurrentVolume`` ("each
request can set only one current volume type").

A volume has an id, a name, a root path on the server's disk, a type (1 primary
messages, 2 secondary messages, 10 index), ``compressBlobs`` with its
``compressionThreshold`` in bytes, and ``isCurrent``. The other fields of the
reference (``mgbits``, ``mbits``, ``fgbits``, ``fbits``) are read-only here.

The reference does not say how to address another server: the requests reach the
mailbox server the profile connects to, and the page says so. Diamante cannot see the
server's disk: a wrong path is refused, or not, by the server alone.
Not yet verified on a real server."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from diamante.core.auth import NS_ADMIN
from diamante.core.i18n import t, tr
from diamante.core.soap import SoapClient
from diamante.core.values import as_bool, as_int, as_list, human_size
from diamante.core.writes import PlannedChange
from diamante.modules.accounts.plans import Plan, Step

PRIMARY, SECONDARY, INDEX = 1, 2, 10
TYPES = (PRIMARY, SECONDARY, INDEX)


@dataclass(frozen=True)
class Volume:
    id: int
    name: str
    rootpath: str
    type: int
    compress: bool = False
    threshold: int = 0
    current: bool = False

    @property
    def type_text(self) -> str:
        return t(f"vol.type.{self.type}") if self.type in TYPES else str(self.type)


def _volume(node: dict[str, Any]) -> Volume:
    return Volume(
        id=as_int(node.get("id"), -1),
        name=str(node.get("name", "")),
        rootpath=str(node.get("rootpath", "")),
        type=as_int(node.get("type"), 0),
        compress=as_bool(node.get("compressBlobs")),
        threshold=as_int(node.get("compressionThreshold"), 0),
        current=as_bool(node.get("isCurrent")),
    )


def list_volumes(client: SoapClient) -> list[Volume]:
    resp = client.call("GetAllVolumesRequest", NS_ADMIN)
    found = [_volume(v) for v in as_list(resp.get("volume")) if isinstance(v, dict)]
    return sorted(found, key=lambda v: (v.type, v.name))


def _checked(name: str, rootpath: str, kind: int, threshold: int) -> tuple[str, str]:
    name, rootpath = name.strip(), rootpath.strip()
    if not name:
        raise ValueError(t("vol.err.name"))
    if not rootpath.startswith("/") or ".." in rootpath.split("/"):
        raise ValueError(t("vol.err.path"))
    if kind not in TYPES:
        raise ValueError(tr("Unknown volume type: {kind}", kind=kind))
    if threshold < 0:
        raise ValueError(t("vol.err.threshold"))
    return name, rootpath


def create_volume(
    client: SoapClient, name: str, rootpath: str, kind: int, compress: bool, threshold: int
) -> None:
    name, rootpath = _checked(name, rootpath, kind, threshold)
    volume = {
        "name": name,
        "rootpath": rootpath,
        "type": kind,
        "compressBlobs": 1 if compress else 0,
        "compressionThreshold": threshold,
    }
    client.call("CreateVolumeRequest", NS_ADMIN, {"volume": volume}, idempotent=False)


def modify_volume(client: SoapClient, volume_id: int, changes: dict[str, Any]) -> None:
    allowed = {"name", "rootpath", "compressBlobs", "compressionThreshold"}
    if not changes or set(changes) - allowed:
        raise ValueError(tr("Nothing to modify, or a field Diamante does not change."))
    client.call(
        "ModifyVolumeRequest",
        NS_ADMIN,
        {"id": volume_id, "volume": dict(changes)},
        idempotent=False,
    )


def set_current(client: SoapClient, volume_id: int, kind: int) -> None:
    client.call(
        "SetCurrentVolumeRequest", NS_ADMIN, {"id": volume_id, "type": kind}, idempotent=False
    )


def delete_volume(client: SoapClient, volume_id: int) -> None:
    client.call("DeleteVolumeRequest", NS_ADMIN, {"id": volume_id}, idempotent=False)


# ------------------------------------------------------------------------- plans
def _yes(value: bool) -> str:
    return t("report.yes") if value else t("report.no")


def _lines(name: str, rootpath: str, kind: int, compress: bool, threshold: int) -> tuple[str, ...]:
    return (
        f"{t('vol.col.name')}: {name}",
        f"{t('vol.col.type')}: {t(f'vol.type.{kind}')}",
        f"{t('vol.col.path')}: {rootpath}",
        f"{t('vol.col.compress')}: {_yes(compress)}",
        f"{t('vol.col.threshold')}: {human_size(threshold)}",
    )


def _step(action: str, target: str, summary: str, lines: tuple[str, ...], details: dict[str, Any],
          run: Any, rollback: str) -> Step:  # fmt: skip
    return Step(
        change=PlannedChange(
            action=action, target=target, summary=summary, lines=lines, details=details
        ),
        run=run,
        rollback=rollback,
    )


def plan_create(
    name: str, rootpath: str, kind: int, compress: bool, threshold: int, existing: list[Volume]
) -> Plan:
    name, rootpath = _checked(name, rootpath, kind, threshold)
    if any(v.name == name or v.rootpath.rstrip("/") == rootpath.rstrip("/") for v in existing):
        raise ValueError(t("vol.err.exists"))
    plan = Plan(title=t("volp.create.title", name=name), account=name)
    plan.steps.append(
        _step(
            "volume.create",
            name,
            t("volp.create", name=name),
            _lines(name, rootpath, kind, compress, threshold),
            {"rootpath": rootpath, "type": kind, "compress": compress, "threshold": threshold},
            lambda c: create_volume(c, name, rootpath, kind, compress, threshold),
            t("volp.create.undo", name=name),
        )
    )
    plan.notes.append(t("volp.path_note"))
    return plan


def plan_modify(volume: Volume, name: str, rootpath: str, compress: bool, threshold: int) -> Plan:
    name, rootpath = _checked(name, rootpath, volume.type, threshold)
    plan = Plan(title=t("volp.modify.title", name=volume.name), account=volume.name)
    changes: dict[str, Any] = {}
    lines = []
    for key, label, old, new, shown in (
        ("name", "vol.col.name", volume.name, name, str),
        ("rootpath", "vol.col.path", volume.rootpath, rootpath, str),
        ("compressBlobs", "vol.col.compress", volume.compress, compress, _yes),
        ("compressionThreshold", "vol.col.threshold", volume.threshold, threshold, human_size),
    ):
        if old != new:
            changes[key] = (1 if new else 0) if isinstance(new, bool) else new
            lines.append(f"{t(label)}: {shown(old)} → {shown(new)}")  # type: ignore[operator]
    if not changes:
        plan.notes.append(t("plan.already_set"))
        return plan
    plan.steps.append(
        _step(
            "volume.modify",
            volume.name,
            t("volp.modify", name=volume.name),
            tuple(lines),
            {"volume_id": volume.id, "changes": changes},
            lambda c: modify_volume(c, volume.id, changes),
            t("volp.modify.undo"),
        )
    )
    if "rootpath" in changes:
        plan.notes.append(t("volp.move_note"))
    return plan


def plan_current(volume: Volume) -> Plan:
    plan = Plan(title=t("volp.current.title", name=volume.name), account=volume.name)
    if volume.current:
        plan.notes.append(t("volp.current.already", name=volume.name))
        return plan
    plan.steps.append(
        _step(
            "volume.current",
            volume.name,
            t("volp.current", name=volume.name, type=volume.type_text),
            (t("volp.current.line"),),
            {"volume_id": volume.id, "type": volume.type},
            lambda c: set_current(c, volume.id, volume.type),
            t("volp.current.undo"),
        )
    )
    return plan


def plan_delete(volume: Volume) -> Plan:
    plan = Plan(title=t("volp.delete.title", name=volume.name), account=volume.name)
    if volume.current:
        plan.notes.append(t("volp.delete.current", name=volume.name))
        return plan
    plan.steps.append(
        _step(
            "volume.delete",
            volume.name,
            t("volp.delete", name=volume.name),
            _lines(volume.name, volume.rootpath, volume.type, volume.compress, volume.threshold),
            {"volume_id": volume.id, "rootpath": volume.rootpath, "type": volume.type},
            lambda c: delete_volume(c, volume.id),
            t("volp.delete.undo"),
        )
    )
    plan.notes.append(t("volp.delete.note"))
    return plan
