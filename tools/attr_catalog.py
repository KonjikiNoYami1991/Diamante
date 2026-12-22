"""Build diamante/modules/accounts/features.json (and the locale keys of its labels)
from attrs.xml, the attribute definitions published in the Carbonio mailbox source:

    https://raw.githubusercontent.com/zextras/carbonio-mailbox/4.23.0/store/src/main/resources/conf/attrs/attrs.xml

Usage: python tools/attr_catalog.py PATH/TO/attrs.xml

Only the attributes listed in tools/feature_labels.py are kept, and only when attrs.xml
says they can be set on an account and are not deprecated. Kept facts: type, single or
many values, allowed values, limits, default class of service value. Run it again when
a newer attrs.xml is published; the tab of the account card reads the JSON file only.
"""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from feature_labels import GROUPS, LABELS, VALUES  # noqa: E402

OUT = ROOT / "diamante" / "modules" / "accounts" / "features.json"
LOCALES = ROOT / "diamante" / "locales"
TYPES = {"boolean", "string", "astring", "enum", "integer", "duration", "email", "cs_emailp"}


def build(path: Path) -> list[dict[str, object]]:
    # attrs.xml of the Carbonio mailbox source, downloaded by the maintainer
    root = ET.parse(path).getroot()  # noqa: S314
    defs = {a.get("name"): a for a in root.iter("attr")}
    out = []
    for name, (group, _it, _en) in LABELS.items():
        node = defs.get(name)
        if node is None:
            raise SystemExit(f"{name}: not in {path}")
        if "account" not in (node.get("optionalIn") or "").split(","):
            raise SystemExit(f"{name}: not an account attribute")
        if node.get("deprecatedSince"):
            raise SystemExit(f"{name}: deprecated since {node.get('deprecatedSince')}")
        kind = node.get("type") or "string"
        if kind not in TYPES:
            raise SystemExit(f"{name}: type {kind} not handled")
        default = [d.text or "" for d in node.findall("defaultCOSValue")]
        entry: dict[str, object] = {
            "name": name,
            "group": group,
            "type": kind,
            "multi": node.get("cardinality") == "multi",
            "default": default,
        }
        if kind == "enum":
            entry["values"] = (node.get("value") or "").split(",")
        for limit in ("min", "max"):
            if node.get(limit) is not None:
                entry[limit] = node.get(limit)
        out.append(entry)
    order = list(GROUPS)
    out.sort(key=lambda e: order.index(str(e["group"])))
    return out


def write_locales(entries: list[dict[str, object]]) -> None:
    used = {v for e in entries for v in e.get("values", [])}  # type: ignore[union-attr]
    for lang, i in (("it", 0), ("en", 1)):
        path = LOCALES / f"{lang}.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data = {k: v for k, v in data.items() if not k.startswith("feat.")}
        for group, words in GROUPS.items():
            data[f"feat.group.{group}"] = words[i]
        for name, (_g, it, en) in LABELS.items():
            data[f"feat.{name}"] = (it, en)[i]
        for value, words in VALUES.items():
            if value in used:
                data[f"feat.v.{value}"] = words[i]
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    entries = build(Path(sys.argv[1]))
    OUT.write_text(json.dumps(entries, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    write_locales(entries)
    print(f"{len(entries)} attributes -> {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
