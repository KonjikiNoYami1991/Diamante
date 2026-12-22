"""Build the attribute catalogues of Diamante (and the locale keys of their labels)
from attrs.js, the data behind the official table of Carbonio directory attributes
(https://docs.zextras.com/attr/index.html, version in version.js next to it):

    https://docs.zextras.com/attr/attrs.js

Usage: python tools/attr_catalog.py PATH/TO/attrs.js

- diamante/modules/accounts/features.json: the features and preferences of an account
  listed in tools/feature_labels.py (locale keys ``feat.*``).
- diamante/modules/servers/config.json: every setting an administrator can give the
  global configuration or a server, except secrets, keys, certificates and values the
  server keeps for itself; those in tools/config_labels.py in words (``cfg.*``), the
  others in the "advanced" group under their own name.

Kept facts: type, single or many values, allowed values, limits, default value, where
the attribute may be set, which services need a restart. No descriptions. Run it again
when a newer table is published; the application reads the JSON files only.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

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
    "gentime",
    "email",
    "cs_emailp",
}
NO_LIMIT = {"duration": ("0", "9223372036854775807")}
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
    """A newer table may add secrets: leave out anything named like one."""
    return bool(re.search(r"(Password|Secret|PrivateKey|TokenKey|Credentials)$", name))


def read_table(path: Path) -> dict[str, dict[str, Any]]:
    """``window.ATTRS_DATA = {...};`` -> the attributes by name."""
    text = path.read_text(encoding="utf-8")
    data = json.loads(text[text.index("{") : text.rindex("}") + 1])
    return {str(a["name"]): a for a in data["attrs"]}


def _entry(node: dict[str, Any], group: str, default_key: str) -> dict[str, object]:
    kind = node["type"]
    entry: dict[str, object] = {
        "name": node["name"],
        "group": group,
        "type": kind,
        "multi": node["cardinality"] == "multi",
        "default": list(node[default_key]),
    }
    if kind == "enum":
        entry["values"] = list(node["enumValues"])
    for limit in ("min", "max"):
        # the table gives every duration the limits of a Java long: no real limit
        if node[limit] is not None and node[limit] not in NO_LIMIT.get(kind, ()):
            entry[limit] = node[limit]
    return entry


def features(defs: dict[str, dict[str, Any]]) -> list[dict[str, object]]:
    out = []
    for name, (group, _it, _en) in feature_labels.LABELS.items():
        node = defs.get(name)
        if node is None:
            raise SystemExit(f"{name}: not in the table")
        if "account" not in node["optionalIn"]:
            raise SystemExit(f"{name}: not an account attribute")
        if node["deprecated"]:
            raise SystemExit(f"{name}: deprecated since {node['deprecatedSince']}")
        if node["type"] not in TYPES:
            raise SystemExit(f"{name}: type {node['type']} not handled")
        out.append(_entry(node, group, "defaultCosValues"))
    order = list(feature_labels.GROUPS)
    out.sort(key=lambda e: order.index(str(e["group"])))
    return out


def config(defs: dict[str, dict[str, Any]]) -> list[dict[str, object]]:
    labelled = config_labels.LABELS
    for name in labelled:
        if name not in defs:
            raise SystemExit(f"{name}: not in the table")
    out = []
    for name, node in defs.items():
        scope = [s for s in ("globalConfig", "server") if s in node["optionalIn"]]
        if not scope or node["deprecated"] or node["immutable"]:
            continue
        if node["type"] not in TYPES:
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
        entry = _entry(node, group, "globalConfigValues")
        entry["scope"] = ["global" if s == "globalConfig" else "server" for s in scope]
        if node["requiresRestart"]:
            entry["restart"] = list(node["requiresRestart"])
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
    defs = read_table(Path(sys.argv[1]))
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
