"""Build the attribute catalogues of Diamante (and the locale keys of their labels)
from attrs.xml, the attribute definitions published in the Carbonio mailbox source:

    https://raw.githubusercontent.com/zextras/carbonio-mailbox/4.23.0/store/src/main/resources/conf/attrs/attrs.xml

Usage: python tools/attr_catalog.py PATH/TO/attrs.xml

- diamante/modules/accounts/features.json: the features and preferences of an account
  listed in tools/feature_labels.py (locale keys ``feat.*``).
- diamante/modules/servers/config.json: every setting an administrator can give the
  global configuration or a server, except secrets, keys, certificates and values the
  server keeps for itself; those in tools/config_labels.py in words (``cfg.*``), the
  others in the "advanced" group under their own name.

Kept facts: type, single or many values, allowed values, limits, default value, where
the attribute may be set, which services need a restart. No descriptions. Run it again
when a newer attrs.xml is published; the application reads the JSON files only.
"""

from __future__ import annotations

import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from types import ModuleType

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import config_labels  # noqa: E402
import feature_labels  # noqa: E402

LOCALES = ROOT / "diamante" / "locales"
TYPES = {
    "boolean",
    "string",
    "astring",
    "cstring",
    "enum",
    "integer",
    "long",
    "port",
    "duration",
    "email",
    "cs_emailp",
}
# never shown: secrets, keys, certificates, licences, access lists and internal values
SECRET = {
    "zimbraAuthTokenKey", "zimbraSslCaKey", "zimbraSslCaCert", "zimbraSSLPrivateKey",
    "zimbraSSLCertificate", "zimbraCertAuthorityKeySelfSigned",
    "zimbraCertAuthorityCertSelfSigned", "zimbraNetworkLicense", "zimbraNetworkActivation",
    "zimbraFreebusyExchangeAuthPassword", "zimbraShareNotificationMtaAuthPassword",
    "zimbraMyoneloginSamlSigningCert", "zimbraCsrfTokenKey", "zimbraExternalAccountProvisioningKey",
    "zimbraGCMAuthorizationKey", "zimbraTwoFactorAuthTrustedDeviceTokenKey",
    "zimbraAPNSCertificate", "zimbraAPNSCertificatePassword", "carbonioMeshCredentials",
}  # fmt: skip
INTERNAL = {
    "zimbraACE",
    "zimbraConstraint",
    "zimbraServiceInstalled",
    "zimbraComponentAvailable",
    "zimbraSshPublicKey",
    "zimbraMailPurgeSystemPolicy",
    "zimbraProduct",
}


def _secret_like(name: str) -> bool:
    """A newer attrs.xml may add secrets: leave out anything named like one."""
    return bool(re.search(r"(Password|Secret|PrivateKey|TokenKey|Credentials)$", name))


def _entry(node: ET.Element, group: str, default_tag: str) -> dict[str, object]:
    kind = node.get("type") or "string"
    entry: dict[str, object] = {
        "name": node.get("name"),
        "group": group,
        "type": kind,
        "multi": node.get("cardinality") == "multi",
        "default": [d.text or "" for d in node.findall(default_tag)],
    }
    if kind == "enum":
        entry["values"] = (node.get("value") or "").split(",")
    for limit in ("min", "max"):
        if node.get(limit) is not None:
            entry[limit] = node.get(limit)
    return entry


def features(defs: dict[str, ET.Element]) -> list[dict[str, object]]:
    out = []
    for name, (group, _it, _en) in feature_labels.LABELS.items():
        node = defs.get(name)
        if node is None:
            raise SystemExit(f"{name}: not in attrs.xml")
        if "account" not in (node.get("optionalIn") or "").split(","):
            raise SystemExit(f"{name}: not an account attribute")
        if node.get("deprecatedSince"):
            raise SystemExit(f"{name}: deprecated since {node.get('deprecatedSince')}")
        if (node.get("type") or "string") not in TYPES:
            raise SystemExit(f"{name}: type {node.get('type')} not handled")
        out.append(_entry(node, group, "defaultCOSValue"))
    order = list(feature_labels.GROUPS)
    out.sort(key=lambda e: order.index(str(e["group"])))
    return out


def config(defs: dict[str, ET.Element]) -> list[dict[str, object]]:
    labelled = config_labels.LABELS
    for name in labelled:
        if name not in defs:
            raise SystemExit(f"{name}: not in attrs.xml")
    out = []
    for name, node in defs.items():
        where = (node.get("optionalIn") or "").split(",")
        scope = [s for s in ("globalConfig", "server") if s in where]
        if not scope or node.get("deprecatedSince") or node.get("immutable") == "1":
            continue
        if (node.get("type") or "string") not in TYPES:
            continue
        if (
            name in SECRET
            or name in INTERNAL
            or _secret_like(name)
            or name.endswith("ExtraObjectClass")
        ):
            if name in labelled:
                raise SystemExit(f"{name}: labelled but excluded")
            continue
        group = labelled[name][0] if name in labelled else "advanced"
        entry = _entry(node, group, "globalConfigValue")
        entry["scope"] = ["global" if s == "globalConfig" else "server" for s in scope]
        restart = node.get("requiresRestart")
        if restart:
            entry["restart"] = restart.split(",")
        out.append(entry)
    order = list(config_labels.GROUPS)
    labels = list(labelled)
    out.sort(
        key=lambda e: (
            order.index(str(e["group"])),
            labels.index(str(e["name"])) if e["name"] in labelled else 0,
            str(e["name"]).lower(),
        )
    )
    return out


def write_locales(prefix: str, labels: ModuleType, entries: list[dict[str, object]]) -> None:
    used = {v for e in entries for v in e.get("values", []) if e["name"] in labels.LABELS}  # type: ignore[union-attr]
    for lang, i in (("it", 0), ("en", 1)):
        path = LOCALES / f"{lang}.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data = {k: v for k, v in data.items() if not k.startswith(f"{prefix}.")}
        for group, words in labels.GROUPS.items():
            data[f"{prefix}.group.{group}"] = words[i]
        for name, (_g, it, en) in labels.LABELS.items():
            data[f"{prefix}.{name}"] = (it, en)[i]
        for value, words in labels.VALUES.items():
            if value in used:
                data[f"{prefix}.v.{value}"] = words[i]
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    # attrs.xml of the Carbonio mailbox source, downloaded by the maintainer
    root = ET.parse(sys.argv[1]).getroot()  # noqa: S314
    defs = {str(a.get("name")): a for a in root.iter("attr")}
    for prefix, labels, build, out in (
        ("feat", feature_labels, features, ROOT / "diamante/modules/accounts/features.json"),
        ("cfg", config_labels, config, ROOT / "diamante/modules/servers/config.json"),
    ):
        entries = build(defs)
        out.parent.mkdir(exist_ok=True)
        out.write_text(json.dumps(entries, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        write_locales(prefix, labels, entries)
        print(f"{len(entries)} attributes -> {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
